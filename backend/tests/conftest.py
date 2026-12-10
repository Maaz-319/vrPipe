import pytest
from langchain_core.language_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app.agent.nodes import reproduction


@pytest.fixture
def offline_reproduction(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real reproduction node with a model that stops at once and no VAmPI operations, so the full graph runs without an LLM or the VAmPI files."""
    monkeypatch.setattr(
        reproduction,
        "get_model",
        lambda tier: GenericFakeChatModel(messages=iter([AIMessage(content="done")])),
    )
    monkeypatch.setattr(reproduction, "vampi_operations", list)
