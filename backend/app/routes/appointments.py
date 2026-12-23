import asyncio
import json
import threading
from datetime import date as dt_date, datetime, timezone

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config.settings import get_sse_max_connections
from app.services.appointment_service import (
    acquire_slot_hold,
    book_appointment,
    delete_appointment,
    get_appointments,
    get_doctor_slots,
    get_doctors,
    realtime_hub,
    release_slot_hold,
    reschedule_appointment,
)
from app.services.notification_history_service import save_notification
from app.utils.auth_middleware import decode_token_optional, verify_token
from app.utils.exceptions import AppError, ValidationError
from app.utils.rate_limiter import rate_limit
from app.utils.serializer import serialize_document, serialize_list

router = APIRouter()

_sse_lock = threading.Lock()
_active_sse_connections = 0


class AppointmentModel(BaseModel):
    doctor: str = Field(min_length=2, max_length=120)
    date: str = Field(min_length=8, max_length=32)
    time: str = Field(min_length=2, max_length=32)
    tz_offset: int | None = None


class SlotHoldModel(BaseModel):
    doctor: str = Field(min_length=2, max_length=120)
    date: str = Field(min_length=8, max_length=32)
    time: str = Field(min_length=2, max_length=32)
    tz_offset: int | None = None


class RescheduleModel(BaseModel):
    date: str = Field(min_length=8, max_length=32)
    time: str = Field(min_length=2, max_length=32)
    tz_offset: int | None = None


