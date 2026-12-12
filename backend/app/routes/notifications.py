from fastapi import APIRouter, Depends, Query

from app.services.notification_history_service import (
    delete_notification_for_user,
    get_notifications_for_user,
    mark_notification_read,
)
from app.utils.auth_middleware import verify_token
from app.utils.serializer import serialize_list

router = APIRouter()


@router.get("/")
def get_notifications(
    limit: int = Query(30, ge=1, le=100),
    user: dict = Depends(verify_token),
):
    items = get_notifications_for_user(user["email"], limit=limit)
    serialized = serialize_list(items)
    return {
        "success": True,
        "notifications": serialized,
        "data": serialized,
    }


@router.post("/{notification_id}/read")
def mark_read(notification_id: str, user: dict = Depends(verify_token)):
    ok = mark_notification_read(user["email"], notification_id)
    return {"success": ok}


@router.delete("/{notification_id}")
def remove_notification(notification_id: str, user: dict = Depends(verify_token)):
    ok = delete_notification_for_user(user["email"], notification_id)
    return {"success": ok}
