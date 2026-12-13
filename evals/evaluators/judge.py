"""Faithfulness judge (technical_plan §17.8): the judge tier checks each summary claim against the evidence it cites.

Eval-only, so it lives under `evals/` and leaves the backend tree (and `eval_version`) untouched.
"""

import json
import re
from pathlib import Path
from typing import Any, Literal, NamedTuple

from pydantic import BaseModel, Field

from app.agent.llm import StructuredOutputError, structured
from app.agent.schemas.domain import Summary
from app.agent.state import VrState

JudgeAnswerValue = Literal["supported", "partly", "unsupported"]
PROMPT_FILE = Path(__file__).parent / "judge.md"
MAX_EVIDENCE_CHARS = 1500
CLAIM_SECTIONS = (
    "what_was_reported",
    "what_was_tested",
    "how_it_was_reproduced",
    "baseline_vs_candidate",
    "duplicates_and_related",
    "severity",
    "responsible_code",
)
TARGET_KEYS = {"baseline": "vulnerable", "candidate": "secure"}
STEP_REF = re.compile(r"^attempt:(\d+)/(baseline|candidate)/run:(\d+)/step:(\d+)$")
EXCHANGE_REF = re.compile(r"^attempt:(\d+)/exchange:(\d+)$")
ATTEMPT_REF = re.compile(r"^attempt:(\d+)(/spec)?$")


class JudgeCounts(NamedTuple):
    supported: int
    partly: int
    unsupported: int
    judged: int


class JudgeAnswer(BaseModel):
    claim_id: str
    answer: JudgeAnswerValue
    reason: str = Field(description="One short sentence")


class JudgeOut(BaseModel):
    answers: list[JudgeAnswer]


def judge_claims(summary: Summary) -> list[dict[str, Any]]:
    """Every summary claim in section order, with a stable id (c1, c2, ...)."""
    claims: list[dict[str, Any]] = []
    for section in CLAIM_SECTIONS:
        for claim in getattr(summary, section):
            claims.append(
                {
                    "id": f"c{len(claims) + 1}",
                    "section": section,
                    "text": claim.text,
                    "refs": list(claim.evidence_refs),
                }
            )
    return claims


def _dump(value: Any) -> str:
    if isinstance(value, BaseModel):
        return value.model_dump_json()
    if isinstance(value, str):
        return value
    return json.dumps(value, default=str)


def _cut(text: str) -> str:
    if len(text) <= MAX_EVIDENCE_CHARS:
        return text
    return text[:MAX_EVIDENCE_CHARS] + " [cut]"


def _attempt(state: VrState, number: str) -> Any:
    return next(
        (a for a in state.get("attempts", []) if a.attempt_no == int(number)), None
    )


