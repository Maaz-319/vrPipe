from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import repo
from app.schemas.settings import SettingsResponse

REVIEW_ALL = "review_all"


async def get_settings(session: AsyncSession) -> SettingsResponse:
    """The `review_all` toggle and when it last changed. The migration seeds the row."""
    row = await repo.get_setting_row(session, REVIEW_ALL)
    if row is None or row.updated_at is None:
        raise ValueError(f"app_settings row {REVIEW_ALL!r} is missing")
    return SettingsResponse(review_all=row.value, updated_at=row.updated_at)


async def update_settings(session: AsyncSession, review_all: bool) -> SettingsResponse:
    await repo.set_setting(session, REVIEW_ALL, review_all)
    await session.commit()
    return await get_settings(session)