def _optional_user_email(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    payload = decode_token_optional(parts[1].strip())
    return payload.get("email") if isinstance(payload, dict) else None


@router.get("/doctors")
def doctors(
    tz_offset: int | None = Query(default=None),
    authorization: str | None = Header(default=None),
):
    user_email = _optional_user_email(authorization)
    return {
        "success": True,
        "data": get_doctors(tz_offset=tz_offset, user_id=user_email),
        "server_time": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/slots")
def doctor_slots(
    doctor: str = Query(..., min_length=2, max_length=120),
    date: str = Query(..., min_length=8, max_length=32),
    tz_offset: int | None = Query(default=None),
    authorization: str | None = Header(default=None),
):
    user_email = _optional_user_email(authorization)
    data = get_doctor_slots(
        doctor.strip(),
        date.strip(),
        tz_offset=tz_offset,
        user_id=user_email,
    )
    return {
        "success": True,
        "data": data,
    }


@router.post("/hold")
def hold_slot(data: SlotHoldModel, user: dict = Depends(verify_token)):
    doctor_name = data.doctor.strip()
    if not doctor_name:
        raise ValidationError("Doctor name is required.")
    hold = acquire_slot_hold(
        user["email"],
        doctor_name,
        data.date.strip(),
        data.time.strip(),
        tz_offset=data.tz_offset,
    )
    return {
        "success": True,
        "data": hold,
    }


@router.delete("/hold")
def unhold_slot(
    doctor: str | None = Query(default=None),
    date: str | None = Query(default=None),
    time: str | None = Query(default=None),
    user: dict = Depends(verify_token),
):
    released = release_slot_hold(
        user["email"],
        doctor_name=doctor.strip() if doctor else None,
        date_str=date.strip() if date else None,
        time_str=time.strip() if time else None,
    )
    return {
        "success": True,
        "released": released,
    }


@router.get("/stream", dependencies=[Depends(rate_limit(20, 60, "sse_stream"))])
async def appointments_stream(request: Request):
    """Server-Sent Events stream pushing real-time slot and booking changes across all instances."""
    global _active_sse_connections
    from app.config.settings import get_instance_id
    from app.database.db import slot_events_collection

    max_conn = get_sse_max_connections()
    with _sse_lock:
        if _active_sse_connections >= max_conn:
            raise AppError(
                "Real-time updates stream is temporarily at capacity.",
                status_code=503,
                error_code="SSE_CAPACITY_EXHAUSTED",
                headers={"Retry-After": "10"},
            )
        _active_sse_connections += 1

    sub_entry = realtime_hub.subscribe()
    _, queue = sub_entry
    my_instance = get_instance_id()
    last_seen_ts = datetime.now(timezone.utc).timestamp()
    use_mongo_tail = hasattr(slot_events_collection, "create_index")

    async def event_generator():
        global _active_sse_connections
        nonlocal last_seen_ts
        try:
            initial = json.dumps(
                {
                    "event": "connected",
                    "instance_id": my_instance,
                    "server_time": datetime.now(timezone.utc).isoformat(),
                }
            )
            yield f"data: {initial}\n\n"

            ticks_since_keepalive = 0
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=2.0)
                    yield f"data: {payload}\n\n"
                    ticks_since_keepalive = 0
                except asyncio.TimeoutError:
                    # Tail cross-instance events published by peer instances via MongoDB fallback
                    if use_mongo_tail:
                        try:
                            cursor = slot_events_collection.find(
                                {
                                    "seq_ts": {"$gt": last_seen_ts},
                                    "origin_instance": {"$ne": my_instance},
                                },
                                {"_id": 0, "seq_ts": 1, "payload": 1},
                            ).sort("seq_ts", 1).limit(20)
                            for ev in cursor:
                                ts = float(ev.get("seq_ts", last_seen_ts))
                                if ts > last_seen_ts:
                                    last_seen_ts = ts
                                raw = ev.get("payload")
                                if raw:
                                    yield f"data: {raw}\n\n"
                                    ticks_since_keepalive = 0
                        except Exception:
                            pass
                    ticks_since_keepalive += 1
                    if ticks_since_keepalive >= 10:
                        yield ": keepalive\n\n"
                        ticks_since_keepalive = 0
        except asyncio.CancelledError:
            pass
        finally:
            realtime_hub.unsubscribe(sub_entry)
            with _sse_lock:
                _active_sse_connections = max(0, _active_sse_connections - 1)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/book")
def book(data: AppointmentModel, user: dict = Depends(verify_token)):
    doctor_name = data.doctor.strip()
    if not doctor_name:
        raise ValidationError("Doctor name is required.")

    try:
        dt_date.fromisoformat(data.date.strip()[:10])
    except ValueError as exc:
        raise ValidationError("Invalid appointment date format. Expected YYYY-MM-DD.") from exc

    appointment_data = {
        "doctor": doctor_name,
        "date": data.date.strip(),
        "time": data.time.strip(),
        "user_id": user["email"],
    }

    appointment = book_appointment(appointment_data, tz_offset=data.tz_offset)
    serialized = serialize_document(appointment)

    save_notification(
        user["email"],
        title="Appointment Booked",
        body=f"Appointment with {doctor_name} scheduled for {serialized['date']} at {serialized['time']}.",
        notification_type="appointment",
    )

    return {
        "success": True,
        "data": serialized,
    }


@router.patch("/{appointment_id}/reschedule")
def reschedule(
    appointment_id: str,
    data: RescheduleModel,
    user: dict = Depends(verify_token),
):
    updated = reschedule_appointment(
        user["email"],
        appointment_id,
        data.date.strip(),
        data.time.strip(),
        tz_offset=data.tz_offset,
    )
    serialized = serialize_document(updated)

    save_notification(
        user["email"],
        title="Appointment Rescheduled",
        body=f"Appointment with {serialized.get('doctor', 'your doctor')} moved to {serialized['date']} at {serialized['time']}.",
        notification_type="appointment",
    )

    return {
        "success": True,
        "data": serialized,
    }


@router.get("/")
def appointments(user: dict = Depends(verify_token)):
    user_appointments = get_appointments(user["email"])
    serialized = serialize_list(user_appointments)
    return {
        "success": True,
        "data": serialized,
        "server_time": datetime.now(timezone.utc).isoformat(),
    }


@router.delete("/{appointment_id}")
def remove_appointment(appointment_id: str, user: dict = Depends(verify_token)):
    success = delete_appointment(user["email"], appointment_id)
    if success:
        return {"success": True, "message": "Appointment deleted successfully"}
    return {"success": False, "message": "Appointment not found or already cancelled"}
