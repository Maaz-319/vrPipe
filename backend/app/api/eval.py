from pathlib import Path

from fastapi import APIRouter

from app.api.problems import PROBLEM_RESPONSES
from app.config import settings
from app.schemas.eval import LatestEval
from app.services.errors import ServiceError

router = APIRouter(prefix="/eval", tags=["eval"], responses=PROBLEM_RESPONSES)

LATEST_FILE = Path("results") / "latest.json"


@router.get("/latest", operation_id="getLatestEval")
async def latest_eval() -> LatestEval:
    """The exported eval results (technical_plan §17.10). 404 `eval_not_found` before the first export."""
    path = Path(settings.EVALS_DIR) / LATEST_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise ServiceError(
            "eval_not_found", "No eval results yet. Run evals/export_results.py."
        ) from error
    return LatestEval.model_validate_json(text)
