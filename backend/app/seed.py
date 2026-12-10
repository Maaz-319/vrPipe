import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.nodes.reproduction import vampi_operations
from app.agent.openapi_index import OpenApiOperation, map_claim
from app.agent.schemas.domain import ReportFacts
from app.agent.schemas.enums import HttpMethod, Status, Verdict, VulnClass
from app.config import settings
from app.db import repo
from app.db.models import Report, SavedSpec
from app.db.session import SessionMaker
from app.rag.facts_text import format_facts_text
from app.rag.history import history_doc
from app.rag.pipeline import ChunkIngestPipeline, IngestStats
from app.rag.runtime import SPEC_YAML_KEY, RagStore, build_store, rag_collections
from app.rag.types import HISTORY, SAVED_SPECS, SourceDoc

INDEX_FILE = "index.yaml"


class SeedError(ValueError):
    """The seed folder is incomplete or invalid. Nothing was written."""


class SeedEntry(BaseModel):
    """One entry of `knowledge/seed/index.yaml` (technical_plan §18.2)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    file: str
    group: Literal["A", "B", "C", "oos"]
    vuln_class: VulnClass
    operation_ids: list[str]
    methods: list[HttpMethod]
    verdict: Verdict
    status: Status
    spec: str | None
    facts: str
    decided_at: date


@dataclass(frozen=True)
class SeedSpec:
    id: str
    name: str
    yaml: str


@dataclass(frozen=True)
class Seed:
    entry: SeedEntry
    report_md: str
    facts: ReportFacts
    spec: SeedSpec | None


@dataclass(frozen=True)
class SeedRecords:
    report: Report
    saved_spec: SavedSpec | None
    history: SourceDoc
    saved_spec_doc: SourceDoc | None


_ENTRIES = TypeAdapter(list[SeedEntry])


def load_index(seed_dir: Path) -> list[SeedEntry]:
    """Parse and validate `index.yaml`. Raises SeedError if it is missing or invalid."""
    path = seed_dir / INDEX_FILE
    try:
        return _ENTRIES.validate_python(yaml.safe_load(path.read_text()))
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise SeedError(f"{path}: {error}") from error


def _read(path: Path, problems: list[str]) -> str | None:
    try:
        return path.read_text()
    except OSError:
        problems.append(f"{path}: missing")
        return None


def _facts(path: Path, problems: list[str]) -> ReportFacts | None:
    text = _read(path, problems)
    if text is None:
        return None
    try:
        return ReportFacts.model_validate_json(text)
    except ValidationError as error:
        problems.append(f"{path}: invalid facts ({error.error_count()} errors)")
        return None


def _spec(path: Path, problems: list[str]) -> SeedSpec | None:
    text = _read(path, problems)
    if text is None:
        return None
    try:
        loaded = yaml.safe_load(text)
    except yaml.YAMLError:
        loaded = None
    if not isinstance(loaded, dict):
        problems.append(f"{path}: not a YAML mapping")
        return None
    spec_id, name = loaded.get("id"), loaded.get("name")
    if not isinstance(spec_id, str) or not isinstance(name, str):
        problems.append(f"{path}: needs a string id and name")
        return None
    return SeedSpec(id=spec_id, name=name, yaml=text)


def read_seeds(seed_dir: Path, entries: list[SeedEntry]) -> list[Seed]:
    """Read every report, facts and spec file. Raises one SeedError listing every problem."""
    problems: list[str] = []
    seeds: list[Seed] = []
    for entry in entries:
        report_md = _read(seed_dir / entry.file, problems)
        facts = _facts(seed_dir / entry.facts, problems)
        spec = _spec(seed_dir / entry.spec, problems) if entry.spec else None
        if report_md is None or facts is None or (entry.spec and spec is None):
            continue
        seeds.append(Seed(entry, report_md, facts, spec))
    if problems:
        raise SeedError("\n".join(problems))
    return seeds


def seed_records(seed: Seed, operations: list[OpenApiOperation]) -> SeedRecords:
    """The DB rows and vector docs for one seed. Vector operation metadata comes from index.yaml."""
    entry = seed.entry
    mappings = [
        map_claim(claim.method, claim.path, operations).mapping
        for claim in seed.facts.endpoints
    ]
    facts_text = format_facts_text(seed.facts, mappings)
    facts = seed.facts.model_copy(update={"facts_text": facts_text})
    decided_at = datetime.combine(entry.decided_at, time(), tzinfo=UTC)
    operations_metadata: dict[str, Any] = {
        "vuln_class": entry.vuln_class,
        "operation_ids": entry.operation_ids,
        "methods": entry.methods,
    }
    report = Report(
        id=entry.id,
        title=facts.title,
        filename=Path(entry.file).name,
        original_md=seed.report_md,
        source="seed",
        status=entry.status,
        verdict=entry.verdict,
        decided_at=decided_at,
        facts=facts.model_dump(mode="json"),
    )
    history = history_doc(
        entry.id,
        "seed",
        facts_text,
        facts,
        mappings,
        verdict=entry.verdict,
        status=entry.status,
    )
    history = history.model_copy(
        update={"metadata": {**history.metadata, **operations_metadata}}
    )
    if seed.spec is None:
        return SeedRecords(report, None, history, None)
    saved_spec = SavedSpec(
        id=seed.spec.id,
        report_id=entry.id,
        vuln_class=entry.vuln_class,
        operation_ids=entry.operation_ids,
        methods=list(entry.methods),
        yaml=seed.spec.yaml,
        approved_at=decided_at,
    )
    saved_spec_doc = SourceDoc(
        source_id=seed.spec.id,
        text=f"{facts_text}\nspec: {seed.spec.name}",
        metadata={
            "spec_id": seed.spec.id,
            "report_id": entry.id,
            **operations_metadata,
            SPEC_YAML_KEY: seed.spec.yaml,
        },
    )
    return SeedRecords(report, saved_spec, history, saved_spec_doc)


async def save_seeds(session: AsyncSession, records: list[SeedRecords]) -> None:
    """Insert or update each seed's report and saved spec. The caller commits."""
    for record in records:
        report = record.report
        if await repo.get_report(session, report.id) is None:
            await repo.create_report(session, report)
        else:
            values = report.model_dump(exclude={"id", "created_at", "updated_at"})
            await repo.update_report(session, report.id, values)
        if record.saved_spec is not None:
            await repo.upsert_saved_spec(session, record.saved_spec)


