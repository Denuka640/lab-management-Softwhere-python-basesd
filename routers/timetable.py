from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import pymysql
from fastapi import APIRouter, Depends, HTTPException, Query

from database import get_db

router = APIRouter(prefix="/api/timetable", tags=["Timetable"])


def get_week_bounds(target_date: date) -> tuple[date, date]:
    """Return the Monday and Sunday dates for the week containing target_date."""
    monday = target_date - timedelta(days=target_date.weekday())
    sunday = monday + timedelta(days=6)
    return monday, sunday


def format_time_value(val: Any) -> str:
    """Convert MySQL TIME (timedelta or time) to HH:MM string."""
    if isinstance(val, timedelta):
        total_seconds = int(val.total_seconds())
        hours, remainder = divmod(total_seconds, 3600)
        minutes, _ = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}"
    if hasattr(val, "strftime"):
        return val.strftime("%H:%M")
    return str(val)[:5]


@router.get("/filters")
def get_public_filters(conn: pymysql.connections.Connection = Depends(get_db)) -> Dict[str, Any]:
    """Return active labs and batches for public timetable filtering and forms."""
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT lab_id, lab_code, lab_name, capacity, location
            FROM labs
            WHERE is_active = 1
            ORDER BY lab_code ASC
            """
        )
        labs = cursor.fetchall()

        cursor.execute(
            """
            SELECT batch_id, batch_code, batch_name, department
            FROM batches
            WHERE is_active = 1
            ORDER BY batch_code ASC
            """
        )
        batches = cursor.fetchall()

    return {"labs": labs, "batches": batches}


@router.get("/weekly")
def get_weekly_timetable(
    ref_date: Optional[str] = Query(
        default=None,
        description="Any date (YYYY-MM-DD) within the desired Monday-Sunday week. Defaults to today.",
    ),
    lab_id: Optional[int] = Query(default=None),
    batch_id: Optional[int] = Query(default=None),
    conn: pymysql.connections.Connection = Depends(get_db),
) -> Dict[str, Any]:
    """Return approved bookings for the Monday-Sunday week containing ref_date."""
    if ref_date:
        try:
            parsed_date = datetime.strptime(ref_date, "%Y-%m-%d").date()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid ref_date format. Use YYYY-MM-DD.") from exc
    else:
        parsed_date = date.today()

    week_start, week_end = get_week_bounds(parsed_date)

    query = """
        SELECT
            b.booking_id,
            b.lab_id,
            l.lab_code,
            l.lab_name,
            l.location,
            b.batch_id,
            bt.batch_code,
            bt.batch_name,
            bt.department,
            b.booking_date,
            b.start_time,
            b.end_time,
            b.purpose,
            b.booking_type,
            b.status,
            u.full_name AS requested_by_name
        FROM lab_bookings b
        INNER JOIN labs l ON b.lab_id = l.lab_id
        INNER JOIN batches bt ON b.batch_id = bt.batch_id
        INNER JOIN users u ON b.requested_by = u.user_id
        WHERE b.status = 'approved'
          AND b.booking_date BETWEEN %s AND %s
    """
    params: List[Any] = [week_start.isoformat(), week_end.isoformat()]

    if lab_id is not None:
        query += " AND b.lab_id = %s"
        params.append(lab_id)

    if batch_id is not None:
        query += " AND b.batch_id = %s"
        params.append(batch_id)

    query += " ORDER BY b.booking_date ASC, b.start_time ASC, l.lab_code ASC"

    with conn.cursor() as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()

    days: List[Dict[str, Any]] = []
    day_map: Dict[str, List[Dict[str, Any]]] = {}
    for offset in range(7):
        current_day = week_start + timedelta(days=offset)
        iso = current_day.isoformat()
        day_map[iso] = []
        days.append(
            {
                "date": iso,
                "day_name": current_day.strftime("%A"),
                "short_date": current_day.strftime("%b %d"),
                "is_today": current_day == date.today(),
            }
        )

    bookings: List[Dict[str, Any]] = []
    for row in rows:
        booking_date_str = row["booking_date"].isoformat() if hasattr(row["booking_date"], "isoformat") else str(row["booking_date"])
        item = {
            "booking_id": row["booking_id"],
            "lab_id": row["lab_id"],
            "lab_code": row["lab_code"],
            "lab_name": row["lab_name"],
            "location": row["location"],
            "batch_id": row["batch_id"],
            "batch_code": row["batch_code"],
            "batch_name": row["batch_name"],
            "department": row["department"],
            "booking_date": booking_date_str,
            "start_time": format_time_value(row["start_time"]),
            "end_time": format_time_value(row["end_time"]),
            "purpose": row["purpose"],
            "booking_type": row["booking_type"],
            "status": row["status"],
            "requested_by_name": row["requested_by_name"],
        }
        bookings.append(item)
        if booking_date_str in day_map:
            day_map[booking_date_str].append(item)

    return {
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "prev_week_date": (week_start - timedelta(days=7)).isoformat(),
        "next_week_date": (week_start + timedelta(days=7)).isoformat(),
        "today_date": date.today().isoformat(),
        "days": days,
        "bookings_by_day": day_map,
        "bookings": bookings,
    }
