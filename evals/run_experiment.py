"""Run one eval experiment and write one record per report (technical_plan §17.3-17.5).

Start it with `scripts/run_eval.sh`, which computes eval_version on the host and runs this
inside the backend container. Finished (`ok` or `failed`) records are skipped, so a stopped run
can be started again with the same arguments.
"""

import argparse
import asyncio
import logging
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import httpx
from evaluators.judge import judge_summary
from labels import Label, Split, load_labels
from langchain_core.runnables import RunnableConfig
from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith import Client, trace
from langsmith.utils import LangSmithError
from records import (
    Experiment,
    Outputs,
    RecordStatus,
    RunEnv,
    RunRecord,
    Usage,
    is_infra_error,
    next_status,
    outputs_from_baseline,
    outputs_from_state,
    read_record,
    run_dir,
    write_record,
)
from sqlalchemy.ext.asyncio import create_async_engine

from app.agent.baseline import run_baseline
from app.agent.graph import build_graph
from app.agent.openapi_index import OPENAPI_FILE, load_operations
from app.agent.schemas.enums import HttpMethod
from app.agent.schemas.runner import RunnerHealth
from app.agent.state import VrState
from app.config import settings
from app.db import repo
from app.db.models import Report
from app.db.session import SessionMaker
from app.main import open_checkpointer
from app.rag.runtime import build_store, rag_collections
from app.runner_client import RunnerClient
from app.services.events import EventBus
from app.services.jobs import JobRunner

logger = logging.getLogger(__name__)

HEALTH_TIMEOUT_SECONDS = 10
DONE = {"ok", "failed"}
type RunResult = tuple[
    Outputs | None, Usage, list[str], str | None, dict[str, Any] | None
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["full", "llm_only"], required=True)
    parser.add_argument("--rag", choices=["on", "off"], default="on")
    parser.add_argument("--run", type=int, required=True)
    parser.add_argument("--split", choices=["test", "dev"], default="test")
    parser.add_argument(
        "--explain", action="store_true", help="audit raw duplicate candidate scores"
    )
    parser.add_argument("--only", help="comma-separated report ids, e.g. E-001,E-002")
    parser.add_argument("--judge", action="store_true")
    parser.add_argument("--ran-by", required=True, help="your initials, e.g. MA")
    parser.add_argument("--eval-version", required=True, help=argparse.SUPPRESS)
    parser.add_argument("--git-sha", required=True, help=argparse.SUPPRESS)
    parser.add_argument("--vampi-commit", required=True, help=argparse.SUPPRESS)
    return parser.parse_args()


def experiment_key(target: str, rag: str) -> Experiment:
    if target == "llm_only":
        return "llm_only"
    return "full_rag_on" if rag == "on" else "full_rag_off"


def select_labels(split: Split, only: str | None) -> list[Label]:
    labels = [label for label in load_labels() if label.split == split]
    if only:
        wanted = {item.strip() for item in only.split(",") if item.strip()}
        unknown = wanted - {label.id for label in labels}
        if unknown:
            raise SystemExit(f"not in the {split} split: {sorted(unknown)}")
        labels = [label for label in labels if label.id in wanted]
    return labels


async def build_env(args: argparse.Namespace) -> RunEnv:
    async with httpx.AsyncClient() as http:
        response = await http.get(
            f"{settings.RUNNER_URL}/health", timeout=HEALTH_TIMEOUT_SECONDS
        )
    response.raise_for_status()
    health = RunnerHealth.model_validate(response.json())
    return RunEnv(
        models={
            "small": settings.MODEL_SMALL,
            "large": settings.MODEL_LARGE,
            "judge": settings.MODEL_JUDGE,
        },
        exploitspec=health.exploitspec_version,
        vampi_commit=args.vampi_commit,
        git_sha=args.git_sha,
    )


def check_same_setup(folder: Path, env: RunEnv) -> None:
    for path in sorted(folder.glob("*.json")):
        record = read_record(path)
        if record is not None and not record.env.same_setup(env):
            raise SystemExit(
                f"{path} was run with a different setup "
                f"(models, VAmPI commit or ExploitSpec). Use another --run number."
            )


