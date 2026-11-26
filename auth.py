import os
from typing import Any, Dict, Optional

import bcrypt
import pymysql
from fastapi import Depends, HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from database import get_db

SECRET_KEY = os.getenv("SESSION_SECRET_KEY", "lab-timetable-dev-secret-change-in-prod-9f3a7c2e")
COOKIE_NAME = "lab_timetable_session"
SESSION_MAX_AGE = 60 * 60 * 12  # 12 hours

_serializer = URLSafeTimedSerializer(SECRET_KEY, salt="lab-timetable-auth")


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_session_token(user_id: int, role: str) -> str:
    """Create a signed session token containing user_id and role."""
    return _serializer.dumps({"user_id": user_id, "role": role})


def decode_session_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate a signed session token."""
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
        if isinstance(data, dict) and "user_id" in data:
            return data
        return None
    except (BadSignature, SignatureExpired):
        return None


def set_session_cookie(response: Response, user_id: int, role: str) -> None:
    """Attach an HTTP-only signed session cookie to the response."""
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
    """Remove the session cookie from the client."""
    response.delete_cookie(key=COOKIE_NAME, path="/")


def get_optional_user(
    request: Request,
    conn: pymysql.connections.Connection = Depends(get_db),
) -> Optional[Dict[str, Any]]:
    """Return the authenticated user dict if a valid session cookie exists, else None."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    payload = decode_session_token(token)
    if not payload:
        return None

    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT user_id, username, full_name, role, must_change_password, is_active
            FROM users
            WHERE user_id = %s
            """,
            (payload["user_id"],),
        )
        user = cursor.fetchone()

    if not user or not user["is_active"]:
        return None
    return user


def get_current_user(
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Require an authenticated active user (allows must_change_password == 1 for password change)."""
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return user


def get_verified_user(
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Require an authenticated user who has completed any mandatory password change."""
    if user["must_change_password"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Password change required before performing dashboard actions.",
        )
    return user


def require_admin(
    user: Dict[str, Any] = Depends(get_verified_user),
) -> Dict[str, Any]:
    """Require an authenticated administrator who has completed any mandatory password change."""
    if user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return user