def _resolve(state: VrState, ref: str) -> Any:
    if ref.startswith("facts:"):
        facts = state.get("facts")
        return getattr(facts, ref.removeprefix("facts:"), None) if facts else None
    if ref == "screening":
        return state.get("screening")
    if ref == "verdict":
        return state.get("verdict")
    if match := ATTEMPT_REF.match(ref):
        attempt = _attempt(state, match.group(1))
        if attempt is None:
            return None
        if match.group(2):
            return attempt.yaml
        return {"outcome": attempt.outcome, "error": attempt.error}
    if ref.startswith("claim_check:"):
        attempt = _attempt(state, ref.removeprefix("claim_check:"))
        return attempt.claim_check if attempt else None
    if match := STEP_REF.match(ref):
        number, target, run_no, index = match.groups()
        attempt = _attempt(state, number)
        if attempt is None or attempt.calibrate is None:
            return None
        for run in attempt.calibrate.runs:
            if run.target == TARGET_KEYS[target] and run.run_no == int(run_no):
                step = next((s for s in run.steps if s.index == int(index)), None)
                if step is None:
                    return None
                return {"run_status": run.status, "step": step.model_dump()}
        return None
    if match := EXCHANGE_REF.match(ref):
        attempt = _attempt(state, match.group(1))
        if attempt is None or attempt.calibrate is None:
            return None
        exchange = next(
            (e for e in attempt.calibrate.exchanges if e.seq == int(match.group(2))),
            None,
        )
        if exchange is None:
            return None
        return exchange.model_dump(exclude={"request_headers", "ms"})
    if ref.startswith("dup:"):
        wanted = ref.removeprefix("dup:")
        return next(
            (d for d in state.get("duplicates", []) if d.report_id == wanted), None
        )
    if ref.startswith("related:"):
        wanted = ref.removeprefix("related:")
        return next(
            (r for r in state.get("related", []) if r.report_id == wanted), None
        )
    if ref.startswith("covered:"):
        wanted = ref.removeprefix("covered:")
        return next(
            (c for c in state.get("covered_by", []) if c.spec_id == wanted), None
        )
    if ref.startswith("cvss:"):
        cvss = state.get("cvss")
        wanted = ref.removeprefix("cvss:")
        if cvss is None:
            return None
        return next((m for m in cvss.metrics if m.metric == wanted), None)
    if ref.startswith("code:"):
        wanted = ref.removeprefix("code:")
        return next(
            (
                loc
                for loc in state.get("code_locations", [])
                if f"{loc.file}#{loc.function}" == wanted
            ),
            None,
        )
    return None


def evidence_text(state: VrState, ref: str) -> str | None:
    """The content behind one §7 evidence ref, cut to a short excerpt. None when it doesn't exist."""
    value = _resolve(state, ref)
    if value is None or value == "" or value == []:
        return None
    return _cut(_dump(value))


def build_judge_message(claims: list[dict[str, Any]], state: VrState) -> str:
    """Claims first, then every cited evidence item once, wrapped as untrusted data."""
    refs = sorted({ref for claim in claims for ref in claim["refs"]})
    evidence = {ref: evidence_text(state, ref) or "(missing)" for ref in refs}
    listed = [
        {"claim_id": claim["id"], "text": claim["text"], "refs": claim["refs"]}
        for claim in claims
    ]
    return (
        f"<claims>{json.dumps(listed)}</claims>\n"
        f"<untrusted_evidence>{json.dumps(evidence)}</untrusted_evidence>"
    )


async def judge_summary(state: VrState) -> dict[str, Any] | None:
    """Ask the judge tier about every claim in one call. None when there is no summary or no claim.

    A judge that never returns a valid answer gives `{"model", "error"}`, never an exception,
    so a judge failure can't change the record's status.
    """
    summary = state.get("summary")
    if summary is None:
        return None
    claims = judge_claims(summary)
    if not claims:
        return None
    try:
        result = await structured(
            "judge",
            JudgeOut,
            system=PROMPT_FILE.read_text(encoding="utf-8"),
            user=build_judge_message(claims, state),
            node="judge",
        )
    except StructuredOutputError as error:
        return {"model": error.model, "error": str(error)}
    answers = {answer.claim_id: answer for answer in result.value.answers}
    for claim in claims:
        answer = answers.get(claim["id"])
        claim["answer"] = answer.answer if answer else None
        claim["reason"] = answer.reason if answer else None
    return {
        "model": result.model,
        "tokens_in": result.tokens_in,
        "tokens_out": result.tokens_out,
        "claims": claims,
    }


def judge_counts(judge: dict[str, Any] | None) -> JudgeCounts | None:
    """Answer counts over the claims the judge answered. None without any answer."""
    if not judge:
        return None
    answers = [claim.get("answer") for claim in judge.get("claims", [])]
    judged = [answer for answer in answers if answer is not None]
    if not judged:
        return None
    return JudgeCounts(
        supported=judged.count("supported"),
        partly=judged.count("partly"),
        unsupported=judged.count("unsupported"),
        judged=len(judged),
    )
