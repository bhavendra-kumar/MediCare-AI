from datetime import date as dt_date
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.services.appointment_service import (
    book_appointment,
    delete_appointment,
    get_appointments,
    get_doctors,
)
from app.services.notification_history_service import save_notification
from app.utils.auth_middleware import verify_token
from app.utils.exceptions import ValidationError
from app.utils.serializer import serialize_document, serialize_list

router = APIRouter()


class AppointmentModel(BaseModel):
    doctor: str = Field(min_length=2, max_length=120)
    date: str = Field(min_length=8, max_length=32)
    time: str = Field(min_length=2, max_length=32)


@router.get("/doctors")
async def doctors():
    return {
        "success": True,
        "data": get_doctors(),
    }


@router.post("/book")
async def book(data: AppointmentModel, user: dict = Depends(verify_token)):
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

    appointment = book_appointment(appointment_data)
    serialized = serialize_document(appointment)

    save_notification(
        user["email"],
        title="Appointment Booked",
        body=f"Appointment with {doctor_name} scheduled for {appointment_data['date']} at {appointment_data['time']}.",
        notification_type="appointment",
    )

    return {
        "success": True,
        "data": serialized,
    }


@router.get("/")
async def appointments(user: dict = Depends(verify_token)):
    user_appointments = get_appointments(user["email"])
    serialized = serialize_list(user_appointments)
    return {
        "success": True,
        "data": serialized,
    }


@router.delete("/{appointment_id}")
async def remove_appointment(appointment_id: str, user: dict = Depends(verify_token)):
    success = delete_appointment(user["email"], appointment_id)
    if success:
        return {"success": True, "message": "Appointment deleted successfully"}
    return {"success": False, "message": "Appointment not found or already cancelled"}
