import logging
import time
from dataclasses import dataclass

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from openai import (
    APIConnectionError,
    APITimeoutError,
    BadRequestError,
    InternalServerError,
    RateLimitError,
)
from pydantic import BaseModel

from app.agent.events import emit_failed_llm_call
from app.agent.schemas.enums import Tier
from app.config import settings

SCHEMA_RETRIES = 2
PROVIDER_SCHEMA_REJECTION = "tool call validation failed"
RETRY_INITIAL_DELAY_SECONDS = 2.0
RETRY_MAX_DELAY_SECONDS = 30.0
TRANSPORT_ERRORS: tuple[type[Exception], ...] = (
    RateLimitError,
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
)
logger = logging.getLogger(__name__)


def is_retryable_model_error(error: BaseException) -> bool:
    """Transport errors and provider tool-call rejections are worth another try.

    Account problems (401, 402, 403) and other 4xx are not, so they fail fast.
    """
    if isinstance(error, TRANSPORT_ERRORS):
        return True
    return isinstance(error, BadRequestError) and PROVIDER_SCHEMA_REJECTION in str(
        error
    )


class StructuredOutputError(Exception):
    """A model kept answering outside the schema after every schema retry."""

    def __init__(
        self,
        node: str,
        schema_name: str,
        last_error: str,
        *,
        tier: Tier,
        model: str,
        tokens_in: int,
        tokens_out: int,
        latency_ms: int,
    ) -> None:
        super().__init__(f"{node}: no valid {schema_name} after retries: {last_error}")
        self.node = node
        self.schema_name = schema_name
        self.last_error = last_error
        self.tier = tier
        self.model = model
        self.tokens_in = tokens_in
        self.tokens_out = tokens_out
        self.latency_ms = latency_ms


@dataclass(frozen=True)
class StructuredResult[T: BaseModel]:
    """The parsed answer, the model that answered, and usage summed over every attempt."""

    value: T
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int


def _tier_settings(tier: Tier) -> tuple[str, int]:
    match tier:
        case "small":
            return settings.MODEL_SMALL, settings.MAX_TOKENS_SMALL
        case "large":
            return settings.MODEL_LARGE, settings.MAX_TOKENS_LARGE
        case "judge":
            return settings.MODEL_JUDGE, settings.MAX_TOKENS_JUDGE


def get_model(tier: Tier) -> BaseChatModel:
    """Chat model for a tier through OmniRoute.

    The client never retries. Callers add transport retries with the §11 backoff,
    so the two layers never multiply.
    """
    model, max_tokens = _tier_settings(tier)
    if not model:
        raise ValueError(f"MODEL_{tier.upper()} is not set")
    return init_chat_model(
        model,
        model_provider="openai",
        base_url=settings.OMNIROUTE_BASE_URL,
        api_key=settings.OMNIROUTE_API_KEY,
        temperature=0,
        max_tokens=max_tokens,
        timeout=settings.LLM_TIMEOUT_SECONDS,
        max_retries=0,
    )


def _feedback(schema_name: str, error: str) -> str:
    return (
        f"Your answer did not match the {schema_name} schema: {error}\n"
        "Call the tool again with a corrected answer."
    )


def _retry_messages(
    raw: BaseMessage, schema_name: str, error: str
) -> list[BaseMessage]:
    feedback = _feedback(schema_name, error)
    if isinstance(raw, AIMessage) and raw.tool_calls:
        return [
            raw,
            *(
                ToolMessage(content=feedback, tool_call_id=call["id"] or "")
                for call in raw.tool_calls
            ),
        ]
    return [raw, HumanMessage(feedback)]


async def structured[T: BaseModel](
    tier: Tier, schema: type[T], *, system: str, user: str, node: str
) -> StructuredResult[T]:
    """Ask a tier for `schema` via function calling, with up to 2 schema retries.

    Raises StructuredOutputError when every attempt fails to parse or validate.
    A provider 400 that rejects the tool-call arguments (Groq validates them
    server-side) counts as a failed schema attempt too.
    The result carries the model that actually answered (NFR-X2), plus tokens
    and latency summed over all attempts for the `llm_call` event.
    """
    configured, _ = _tier_settings(tier)
    runnable = (
        get_model(tier)
        .with_structured_output(schema, method="function_calling", include_raw=True)
        .with_retry(
            retry_if_exception_type=TRANSPORT_ERRORS,
            stop_after_attempt=settings.LLM_MAX_RETRIES + 1,
            wait_exponential_jitter=True,
            exponential_jitter_params={
                "initial": RETRY_INITIAL_DELAY_SECONDS,
                "max": RETRY_MAX_DELAY_SECONDS,
            },
        )
    )
    messages: list[BaseMessage] = [SystemMessage(system), HumanMessage(user)]
    last_error = ""
    tokens_in = tokens_out = 0
    answered = ""
    started = time.perf_counter()
    for _ in range(SCHEMA_RETRIES + 1):
        try:
            result = await runnable.ainvoke(messages)
        except BadRequestError as error:
            if PROVIDER_SCHEMA_REJECTION not in str(error):
                raise
            last_error = str(error)
            messages.append(HumanMessage(_feedback(schema.__name__, last_error)))
            continue
        if not isinstance(result, dict):
            raise TypeError("Expected a raw structured-output result")
        raw: BaseMessage = result["raw"]
        if isinstance(raw, AIMessage) and raw.usage_metadata:
            tokens_in += raw.usage_metadata["input_tokens"]
            tokens_out += raw.usage_metadata["output_tokens"]
        answered = raw.response_metadata.get("model_name") or answered
        parsed = result["parsed"]
        if isinstance(parsed, schema):
            model = raw.response_metadata.get("model_name") or configured
            logger.info("%s answered by %s (%s tier)", node, model, tier)
            return StructuredResult(
                value=parsed,
                model=model,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                latency_ms=round((time.perf_counter() - started) * 1000),
            )
        parsing_error = result["parsing_error"]
        last_error = (
            str(parsing_error)
            if parsing_error is not None
            else "no tool call in the answer"
        )
        messages.extend(_retry_messages(raw, schema.__name__, last_error))
    error = StructuredOutputError(
        node,
        schema.__name__,
        last_error,
        tier=tier,
        model=answered or configured,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=round((time.perf_counter() - started) * 1000),
    )
    emit_failed_llm_call(error)
    raise error
