from datetime import date, time
from typing import Any, Dict, List, Optional

import pymysql
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from auth import get_verified_user, require_admin
from database import db_transaction, get_db
from routers.timetable import format_time_value

router = APIRouter(prefix="/api/bookings", tags=["Bookings"])


class BookingRequestCreate(BaseModel):
    lab_id: int
    batch_id: int
    booking_date: date
    start_time: time
    end_time: time
    purpose: str = Field(..., min_length=2, max_length=255)

    @field_validator("purpose")
    @classmethod
    def strip_purpose(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Purpose must be at least 2 characters.")
        return cleaned


class AdminDecisionRequest(BaseModel):
    admin_remarks: Optional[str] = Field(default=None, max_length=255)


def _serialize_booking(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "booking_id": row["booking_id"],
        "lab_id": row["lab_id"],
        "lab_code": row["lab_code"],
        "lab_name": row["lab_name"],
        "batch_id": row["batch_id"],
        "batch_code": row["batch_code"],
        "batch_name": row["batch_name"],
        "requested_by": row["requested_by"],
        "requested_by_name": row["requested_by_name"],
        "requested_by_username": row["requested_by_username"],
        "approved_by": row["approved_by"],
        "approved_by_name": row.get("approved_by_name"),
        "booking_date": row["booking_date"].isoformat() if hasattr(row["booking_date"], "isoformat") else str(row["booking_date"]),
        "start_time": format_time_value(row["start_time"]),
        "end_time": format_time_value(row["end_time"]),
        "purpose": row["purpose"],
        "booking_type": row["booking_type"],
        "status": row["status"],
        "admin_remarks": row["admin_remarks"],
        "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else str(row["created_at"]),
    }


def _check_overlap_locked(
    cursor: pymysql.cursors.DictCursor,
    lab_id: int,
    booking_date_str: str,
    start_time_str: str,
    end_time_str: str,
    exclude_booking_id: Optional[int] = None,
) -> None:
    """Lock the lab row and check for overlapping approved bookings using FOR UPDATE."""
    cursor.execute("SELECT lab_id, lab_code, is_active FROM labs WHERE lab_id = %s FOR UPDATE", (lab_id,))
    lab = cursor.fetchone()
    if not lab:
        raise HTTPException(status_code=404, detail="Selected lab does not exist.")
    if not lab["is_active"]:
        raise HTTPException(status_code=400, detail="Selected lab is currently inactive.")

    query = """
        SELECT b.booking_id, b.start_time, b.end_time, bt.batch_code, b.booking_type
        FROM lab_bookings b
        INNER JOIN batches bt ON b.batch_id = bt.batch_id
        WHERE b.lab_id = %s
          AND b.booking_date = %s
          AND b.status = 'approved'
          AND b.start_time < %s
          AND b.end_time > %s
    """
    params: List[Any] = [lab_id, booking_date_str, end_time_str, start_time_str]
    if exclude_booking_id is not None:
        query += " AND b.booking_id != %s"
        params.append(exclude_booking_id)
    query += " FOR UPDATE"

    cursor.execute(query, params)
    conflict = cursor.fetchone()
    if conflict:
        c_start = format_time_value(conflict["start_time"])
        c_end = format_time_value(conflict["end_time"])
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Time conflict in {lab['lab_code']} on {booking_date_str}: "
                f"already booked ({conflict['batch_code']}, {c_start} - {c_end})."
            ),
        )


def _validate_time_range(start_time: time, end_time: time) -> tuple[str, str]:
    if start_time >= end_time:
        raise HTTPException(status_code=400, detail="End time must be strictly after start time.")
    return start_time.strftime("%H:%M:%S"), end_time.strftime("%H:%M:%S")


_BOOKING_SELECT = """
    SELECT
        b.*,
        l.lab_code,
        l.lab_name,
        bt.batch_code,
        bt.batch_name,
        req.full_name AS requested_by_name,
        req.username AS requested_by_username,
        app.full_name AS approved_by_name
    FROM lab_bookings b
    INNER JOIN labs l ON b.lab_id = l.lab_id
    INNER JOIN batches bt ON b.batch_id = bt.batch_id
    INNER JOIN users req ON b.requested_by = req.user_id
    LEFT JOIN users app ON b.approved_by = app.user_id
"""