def trace_url(run_id: uuid.UUID) -> str | None:
    if not settings.LANGSMITH_API_KEY:
        return None
    wait_for_all_tracers()
    client = Client(api_key=settings.LANGSMITH_API_KEY)
    try:
        return client.get_run_url(
            run=client.read_run(run_id), project_name=settings.LANGSMITH_PROJECT
        )
    except LangSmithError:
        logger.warning("no LangSmith trace found for run %s", run_id)
        return None


class Experimenter:
    def __init__(
        self,
        args: argparse.Namespace,
        experiment: Experiment,
        env: RunEnv,
        folder: Path,
        jobs: JobRunner | None,
        methods_by_operation: dict[str, HttpMethod],
    ) -> None:
        self.args = args
        self.experiment: Experiment = experiment
        self.env = env
        self.folder = folder
        self.jobs = jobs
        self.methods_by_operation = methods_by_operation
        self.slots = asyncio.Semaphore(settings.MAX_CONCURRENT_REPORTS)

    def run_name(self, label: Label) -> str:
        return f"{self.experiment} run{self.args.run} {label.id}"

    def run_metadata(self, label: Label) -> dict[str, object]:
        return {
            "report_id": label.id,
            "experiment": self.experiment,
            "run": self.args.run,
            "eval_version": self.args.eval_version,
        }

    def trace_config(self, label: Label, run_id: uuid.UUID) -> RunnableConfig:
        return {
            "run_id": run_id,
            "run_name": self.run_name(label),
            "tags": ["eval", self.experiment],
            "metadata": self.run_metadata(label),
        }

    async def run_one(self, label: Label) -> None:
        path = self.folder / f"{label.id}.json"
        previous = read_record(path)
        if previous is not None and previous.status in DONE:
            print(f"{label.id}: already {previous.status}, skipped")
            return
        async with self.slots:
            run_id = uuid.uuid4()
            started = time.perf_counter()
            if self.experiment == "llm_only":
                result = await self.run_llm_only(label, run_id)
            else:
                result = await self.run_full(label, run_id)
            outputs, usage, models, error, judge = result
            usage.latency_s = round(time.perf_counter() - started, 1)
            status: RecordStatus = "ok"
            infra_count = previous.attempts_on_infra_error if previous else 0
            if error is not None:
                status, infra_count = next_status(previous, is_infra_error(error))
            record = RunRecord(
                report_id=label.id,
                experiment=self.experiment,
                run=self.args.run,
                eval_version=self.args.eval_version,
                status=status,
                attempts_on_infra_error=infra_count,
                outputs=outputs,
                usage=usage,
                env=self.env.model_copy(update={"answering_models": models}),
                judge=judge,
                langsmith_url=trace_url(run_id),
                ran_by=self.args.ran_by,
                finished_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                error=error,
            )
            write_record(path, record)
            verdict = outputs.verdict if outputs else None
            print(f"{label.id}: {status} {verdict or ''} {error or ''}".rstrip())

    async def run_llm_only(self, label: Label, run_id: uuid.UUID) -> RunResult:
        report_md = label.report_path().read_text(encoding="utf-8")
        try:
            with trace(
                name=self.run_name(label),
                run_type="chain",
                run_id=run_id,
                tags=["eval", self.experiment],
                metadata=self.run_metadata(label),
                inputs={"report_id": label.id},
            ):
                result = await run_baseline(report_md)
        except Exception as error:
            logger.exception("%s: baseline call failed", label.id)
            return (
                None,
                Usage(latency_s=0),
                [],
                f"{type(error).__name__}: {error}",
                None,
            )
        usage = Usage(
            latency_s=0,
            tokens_in=result.tokens_in,
            tokens_out=result.tokens_out,
            llm_calls=1,
        )
        outputs = outputs_from_baseline(result.value, label.canary)
        return outputs, usage, [result.model], None, None

    async def run_full(self, label: Label, run_id: uuid.UUID) -> RunResult:
        if self.jobs is None:
            raise RuntimeError("full runs need the job runner")
        async with SessionMaker() as session:
            report_id = await repo.next_report_id(session)
            await repo.create_report(
                session,
                Report(
                    id=report_id,
                    filename=label.file,
                    original_md=label.report_path().read_text(encoding="utf-8"),
                    source="eval",
                    status="uploaded",
                ),
            )
            await session.commit()
        print(f"{label.id}: running as {report_id}")
        await self.jobs.submit(
            report_id,
            eval_mode=True,
            rag_enabled=self.experiment == "full_rag_on",
            dup_check_explain=self.args.explain,
            trace=self.trace_config(label, run_id),
        )
        await self.jobs.wait(report_id)
        async with SessionMaker() as session:
            report = await repo.get_report(session, report_id)
            events = await repo.list_audit_events(session, report_id)
        llm_calls = [event for event in events if event.kind == "llm_call"]
        usage = Usage(
            latency_s=0,
            tokens_in=sum(event.tokens_in or 0 for event in llm_calls),
            tokens_out=sum(event.tokens_out or 0 for event in llm_calls),
            tool_calls=sum(event.kind == "tool_call" for event in events),
            llm_calls=len(llm_calls),
        )
        models = sorted({event.model for event in llm_calls if event.model})
        if report is None or report.status == "failed":
            error = report.error if report else "report row missing"
            return None, usage, models, error or "failed", None
        snapshot = await self.jobs.graph.aget_state(
            {"configurable": {"thread_id": report_id}}
        )
        state = cast(VrState, snapshot.values)
        outputs = outputs_from_state(state, self.methods_by_operation, label.canary)
        judge = await self.run_judge(label, state) if self.args.judge else None
        return outputs, usage, models, None, judge

    async def run_judge(self, label: Label, state: VrState) -> dict[str, Any] | None:
        with trace(
            name=f"{self.run_name(label)} judge",
            run_type="chain",
            tags=["eval", "judge"],
            metadata=self.run_metadata(label),
            inputs={"report_id": label.id},
        ):
            judge = await judge_summary(state)
        if judge is not None and "error" in judge:
            print(f"{label.id}: judge failed: {judge['error']}")
        return judge


