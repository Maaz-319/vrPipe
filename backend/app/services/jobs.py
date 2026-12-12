import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.github_runtime import GITHUB_CONFIG_KEY
from app.agent.routing import EVAL_MODE_KEY
from app.agent.sandbox import RUNNER_CONFIG_KEY, SandboxRunner
from app.agent.schemas.enums import Status
from app.agent.state import VrState
from app.config import settings
from app.db import repo
from app.db.runtime import SESSION_MAKER_CONFIG_KEY
from app.rag.history import update_history
from app.rag.runtime import STORE_CONFIG_KEY, RagStore
from app.runner_client import Runner
from app.services import reports
from app.services.events import EventBus
from app.services.github import GitHubService

logger = logging.getLogger(__name__)

JOB_NODE = "job"
INTERRUPT_KEY = "__interrupt__"


@dataclass
class _RunState:
    """Per-run bookkeeping. A node's status change waits for its update, so it lands after stage_finished."""

    current_node: str = JOB_NODE
    pending_status: dict[str, Status] = field(default_factory=dict)


class JobRunner:
    """Runs reports through the graph as background tasks (architecture §3.2). Thread ID = report ID."""

    def __init__(
        self,
        graph: CompiledStateGraph,
        events: EventBus,
        session_maker: async_sessionmaker[AsyncSession],
        runner: Runner,
        store: RagStore | None = None,
        github: GitHubService | None = None,
    ) -> None:
        self.graph = graph
        self.events = events
        self.session_maker = session_maker
        self.runner = SandboxRunner(runner)
        self.store = store
        self.github = github
        self.semaphore = asyncio.Semaphore(settings.MAX_CONCURRENT_REPORTS)
        self.tasks: dict[str, asyncio.Task[None]] = {}

    async def submit(
        self,
        report_id: str,
        *,
        eval_mode: bool = False,
        rag_enabled: bool | None = None,
        dup_check_explain: bool = False,
        trace: RunnableConfig | None = None,
    ) -> None:
        """Start a new report: set `processing` and run the graph from START.

        Eval runs pass `eval_mode` (stop after review routing), `rag_enabled` to override
        the setting, and `trace` (run_id, tags, metadata) for their LangSmith trace.
        """
        async with self.session_maker() as session:
            report = await repo.get_report(session, report_id)
            if report is None:
                raise ValueError(f"report {report_id} not found")
            graph_input: VrState = {
                "report_id": report.id,
                "source": report.source,
                "report_md": report.original_md,
                "rag_enabled": settings.RAG_ENABLED
                if rag_enabled is None
                else rag_enabled,
                "dup_check_explain": dup_check_explain,
            }
            await self.set_status(session, report_id, "processing")
        self._start(report_id, graph_input, eval_mode=eval_mode, trace=trace)

    async def set_status(
        self,
        session: AsyncSession,
        report_id: str,
        to: Status,
        *,
        node: str | None = None,
        error: str | None = None,
        clear_error: bool = False,
    ) -> None:
        """Change the report's status, then mirror it onto its history row if it has one."""
        await reports.set_status(
            session,
            self.events,
            report_id,
            to,
            node=node,
            error=error,
            clear_error=clear_error,
        )
        if self.store is None:
            return
        try:
            await update_history(self.store, report_id, {"status": to})
        except Exception:
            logger.exception("report %s: history status update failed", report_id)

    def resume(self, report_id: str) -> None:
        """Continue a report from its last checkpoint. The caller makes sure its status is `processing`."""
        self._start(report_id, None)

    def resume_with(self, report_id: str, value: dict[str, Any]) -> None:
        """Continue a report paused at an interrupt, handing `value` to it. The caller makes sure its status is `processing`."""
        self._start(report_id, Command(resume=value))

    async def recover(self) -> None:
        """Resume every report that was still `processing` when the backend stopped. Eval reports are left to the eval script."""
        async with self.session_maker() as session:
            report_ids = await repo.list_report_ids_by_status(
                session, "processing", exclude_source="eval"
            )
        for report_id in report_ids:
            logger.info("resuming %s", report_id)
            self.resume(report_id)

    async def shutdown(self) -> None:
        """Cancel running reports without failing them, so recovery resumes them."""
        tasks = list(self.tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def wait(self, report_id: str) -> None:
        """Wait until a running report's task ends. Returns at once if it is not running."""
        task = self.tasks.get(report_id)
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)

    def _start(
        self,
        report_id: str,
        graph_input: VrState | Command | None,
        *,
        eval_mode: bool = False,
        trace: RunnableConfig | None = None,
    ) -> None:
        if report_id in self.tasks:
            raise RuntimeError(f"report {report_id} is already running")
        task = asyncio.create_task(self._run(report_id, graph_input, eval_mode, trace))
        self.tasks[report_id] = task
        task.add_done_callback(lambda _: self.tasks.pop(report_id, None))

    async def _run(
        self,
        report_id: str,
        graph_input: VrState | Command | None,
        eval_mode: bool = False,
        trace: RunnableConfig | None = None,
    ) -> None:
        config: RunnableConfig = {
            **(trace or {}),
            "configurable": {
                "thread_id": report_id,
                RUNNER_CONFIG_KEY: self.runner,
                STORE_CONFIG_KEY: self.store,
                SESSION_MAKER_CONFIG_KEY: self.session_maker,
                EVAL_MODE_KEY: eval_mode,
                GITHUB_CONFIG_KEY: self.github,
            },
        }
        run = _RunState()
        deadline = asyncio.timeout(settings.REPORT_TIMEOUT_SECONDS)
        async with self.semaphore:
            try:
                async with deadline:
                    async for mode, chunk in self.graph.astream(
                        graph_input, config, stream_mode=["updates", "custom"]
                    ):
                        if not isinstance(chunk, dict):
                            raise TypeError(f"unexpected {mode} chunk: {chunk!r}")
                        if mode == "custom":
                            await self._on_custom(report_id, run, chunk)
                        else:
                            await self._on_updates(report_id, run, chunk)
            except TimeoutError as exc:
                message = "timeout" if deadline.expired() else f"TimeoutError: {exc}"
                logger.warning("report %s failed: %s", report_id, message)
                await self._fail(report_id, run.current_node, message)
            except Exception as exc:
                logger.exception("report %s failed", report_id)
                await self._fail(
                    report_id, run.current_node, f"{type(exc).__name__}: {exc}"
                )

    async def _on_custom(
        self, report_id: str, run: _RunState, chunk: dict[str, Any]
    ) -> None:
        kind, node, payload = chunk["kind"], chunk["node"], chunk["payload"]
        run.current_node = node
        if kind == "status_changed":
            run.pending_status[node] = payload["to"]
            return
        async with self.session_maker() as session:
            if kind == "stage_started":
                await reports.set_stage(session, report_id, payload["stage"])
            await self.events.record(session, report_id, kind, node, payload)

    async def _on_updates(
        self, report_id: str, run: _RunState, chunk: dict[str, Any]
    ) -> None:
        async with self.session_maker() as session:
            if INTERRUPT_KEY in chunk:
                await self.set_status(session, report_id, "awaiting_review")
                return
            for update in chunk.values():
                if update:
                    await reports.apply_node_update(session, report_id, update)
            await session.commit()
            for node in chunk:
                to = run.pending_status.pop(node, None)
                if to is not None:
                    await self.set_status(session, report_id, to, node=node)

    async def _fail(self, report_id: str, node: str, message: str) -> None:
        async with self.session_maker() as session:
            await self.events.record(
                session,
                report_id,
                "error",
                node,
                {"node": node, "message": message, "retryable": True},
            )
            await self.set_status(
                session, report_id, "failed", node=node, error=message
            )
