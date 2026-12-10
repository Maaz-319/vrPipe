from langchain_core.runnables import RunnableConfig
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

SESSION_MAKER_CONFIG_KEY = "session_maker"


class MissingSessionMakerError(KeyError):
    """The graph ran without a session maker in `config["configurable"]`."""


def session_maker_from(config: RunnableConfig) -> async_sessionmaker[AsyncSession]:
    """The session maker a node must use to read app tables."""
    session_maker = config.get("configurable", {}).get(SESSION_MAKER_CONFIG_KEY)
    if session_maker is None:
        raise MissingSessionMakerError(SESSION_MAKER_CONFIG_KEY)
    return session_maker