async def run(args: argparse.Namespace) -> int:
    if args.judge and args.target == "llm_only":
        print("--judge only runs on full experiments")
        return 1
    split: Split = args.split
    labels = select_labels(split, args.only)
    if split == "test":
        unreviewed = [label.id for label in labels if not label.reviewed]
        if unreviewed:
            print(f"refusing: test reports without a valid reviewed_by: {unreviewed}")
            return 1
    experiment = experiment_key(args.target, args.rag)
    env = await build_env(args)
    folder = run_dir(args.eval_version, experiment, args.run)
    check_same_setup(folder, env)
    operations = load_operations(Path(settings.VAMPI_DIR) / OPENAPI_FILE)
    methods_by_operation: dict[str, HttpMethod] = {
        op.operation_id: op.method for op in operations
    }
    print(f"{experiment} run{args.run} on {len(labels)} {split} reports -> {folder}")

    if experiment == "llm_only":
        experimenter = Experimenter(
            args, experiment, env, folder, None, methods_by_operation
        )
        await asyncio.gather(*(experimenter.run_one(label) for label in labels))
        return 0

    checkpoint_pool, saver = await open_checkpointer()
    http = httpx.AsyncClient()
    rag_engine = create_async_engine(settings.sqlalchemy_url)
    store = build_store(rag_engine, rag_collections())
    try:
        await store.initialize()
        jobs = JobRunner(
            build_graph(saver),
            EventBus(SessionMaker),
            SessionMaker,
            RunnerClient(http, settings.RUNNER_URL),
            store,
        )
        experimenter = Experimenter(
            args, experiment, env, folder, jobs, methods_by_operation
        )
        await asyncio.gather(*(experimenter.run_one(label) for label in labels))
    finally:
        await http.aclose()
        await rag_engine.dispose()
        await checkpoint_pool.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(run(parse_args())))
