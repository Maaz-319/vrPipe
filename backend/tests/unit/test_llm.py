from typing import Any
from unittest.mock import patch

import httpx2
import pytest
from langchain_core.messages import AIMessage, ToolMessage
from openai import APIStatusError, BadRequestError, RateLimitError
from pydantic import BaseModel

from app.agent.events import bind_writer, unbind_writer
from app.agent.llm import StructuredOutputError, is_retryable_model_error, structured
from app.config import settings
from tests.conftest import ToolCallingFake


class Sample(BaseModel):
    title: str
    count: int


def _answer(args: dict[str, Any], call_id: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": "Sample", "args": args, "id": call_id}],
        response_metadata={"model_name": "fake-answering-model"},
        usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110},
    )


def _fake(*answers: AIMessage) -> ToolCallingFake:
    return ToolCallingFake(messages=iter(answers))


async def _ask(model: ToolCallingFake):
    with patch("app.agent.llm.get_model", autospec=True, return_value=model):
        return await structured(
            "small", Sample, system="Return a sample.", user="<x>1</x>", node="intake"
        )


async def test_valid_answer_returns_value_and_answering_model() -> None:
    model = _fake(_answer({"title": "ok", "count": 1}, "c1"))

    result = await _ask(model)

    assert result.value == Sample(title="ok", count=1)
    assert result.model == "fake-answering-model"
    assert len(model.seen) == 1


async def test_bad_answer_is_retried_with_the_error_text() -> None:
    model = _fake(
        _answer({"title": "ok", "count": "many"}, "c1"),
        _answer({"title": "ok", "count": 2}, "c2"),
    )

    result = await _ask(model)

    assert result.value.count == 2
    assert (result.tokens_in, result.tokens_out) == (200, 20)
    feedback = model.seen[1][-1]
    assert isinstance(feedback, ToolMessage)
    assert feedback.tool_call_id == "c1"
    assert "count" in str(feedback.content)


async def test_three_bad_answers_raise_structured_output_error() -> None:
    model = _fake(*(_answer({"title": "ok"}, f"c{i}") for i in range(3)))

    with pytest.raises(StructuredOutputError) as error:
        await _ask(model)

    assert error.value.node == "intake"
    assert error.value.schema_name == "Sample"
    assert len(model.seen) == 3
    assert (error.value.tokens_in, error.value.tokens_out) == (300, 30)
    assert error.value.model == "fake-answering-model"


async def test_failed_call_emits_llm_call_with_spent_tokens() -> None:
    model = _fake(*(_answer({"title": "ok"}, f"c{i}") for i in range(3)))
    written: list[dict[str, Any]] = []
    token = bind_writer(written.append)
    try:
        with pytest.raises(StructuredOutputError):
            await _ask(model)
    finally:
        unbind_writer(token)

    [event] = written
    assert event["kind"] == "llm_call"
    assert event["node"] == "intake"
    assert event["payload"]["tier"] == "small"
    assert (event["payload"]["tokens_in"], event["payload"]["tokens_out"]) == (300, 30)


async def test_provider_schema_rejection_counts_as_a_retry() -> None:
    model = _fake(_answer({"title": "ok", "count": 3}, "c1"))
    model.rejections = 1

    result = await _ask(model)

    assert result.value.count == 3
    assert "tool call validation failed" in str(model.seen[1][-1].content)


async def test_transport_errors_are_retried_without_schema_feedback() -> None:
    model = _fake(_answer({"title": "ok", "count": 4}, "c1"))
    model.transport_failures = 2

    with patch("asyncio.sleep", autospec=True) as sleep:
        result = await _ask(model)

    assert result.value.count == 4
    assert len(model.seen) == 3
    assert all(len(messages) == 2 for messages in model.seen)
    waits = [call.args[0] for call in sleep.await_args_list]
    assert len(waits) == 2
    assert all(2 <= wait <= 31 for wait in waits)


async def test_transport_errors_past_the_limit_are_raised() -> None:
    model = _fake(_answer({"title": "ok", "count": 5}, "c1"))
    model.transport_failures = settings.LLM_MAX_RETRIES + 1

    with patch("asyncio.sleep", autospec=True), pytest.raises(RateLimitError):
        await _ask(model)

    assert len(model.seen) == settings.LLM_MAX_RETRIES + 1


def _status_error(
    kind: type[APIStatusError], code: int, message: str
) -> APIStatusError:
    request = httpx2.Request("POST", "http://x")
    return kind(message, response=httpx2.Response(code, request=request), body=None)


def test_only_transport_and_tool_call_rejections_are_retryable() -> None:
    assert is_retryable_model_error(_status_error(RateLimitError, 429, "slow down"))
    assert is_retryable_model_error(
        _status_error(BadRequestError, 400, "tool call validation failed: x")
    )
    assert not is_retryable_model_error(
        _status_error(APIStatusError, 402, "Payment Required")
    )
    assert not is_retryable_model_error(
        _status_error(BadRequestError, 400, "Organization has been restricted")
    )
    assert not is_retryable_model_error(KeyError("facts"))
