from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

import pymysql
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from auth import (
    clear_session_cookie,
    get_current_user,
    get_optional_user,
    hash_password,
    set_session_cookie,
    verify_password,
)
from database import db_transaction, get_db, init_database
from routers import bookings, masters, timetable

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    yield


app = FastAPI(
    title="Lab & Batch Timetable Management System",
    version="1.0.0",
    lifespan=lifespan,
)

(BASE_DIR / "static" / "js").mkdir(parents=True, exist_ok=True)
(BASE_DIR / "templates").mkdir(parents=True, exist_ok=True)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

app.include_router(timetable.router)
app.include_router(bookings.router)
app.include_router(masters.router)


@app.exception_handler(pymysql.MySQLError)
async def mysql_exception_handler(request: Request, exc: pymysql.MySQLError):
    return JSONResponse(
        status_code=500,
        content={"detail": f"Database error: {str(exc)}"},
    )


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: Optional[str] = Field(default=None, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


@app.post("/api/auth/login")
def login(
    payload: LoginRequest,
    response: Response,
    conn: pymysql.connections.Connection = Depends(get_db),
) -> Dict[str, Any]:
    username = payload.username.strip().lower()
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT u.user_id, u.username, u.password_hash, u.full_name, u.role, u.batch_id,
                   u.must_change_password, u.is_active,
                   b.batch_code, b.batch_name
            FROM users u
            LEFT JOIN batches b ON u.batch_id = b.batch_id
            WHERE u.username = %s
            """,
            (username,),
        )
        user = cursor.fetchone()

    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    if not user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact an administrator.",
        )

    set_session_cookie(response, user["user_id"], user["role"])
    return {
        "user": {
            "user_id": user["user_id"],
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
            "batch_id": user["batch_id"],
            "batch_code": user["batch_code"],
            "batch_name": user["batch_name"],
            "must_change_password": bool(user["must_change_password"]),
        }
    }


@app.post("/api/auth/logout")
def logout(response: Response) -> Dict[str, str]:
    clear_session_cookie(response)
    return {"message": "Logged out successfully."}


@app.get("/api/auth/me")
def auth_me(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "user_id": user["user_id"],
        "username": user["username"],
        "full_name": user["full_name"],
        "role": user["role"],
        "batch_id": user["batch_id"],
        "batch_code": user["batch_code"],
        "batch_name": user["batch_name"],
        "must_change_password": bool(user["must_change_password"]),
    }


@app.post("/api/auth/change-password")
def change_password(
    payload: ChangePasswordRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    with db_transaction() as cursor:
        cursor.execute(
            "SELECT password_hash, must_change_password FROM users WHERE user_id = %s FOR UPDATE",
            (user["user_id"],),
        )
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="User not found.")

        # First-time users with must_change_password=1 don't need to re-enter their temp password
        if not row["must_change_password"]:
            if not payload.current_password or not verify_password(payload.current_password, row["password_hash"]):
                raise HTTPException(status_code=400, detail="Current password is incorrect.")

        new_hash = hash_password(payload.new_password)
        cursor.execute(
            """
            UPDATE users
            SET password_hash = %s, must_change_password = 0
            WHERE user_id = %s
            """,
            (new_hash, user["user_id"]),
        )

    return {"message": "Password updated successfully.", "must_change_password": False}


@app.get("/", response_class=HTMLResponse)
def landing_page(
    request: Request,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"user": user},
    )


@app.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    if user:
        target = "/admin" if user["role"] == "admin" else "/dashboard"
        return RedirectResponse(url=target, status_code=302)
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"user": None},
    )


@app.get("/dashboard", response_class=HTMLResponse)
def user_dashboard_page(
    request: Request,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    if user["role"] == "admin":
        return RedirectResponse(url="/admin", status_code=302)
    return templates.TemplateResponse(
        request=request,
        name="user_dashboard.html",
        context={"user": user},
    )


@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard_page(
    request: Request,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    if user["role"] != "admin":
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse(
        request=request,
        name="admin_dashboard.html",
        context={"user": user},
    )
