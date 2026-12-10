from pathlib import Path

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import repo
from app.rag.stores import PostgresVectorStore
from app.rag.types import HISTORY, SAVED_SPECS
from app.seed import index_seeds, load_index, read_seeds, save_seeds, seed_records
from tests.unit.test_seed import OPERATION, make_seed_dir

pytestmark = pytest.mark.integration


async def test_loading_seeds_twice_keeps_the_same_rows(
    tmp_path: Path, session: AsyncSession, rag_store: PostgresVectorStore
) -> None:
    seed_dir = make_seed_dir(tmp_path, ["SEED-001", "SEED-002"])
    seeds = read_seeds(seed_dir, load_index(seed_dir))

    runs = []
    for _ in range(2):
        records = [seed_records(seed, [OPERATION]) for seed in seeds]
        await save_seeds(session, records)
        runs.append(await index_seeds(rag_store, records))
    session.expire_all()

    assert runs[0][HISTORY]["added"] == 2
    assert runs[0][SAVED_SPECS]["added"] == 1
    for stats in runs[1].values():
        assert stats["added"] == stats["updated"] == stats["deleted"] == 0
    by_status, _ = await repo.count_reports(session, "seed")
    assert by_status == {"approved_pr_opened": 1, "auto_closed": 1}
    assert [s.id for s in await repo.list_saved_specs(session)] == ["SEED-001"]
    report = await repo.get_report(session, "SEED-002")
    assert report is not None
    assert report.verdict == "not_reproduced"
    assert report.status == "auto_closed"
    for report_id in ("SEED-001", "SEED-002"):
        hits = await rag_store.get_by_filter(HISTORY, {"report_id": report_id})
        assert len(hits) == 1
    [spec] = await rag_store.get_by_filter(SAVED_SPECS, {"spec_id": "SEED-001"})
    assert spec.metadata["report_id"] == "SEED-001"
