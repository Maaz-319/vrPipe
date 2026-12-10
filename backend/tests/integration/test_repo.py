from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import repo
from app.db.models import AuditEvent, Report, SavedSpec, SpecAttemptRow

pytestmark = pytest.mark.integration


def _report(report_id: str, **values: object) -> Report:
    base: dict[str, object] = {
        "id": report_id,
        "original_md": "# Example report",
        "source": "app",
        "status": "uploaded",
    }
    return Report.model_validate(base | values)


def _attempt(report_id: str, attempt_no: int) -> SpecAttemptRow:
    return SpecAttemptRow(
        report_id=report_id,
        attempt_no=attempt_no,
        yaml="id: x",
        outcome="not_vulnerable",
        prechecks={"passed": True},
    )


async def test_report_round_trip_keeps_jsonb(session: AsyncSession) -> None:
    facts = {"vuln_class": "bola", "methods": ["GET"]}
    await repo.create_report(session, _report("VR-9001", title="BOLA", facts=facts))
    session.expire_all()
    stored = await repo.get_report(session, "VR-9001")
    assert stored is not None
    assert stored.facts == facts
    assert stored.created_at is not None

    updated = await repo.update_report(
        session, "VR-9001", {"status": "processing", "stage": "intake"}
    )
    assert updated is not None
    assert updated.status == "processing"
    assert updated.updated_at is not None
    assert updated.updated_at >= stored.created_at


async def test_update_report_rejects_unknown_columns(session: AsyncSession) -> None:
    await repo.create_report(session, _report("VR-9002"))
    with pytest.raises(ValueError, match="unknown report columns"):
        await repo.update_report(session, "VR-9002", {"nope": 1})
    assert await repo.update_report(session, "VR-0000", {"status": "failed"}) is None


async def test_list_reports_filters_sort_and_total(session: AsyncSession) -> None:
    await repo.create_report(
        session,
        _report("VR-9101", title="Book read by another user", verdict="not_reproduced"),
    )
    await repo.create_report(
        session, _report("VR-9102", title="Debug endpoint leak", status="failed")
    )
    await repo.create_report(
        session, _report("VR-9103", title="Another BOOK issue", severity="high")
    )

    items, total = await repo.list_reports(session, q="book", sort="created_at")
    assert total == 2
    assert [r.id for r in items] == ["VR-9101", "VR-9103"]

    items, total = await repo.list_reports(session, status="failed")
    assert (total, [r.id for r in items]) == (1, ["VR-9102"])
    items, total = await repo.list_reports(session, verdict="not_reproduced")
    assert [r.id for r in items] == ["VR-9101"]
    items, total = await repo.list_reports(session, severity="high")
    assert [r.id for r in items] == ["VR-9103"]

    items, total = await repo.list_reports(
        session, limit=1, offset=1, sort="created_at"
    )
    assert total == 3
    assert [r.id for r in items] == ["VR-9102"]


async def test_spec_attempts_ordered_and_unique(session: AsyncSession) -> None:
    await repo.create_report(session, _report("VR-9201"))
    await repo.add_spec_attempt(session, _attempt("VR-9201", 2))
    await repo.add_spec_attempt(session, _attempt("VR-9201", 1))

    attempts = await repo.list_spec_attempts(session, "VR-9201")
    assert [a.attempt_no for a in attempts] == [1, 2]
    one = await repo.get_spec_attempt(session, "VR-9201", 1)
    assert one is not None
    assert one.prechecks == {"passed": True}
    assert await repo.get_spec_attempt(session, "VR-9201", 3) is None

    with pytest.raises(IntegrityError):
        await repo.add_spec_attempt(session, _attempt("VR-9201", 1))


async def test_audit_events_replay_after_id(session: AsyncSession) -> None:
    await repo.create_report(session, _report("VR-9301"))
    events = [
        await repo.add_audit_event(
            session, AuditEvent(report_id="VR-9301", kind=kind, payload={"n": n})
        )
        for n, kind in enumerate(["stage_started", "tool_call", "status_changed"])
    ]
    ids = [e.id for e in events]
    assert all(i is not None for i in ids)

    replay = await repo.list_audit_events(session, "VR-9301", after_id=ids[0] or 0)
    assert [e.kind for e in replay] == ["tool_call", "status_changed"]
    assert len(await repo.list_audit_events(session, "VR-9301")) == 3


async def test_saved_spec_round_trip(session: AsyncSession) -> None:
    await repo.create_report(session, _report("SEED-901", source="seed"))
    await repo.create_saved_spec(
        session,
        SavedSpec(
            id="SEED-901",
            report_id="SEED-901",
            vuln_class="excessive_data_exposure",
            operation_ids=["api_views.users.debug"],
            methods=["GET"],
            yaml="id: SEED-901",
            approved_at=datetime(2026, 10, 14, tzinfo=UTC),
        ),
    )
    session.expire_all()
    spec = await repo.get_saved_spec(session, "SEED-901")
    assert spec is not None
    assert spec.operation_ids == ["api_views.users.debug"]
    assert spec.methods == ["GET"]
    assert [s.id for s in await repo.list_saved_specs(session)] == ["SEED-901"]


async def test_settings_default_and_upsert(session: AsyncSession) -> None:
    assert await repo.get_setting(session, "review_all") is False
    await repo.set_setting(session, "review_all", True)
    session.expire_all()
    assert await repo.get_setting(session, "review_all") is True
    assert await repo.get_setting(session, "missing") is None


async def test_deleting_report_cascades(session: AsyncSession) -> None:
    report = await repo.create_report(session, _report("VR-9401"))
    await repo.add_spec_attempt(session, _attempt("VR-9401", 1))
    await repo.add_audit_event(session, AuditEvent(report_id="VR-9401", kind="x"))
    await session.delete(report)
    await session.flush()
    session.expunge_all()
    assert await repo.list_spec_attempts(session, "VR-9401") == []
    assert await repo.list_audit_events(session, "VR-9401") == []


async def test_upsert_saved_spec_overwrites_existing_row(session: AsyncSession) -> None:
    await repo.create_report(session, _report("SEED-902", source="seed"))
    spec = SavedSpec(
        id="SEED-902",
        report_id="SEED-902",
        vuln_class="sqli",
        operation_ids=["api_views.users.get_by_username"],
        methods=["GET"],
        yaml="id: SEED-902",
    )
    await repo.upsert_saved_spec(session, spec)
    await repo.upsert_saved_spec(
        session, spec.model_copy(update={"yaml": "id: SEED-902\nname: changed"})
    )
    session.expire_all()
    stored = await repo.get_saved_spec(session, "SEED-902")
    assert stored is not None
    assert stored.yaml == "id: SEED-902\nname: changed"
    assert [s.id for s in await repo.list_saved_specs(session)] == ["SEED-902"]
