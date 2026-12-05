from typing import Any

from fastapi import APIRouter

from app import fixtures
from app.api.problems import PROBLEM_RESPONSES

router = APIRouter(prefix="/eval", tags=["eval"], responses=PROBLEM_RESPONSES)


@router.get("/latest", operation_id="getLatestEval")
async def latest_eval() -> dict[str, Any]:
    return fixtures.EVAL_LATEST