async def index_seeds(
    store: RagStore, records: list[SeedRecords]
) -> dict[str, IngestStats]:
    """Upsert the seeds into `history` and `saved_specs`. Unchanged docs are not re-embedded."""
    pipeline = ChunkIngestPipeline(store)
    spec_docs = [r.saved_spec_doc for r in records if r.saved_spec_doc is not None]
    return {
        HISTORY: await pipeline.ingest(
            store.collections[HISTORY], [r.history for r in records]
        ),
        SAVED_SPECS: await pipeline.ingest(store.collections[SAVED_SPECS], spec_docs),
    }


async def run(seed_dir: Path) -> None:
    """Load every seed in `seed_dir` into the DB and the vector store, printing stats."""
    seeds = read_seeds(seed_dir, load_index(seed_dir))
    operations = vampi_operations()
    records = [seed_records(seed, operations) for seed in seeds]
    async with SessionMaker() as session:
        await save_seeds(session, records)
        await session.commit()
    specs = sum(record.saved_spec is not None for record in records)
    print(f"reports: {len(records)} seed rows, saved_specs: {specs} rows")
    engine = create_async_engine(settings.sqlalchemy_url)
    try:
        store = build_store(engine, rag_collections())
        await store.initialize()
        for name, stats in (await index_seeds(store, records)).items():
            print(
                f"{name}: added {stats['added']}, updated {stats['updated']}, "
                f"unchanged {stats['unchanged']}, deleted {stats['deleted']}"
            )
    finally:
        await engine.dispose()


def main() -> None:
    try:
        asyncio.run(run(Path(settings.KNOWLEDGE_DIR) / "seed"))
    except SeedError as error:
        raise SystemExit(f"Seed load failed, nothing was written:\n{error}") from error


if __name__ == "__main__":
    main()
