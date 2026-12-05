from typing import Literal

from pydantic import BaseModel

ServiceState = Literal["ok", "error"]


class HealthResponse(BaseModel):
    status: ServiceState
    db: ServiceState
    runner: ServiceState
    omniroute: ServiceState
    rag: Literal["ok", "stale"]
