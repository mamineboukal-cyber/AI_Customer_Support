"""Settings: chat page texts ("ui") and store facts for the bot ("store")."""
from fastapi import APIRouter, Body

from app.api.admin.common import DetailErrorRoute, _error
from app.services import settings

router = APIRouter(route_class=DetailErrorRoute)


@router.get("/settings")
def list_settings():
    """Every setting with its value, kind and updated_at."""
    try:
        return {"settings": settings.list_settings()}
    except Exception as e:
        return _error(500, f"could not read the settings: {type(e).__name__}: {e}")


@router.patch("/settings")
def update_settings(body: object = Body(..., examples=[{"support_hours": "Every day, 10:00-20:00"}])):
    """{"key": "new value", ...}: every change or none, in one transaction. Values are
    trimmed; unknown keys, empty or too long values are refused (422)."""
    try:
        return {"settings": settings.update_settings(body)}
    except settings.SettingsError as e:
        return _error(422, str(e), errors=e.errors)
    except Exception as e:
        return _error(500, f"could not save the settings: {type(e).__name__}: {e}")
