from typing import Annotated

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.api.problems import PROBLEM_RESPONSES
from app.db.session import get_session
from app.schemas.settings import SettingsRequest, SettingsResponse
from app.services import settings as settings_service

router = APIRouter(prefix="/settings", tags=["settings"], responses=PROBLEM_RESPONSES)

Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("", operation_id="getSettings")
async def get_settings(session: Session) -> SettingsResponse:
    return await settings_service.get_settings(session)


@router.put("", operation_id="updateSettings")
async def update_settings(body: SettingsRequest, session: Session) -> SettingsResponse:
    return await settings_service.update_settings(session, body.review_all)
