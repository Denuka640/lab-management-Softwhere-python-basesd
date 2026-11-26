import os
from typing import Any, Dict, Optional

import bcrypt
import pymysql
from fastapi import Depends, HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from database import get_db

SECRET_KEY = os.getenv("SESSION_SECRET_KEY", "lab-timetable-dev-secret-change-in-prod-9f3a7c2e")
COOKIE_NAME = "lab_timetable_session"
SESSION_MAX_AGE = 60 * 60 * 12

_serializer = URLSafeTimedSerializer(SECRET_KEY, salt="lab-timetable-auth")


def hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_session_token(user_id: int, role: str) -> str:
    return _serializer.dumps({"user_id": user_id, "role": role})


def decode_session_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
        if isinstance(data, dict) and "user_id" in data:
            return data
        return None
    except (BadSignature, SignatureExpired):
        return None


def set_session_cookie(response: Response, user_id: int, role: str) -> None:
    token = create_session_token(user_id, role)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=False,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/")


def get_optional_user(
    request: Request,
    conn: pymysql.connections.Connection = Depends(get_db),
) -> Optional[Dict[str, Any]]:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    payload = decode_session_token(token)
    if not payload:
        return None

    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT u.user_id, u.username, u.full_name, u.role, u.batch_id,
                   u.must_change_password, u.is_active,
                   b.batch_code, b.batch_name
            FROM users u
            LEFT JOIN batches b ON u.batch_id = b.batch_id
            WHERE u.user_id = %s
            """,
            (payload["user_id"],),
        )
        user = cursor.fetchone()

    # Always re-check is_active from the DB so deactivated users lose access immediately
    if not user or not user["is_active"]:
        return None
    return user


def get_current_user(
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
) -> Dict[str, Any]:
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return user


def get_verified_user(
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    if user["must_change_password"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Password change required before performing dashboard actions.",
        )
    return user


def require_admin(
    user: Dict[str, Any] = Depends(get_verified_user),
) -> Dict[str, Any]:
    if user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return user
