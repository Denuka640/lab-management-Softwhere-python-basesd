from typing import Any, Dict, List, Literal, Optional

import pymysql
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from auth import hash_password, require_admin
from database import db_transaction, get_db

router = APIRouter(prefix="/api/masters", tags=["Masters"])


class LabCreate(BaseModel):
    lab_code: str = Field(..., min_length=1, max_length=32)
    lab_name: str = Field(..., min_length=2, max_length=120)
    capacity: int = Field(default=30, ge=1, le=500)
    location: str = Field(default="", max_length=120)
    is_active: bool = True


class LabUpdate(BaseModel):
    lab_code: str = Field(..., min_length=1, max_length=32)
    lab_name: str = Field(..., min_length=2, max_length=120)
    capacity: int = Field(default=30, ge=1, le=500)
    location: str = Field(default="", max_length=120)
    is_active: bool = True


class BatchCreate(BaseModel):
    batch_code: str = Field(..., min_length=1, max_length=32)
    batch_name: str = Field(..., min_length=2, max_length=120)
    department: str = Field(default="", max_length=120)
    is_active: bool = True


class BatchUpdate(BaseModel):
    batch_code: str = Field(..., min_length=1, max_length=32)
    batch_name: str = Field(..., min_length=2, max_length=120)
    department: str = Field(default="", max_length=120)
    is_active: bool = True


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["admin", "user"] = "user"
    batch_id: Optional[int] = None
    is_active: bool = True


class UserUpdate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    role: Literal["admin", "user"]
    batch_id: Optional[int] = None
    is_active: bool = True
    new_password: Optional[str] = Field(default=None, min_length=6, max_length=128)
    must_change_password: Optional[bool] = None


class AdminPasswordReset(BaseModel):
    new_password: str = Field(..., min_length=6, max_length=128)
    must_change_password: bool = True


_USER_SELECT = """
    SELECT u.user_id, u.username, u.full_name, u.role, u.batch_id,
           b.batch_code, b.batch_name,
           u.must_change_password, u.is_active, u.created_at, u.updated_at
    FROM users u
    LEFT JOIN batches b ON u.batch_id = b.batch_id
"""


def _validate_user_batch(
    cursor: pymysql.cursors.DictCursor,
    role: str,
    batch_id: Optional[int],
) -> Optional[int]:
    if role == "user" and not batch_id:
        raise HTTPException(
            status_code=400,
            detail="Standard users (batch representatives) must be assigned to a batch.",
        )
    if batch_id is None:
        return None
    cursor.execute("SELECT batch_id, is_active FROM batches WHERE batch_id = %s", (batch_id,))
    batch = cursor.fetchone()
    if not batch or not batch["is_active"]:
        raise HTTPException(status_code=400, detail="Assigned batch does not exist or is inactive.")
    return batch_id


@router.get("/labs")
def list_labs(
    admin: Dict[str, Any] = Depends(require_admin),
    conn: pymysql.connections.Connection = Depends(get_db),
) -> List[Dict[str, Any]]:
    with conn.cursor() as cursor:
        cursor.execute("SELECT * FROM labs ORDER BY lab_code ASC")
        return cursor.fetchall()


