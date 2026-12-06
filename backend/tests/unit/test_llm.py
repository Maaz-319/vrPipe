from collections.abc import Sequence
from typing import Any
from unittest.mock import patch

import httpx2
import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatResult
from openai import BadRequestError
from pydantic import BaseModel, Field

from app.agent.llm import StructuredOutputError, structured


class Sample(BaseModel):
    title: str
    count: int


class ToolCallingFake(GenericFakeChatModel):
    seen: list[list[BaseMessage]] = Field(default_factory=list)
    rejections: int = 0

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ToolCallingFake":
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.seen.append(list(messages))
        if self.rejections:
            self.rejections -= 1
            raise BadRequestError(
                "Error code: 400 - tool call validation failed: missing properties",
                response=httpx2.Response(
                    400, request=httpx2.Request("POST", "http://x")
                ),
                body=None,
            )
        return super()._generate(messages, stop, run_manager, **kwargs)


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


async def test_provider_schema_rejection_counts_as_a_retry() -> None:
    model = _fake(_answer({"title": "ok", "count": 3}, "c1"))
    model.rejections = 1

    result = await _ask(model)

    assert result.value.count == 3
    assert "tool call validation failed" in str(model.seen[1][-1].content)
