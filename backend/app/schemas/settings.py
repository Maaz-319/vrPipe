from datetime import datetime

from pydantic import BaseModel


class SettingsRequest(BaseModel):
    review_all: bool


class SettingsResponse(BaseModel):
    review_all: bool
    updated_at: datetime