@router.post("/labs", status_code=status.HTTP_201_CREATED)
def create_lab(
    payload: LabCreate,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    code = payload.lab_code.strip().upper()
    with db_transaction() as cursor:
        cursor.execute("SELECT lab_id FROM labs WHERE lab_code = %s", (code,))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail=f"Lab code '{code}' already exists.")
        cursor.execute(
            """
            INSERT INTO labs (lab_code, lab_name, capacity, location, is_active)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (code, payload.lab_name.strip(), payload.capacity, payload.location.strip(), int(payload.is_active)),
        )
        new_id = cursor.lastrowid
        cursor.execute("SELECT * FROM labs WHERE lab_id = %s", (new_id,))
        return cursor.fetchone()


@router.put("/labs/{lab_id}")
def update_lab(
    lab_id: int,
    payload: LabUpdate,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    code = payload.lab_code.strip().upper()
    with db_transaction() as cursor:
        cursor.execute("SELECT lab_id FROM labs WHERE lab_id = %s", (lab_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Lab not found.")
        cursor.execute("SELECT lab_id FROM labs WHERE lab_code = %s AND lab_id != %s", (code, lab_id))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail=f"Lab code '{code}' is already used by another lab.")
        cursor.execute(
            """
            UPDATE labs
            SET lab_code = %s, lab_name = %s, capacity = %s, location = %s, is_active = %s
            WHERE lab_id = %s
            """,
            (code, payload.lab_name.strip(), payload.capacity, payload.location.strip(), int(payload.is_active), lab_id),
        )
        cursor.execute("SELECT * FROM labs WHERE lab_id = %s", (lab_id,))
        return cursor.fetchone()


@router.delete("/labs/{lab_id}")
def delete_lab(
    lab_id: int,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, str]:
    with db_transaction() as cursor:
        cursor.execute("SELECT lab_id FROM labs WHERE lab_id = %s", (lab_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Lab not found.")
        cursor.execute("SELECT COUNT(*) AS cnt FROM lab_bookings WHERE lab_id = %s", (lab_id,))
        if cursor.fetchone()["cnt"] > 0:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete lab with existing bookings. Deactivate it instead.",
            )
        cursor.execute("DELETE FROM labs WHERE lab_id = %s", (lab_id,))
    return {"message": "Lab deleted successfully."}


@router.get("/batches")
def list_batches(
    admin: Dict[str, Any] = Depends(require_admin),
    conn: pymysql.connections.Connection = Depends(get_db),
) -> List[Dict[str, Any]]:
    with conn.cursor() as cursor:
        cursor.execute("SELECT * FROM batches ORDER BY batch_code ASC")
        return cursor.fetchall()


@router.post("/batches", status_code=status.HTTP_201_CREATED)
def create_batch(
    payload: BatchCreate,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    code = payload.batch_code.strip().upper()
    with db_transaction() as cursor:
        cursor.execute("SELECT batch_id FROM batches WHERE batch_code = %s", (code,))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail=f"Batch code '{code}' already exists.")
        cursor.execute(
            """
            INSERT INTO batches (batch_code, batch_name, department, is_active)
            VALUES (%s, %s, %s, %s)
            """,
            (code, payload.batch_name.strip(), payload.department.strip(), int(payload.is_active)),
        )
        new_id = cursor.lastrowid
        cursor.execute("SELECT * FROM batches WHERE batch_id = %s", (new_id,))
        return cursor.fetchone()


@router.put("/batches/{batch_id}")
def update_batch(
    batch_id: int,
    payload: BatchUpdate,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    code = payload.batch_code.strip().upper()
    with db_transaction() as cursor:
        cursor.execute("SELECT batch_id FROM batches WHERE batch_id = %s", (batch_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Batch not found.")
        cursor.execute("SELECT batch_id FROM batches WHERE batch_code = %s AND batch_id != %s", (code, batch_id))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail=f"Batch code '{code}' is already used by another batch.")
        cursor.execute(
            """
            UPDATE batches
            SET batch_code = %s, batch_name = %s, department = %s, is_active = %s
            WHERE batch_id = %s
            """,
            (code, payload.batch_name.strip(), payload.department.strip(), int(payload.is_active), batch_id),
        )
        cursor.execute("SELECT * FROM batches WHERE batch_id = %s", (batch_id,))
        return cursor.fetchone()


@router.delete("/batches/{batch_id}")
def delete_batch(
    batch_id: int,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, str]:
    with db_transaction() as cursor:
        cursor.execute("SELECT batch_id FROM batches WHERE batch_id = %s", (batch_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Batch not found.")
        cursor.execute("SELECT COUNT(*) AS cnt FROM lab_bookings WHERE batch_id = %s", (batch_id,))
        if cursor.fetchone()["cnt"] > 0:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete batch with existing bookings. Deactivate it instead.",
            )
        cursor.execute("DELETE FROM batches WHERE batch_id = %s", (batch_id,))
    return {"message": "Batch deleted successfully."}


@router.get("/users")
def list_users(
    admin: Dict[str, Any] = Depends(require_admin),
    conn: pymysql.connections.Connection = Depends(get_db),
) -> List[Dict[str, Any]]:
    with conn.cursor() as cursor:
        cursor.execute(_USER_SELECT + " ORDER BY u.role ASC, u.username ASC")
        return cursor.fetchall()


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    username = payload.username.strip().lower()
    pw_hash = hash_password(payload.password)
    with db_transaction() as cursor:
        cursor.execute("SELECT user_id FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail=f"Username '{username}' already exists.")

        assigned_batch_id = _validate_user_batch(cursor, payload.role, payload.batch_id)

        cursor.execute(
            """
            INSERT INTO users (username, password_hash, full_name, role, batch_id, must_change_password, is_active)
            VALUES (%s, %s, %s, %s, %s, 1, %s)
            """,
            (username, pw_hash, payload.full_name.strip(), payload.role, assigned_batch_id, int(payload.is_active)),
        )
        new_id = cursor.lastrowid
        cursor.execute(_USER_SELECT + " WHERE u.user_id = %s", (new_id,))
        return cursor.fetchone()


@router.put("/users/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdate,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    if user_id == admin["user_id"] and not payload.is_active:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own administrator account.")
    if user_id == admin["user_id"] and payload.role != "admin":
        raise HTTPException(status_code=400, detail="You cannot demote your own administrator account.")

    with db_transaction() as cursor:
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s", (user_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="User not found.")

        assigned_batch_id = _validate_user_batch(cursor, payload.role, payload.batch_id)

        if payload.new_password:
            pw_hash = hash_password(payload.new_password)
            must_change = 1 if payload.must_change_password is None else int(payload.must_change_password)
            cursor.execute(
                """
                UPDATE users
                SET full_name = %s, role = %s, batch_id = %s, is_active = %s,
                    password_hash = %s, must_change_password = %s
                WHERE user_id = %s
                """,
                (
                    payload.full_name.strip(),
                    payload.role,
                    assigned_batch_id,
                    int(payload.is_active),
                    pw_hash,
                    must_change,
                    user_id,
                ),
            )
        else:
            cursor.execute(
                """
                UPDATE users
                SET full_name = %s, role = %s, batch_id = %s, is_active = %s
                WHERE user_id = %s
                """,
                (payload.full_name.strip(), payload.role, assigned_batch_id, int(payload.is_active), user_id),
            )

        cursor.execute(_USER_SELECT + " WHERE u.user_id = %s", (user_id,))
        return cursor.fetchone()


@router.post("/users/{user_id}/reset-password")
def admin_reset_password(
    user_id: int,
    payload: AdminPasswordReset,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, str]:
    pw_hash = hash_password(payload.new_password)
    with db_transaction() as cursor:
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s", (user_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="User not found.")
        cursor.execute(
            """
            UPDATE users
            SET password_hash = %s, must_change_password = %s
            WHERE user_id = %s
            """,
            (pw_hash, int(payload.must_change_password), user_id),
        )
    return {"message": "User password reset successfully."}


@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, str]:
    if user_id == admin["user_id"]:
        raise HTTPException(status_code=400, detail="You cannot delete your own administrator account.")

    with db_transaction() as cursor:
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s", (user_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="User not found.")
        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM lab_bookings WHERE requested_by = %s OR approved_by = %s",
            (user_id, user_id),
        )
        if cursor.fetchone()["cnt"] > 0:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete user with existing booking records. Deactivate them instead.",
            )
        cursor.execute("DELETE FROM users WHERE user_id = %s", (user_id,))
    return {"message": "User deleted successfully."}