@router.get("/my")
def get_my_bookings(
    user: Dict[str, Any] = Depends(get_verified_user),
    conn: pymysql.connections.Connection = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Return all booking requests created by the authenticated user."""
    with conn.cursor() as cursor:
        cursor.execute(
            _BOOKING_SELECT + " WHERE b.requested_by = %s ORDER BY b.created_at DESC",
            (user["user_id"],),
        )
        rows = cursor.fetchall()
    return [_serialize_booking(r) for r in rows]


@router.post("/request", status_code=status.HTTP_201_CREATED)
def create_booking_request(
    payload: BookingRequestCreate,
    user: Dict[str, Any] = Depends(get_verified_user),
    conn: pymysql.connections.Connection = Depends(get_db),
) -> Dict[str, Any]:
    """Submit a new lab booking request (status = 'pending')."""
    start_str, end_str = _validate_time_range(payload.start_time, payload.end_time)
    date_str = payload.booking_date.isoformat()

    with db_transaction() as cursor:
        cursor.execute("SELECT lab_id, is_active FROM labs WHERE lab_id = %s", (payload.lab_id,))
        lab = cursor.fetchone()
        if not lab or not lab["is_active"]:
            raise HTTPException(status_code=400, detail="Selected lab is invalid or inactive.")

        cursor.execute("SELECT batch_id, is_active FROM batches WHERE batch_id = %s", (payload.batch_id,))
        batch = cursor.fetchone()
        if not batch or not batch["is_active"]:
            raise HTTPException(status_code=400, detail="Selected batch is invalid or inactive.")

        # Prevent submitting requests that already collide with an approved slot
        _check_overlap_locked(cursor, payload.lab_id, date_str, start_str, end_str)

        cursor.execute(
            """
            INSERT INTO lab_bookings (
                lab_id, batch_id, requested_by, booking_date, start_time, end_time,
                purpose, booking_type, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'request', 'pending')
            """,
            (payload.lab_id, payload.batch_id, user["user_id"], date_str, start_str, end_str, payload.purpose),
        )
        new_id = cursor.lastrowid
        cursor.execute(_BOOKING_SELECT + " WHERE b.booking_id = %s", (new_id,))
        created = cursor.fetchone()

    return _serialize_booking(created)


@router.post("/{booking_id}/cancel")
def cancel_own_pending_request(
    booking_id: int,
    user: Dict[str, Any] = Depends(get_verified_user),
) -> Dict[str, Any]:
    """Allow a user to cancel their own pending booking request."""
    with db_transaction() as cursor:
        cursor.execute(
            "SELECT booking_id, requested_by, status FROM lab_bookings WHERE booking_id = %s FOR UPDATE",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found.")
        if booking["requested_by"] != user["user_id"] and user["role"] != "admin":
            raise HTTPException(status_code=403, detail="You can only cancel your own requests.")
        if booking["status"] != "pending":
            raise HTTPException(status_code=400, detail="Only pending requests can be cancelled.")

        cursor.execute(
            "UPDATE lab_bookings SET status = 'cancelled' WHERE booking_id = %s",
            (booking_id,),
        )
        cursor.execute(_BOOKING_SELECT + " WHERE b.booking_id = %s", (booking_id,))
        updated = cursor.fetchone()

    return _serialize_booking(updated)


@router.get("/admin/all")
def admin_list_bookings(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    admin: Dict[str, Any] = Depends(require_admin),
    conn: pymysql.connections.Connection = Depends(get_db),
) -> List[Dict[str, Any]]:
    """List all bookings for administrators, optionally filtered by status."""
    query = _BOOKING_SELECT
    params: List[Any] = []
    if status_filter and status_filter in {"pending", "approved", "rejected", "cancelled"}:
        query += " WHERE b.status = %s"
        params.append(status_filter)
    query += " ORDER BY CASE WHEN b.status = 'pending' THEN 0 ELSE 1 END, b.booking_date DESC, b.start_time ASC"

    with conn.cursor() as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()
    return [_serialize_booking(r) for r in rows]


@router.post("/{booking_id}/approve")
def admin_approve_booking(
    booking_id: int,
    payload: AdminDecisionRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    """Approve a pending booking request inside a FOR UPDATE transaction with strict overlap check."""
    with db_transaction() as cursor:
        cursor.execute(
            """
            SELECT booking_id, lab_id, batch_id, booking_date, start_time, end_time, status
            FROM lab_bookings
            WHERE booking_id = %s
            FOR UPDATE
            """,
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            raise HTTPException(status_code=404, detail="Booking request not found.")
        if booking["status"] != "pending":
            raise HTTPException(status_code=400, detail=f"Cannot approve booking with status '{booking['status']}'.")

        date_str = booking["booking_date"].isoformat() if hasattr(booking["booking_date"], "isoformat") else str(booking["booking_date"])
        start_str = format_time_value(booking["start_time"]) + ":00"
        end_str = format_time_value(booking["end_time"]) + ":00"

        _check_overlap_locked(
            cursor,
            booking["lab_id"],
            date_str,
            start_str,
            end_str,
            exclude_booking_id=booking_id,
        )

        remarks = payload.admin_remarks.strip() if payload.admin_remarks else None
        cursor.execute(
            """
            UPDATE lab_bookings
            SET status = 'approved', approved_by = %s, admin_remarks = %s
            WHERE booking_id = %s
            """,
            (admin["user_id"], remarks, booking_id),
        )
        cursor.execute(_BOOKING_SELECT + " WHERE b.booking_id = %s", (booking_id,))
        updated = cursor.fetchone()

    return _serialize_booking(updated)


@router.post("/{booking_id}/reject")
def admin_reject_booking(
    booking_id: int,
    payload: AdminDecisionRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    """Reject a pending booking request with optional remarks."""
    with db_transaction() as cursor:
        cursor.execute(
            "SELECT booking_id, status FROM lab_bookings WHERE booking_id = %s FOR UPDATE",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            raise HTTPException(status_code=404, detail="Booking request not found.")
        if booking["status"] != "pending":
            raise HTTPException(status_code=400, detail=f"Cannot reject booking with status '{booking['status']}'.")

        remarks = payload.admin_remarks.strip() if payload.admin_remarks else None
        cursor.execute(
            """
            UPDATE lab_bookings
            SET status = 'rejected', approved_by = %s, admin_remarks = %s
            WHERE booking_id = %s
            """,
            (admin["user_id"], remarks, booking_id),
        )
        cursor.execute(_BOOKING_SELECT + " WHERE b.booking_id = %s", (booking_id,))
        updated = cursor.fetchone()

    return _serialize_booking(updated)


@router.post("/preset", status_code=status.HTTP_201_CREATED)
def admin_create_preset(
    payload: BookingRequestCreate,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    """Directly schedule an approved admin preset inside a FOR UPDATE transaction."""
    start_str, end_str = _validate_time_range(payload.start_time, payload.end_time)
    date_str = payload.booking_date.isoformat()

    with db_transaction() as cursor:
        cursor.execute("SELECT batch_id, is_active FROM batches WHERE batch_id = %s", (payload.batch_id,))
        batch = cursor.fetchone()
        if not batch or not batch["is_active"]:
            raise HTTPException(status_code=400, detail="Selected batch is invalid or inactive.")

        _check_overlap_locked(cursor, payload.lab_id, date_str, start_str, end_str)

        cursor.execute(
            """
            INSERT INTO lab_bookings (
                lab_id, batch_id, requested_by, approved_by, booking_date,
                start_time, end_time, purpose, booking_type, status, admin_remarks
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'preset', 'approved', 'Direct Admin Preset')
            """,
            (
                payload.lab_id,
                payload.batch_id,
                admin["user_id"],
                admin["user_id"],
                date_str,
                start_str,
                end_str,
                payload.purpose,
            ),
        )
        new_id = cursor.lastrowid
        cursor.execute(_BOOKING_SELECT + " WHERE b.booking_id = %s", (new_id,))
        created = cursor.fetchone()

    return _serialize_booking(created)


@router.post("/{booking_id}/revoke")
def admin_revoke_booking(
    booking_id: int,
    payload: AdminDecisionRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    """Revoke/cancel any approved booking or admin preset."""
    with db_transaction() as cursor:
        cursor.execute(
            "SELECT booking_id, status FROM lab_bookings WHERE booking_id = %s FOR UPDATE",
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found.")
        if booking["status"] != "approved":
            raise HTTPException(status_code=400, detail="Only approved bookings or presets can be revoked.")

        remarks = payload.admin_remarks.strip() if payload.admin_remarks else "Revoked by Administrator"
        cursor.execute(
            """
            UPDATE lab_bookings
            SET status = 'cancelled', admin_remarks = %s
            WHERE booking_id = %s
            """,
            (remarks, booking_id),
        )
        cursor.execute(_BOOKING_SELECT + " WHERE b.booking_id = %s", (booking_id,))
        updated = cursor.fetchone()

    return _serialize_booking(updated)
