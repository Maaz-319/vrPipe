import pytest
from alembic import command

from tests.integration.conftest import alembic_config, run_sql

pytestmark = pytest.mark.integration

APP_TABLES = {"reports", "spec_attempts", "audit_events", "saved_specs", "app_settings"}


def _tables() -> set[str]:
    rows = run_sql("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    return {row[0] for row in rows}


def test_upgrade_creates_tables_and_review_all_row() -> None:
    assert APP_TABLES <= _tables()
    assert run_sql("SELECT value FROM app_settings WHERE key = 'review_all'") == [
        (False,)
    ]


def test_downgrade_and_check_leave_library_tables_alone() -> None:
    run_sql("CREATE TABLE checkpoints (id int PRIMARY KEY)")
    try:
        command.check(alembic_config())
        command.downgrade(alembic_config(), "base")
        tables = _tables()
        assert not APP_TABLES & tables
        assert "checkpoints" in tables
    finally:
        command.upgrade(alembic_config(), "head")
        run_sql("DROP TABLE checkpoints")
    assert APP_TABLES <= _tables()
