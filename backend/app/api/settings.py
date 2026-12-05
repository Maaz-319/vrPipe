from fastapi import APIRouter

from app import fixtures
from app.api.problems import PROBLEM_RESPONSES
from app.schemas.settings import SettingsRequest, SettingsResponse

router = APIRouter(prefix="/settings", tags=["settings"], responses=PROBLEM_RESPONSES)


@router.get("", operation_id="getSettings")
async def get_settings() -> SettingsResponse:
    return fixtures.settings_response()


@router.put("", operation_id="updateSettings")
async def update_settings(body: SettingsRequest) -> SettingsResponse:
    return fixtures.settings_response(body.review_all)
