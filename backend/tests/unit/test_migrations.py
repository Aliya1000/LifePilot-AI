"""Tests verifying Alembic configuration and initial migration SQL output."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from pytest import CaptureFixture


def _make_alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    return cfg


def test_alembic_has_single_head_revision() -> None:
    """Migration tree should have a single linear head revision."""
    cfg = _make_alembic_config()
    script = ScriptDirectory.from_config(cfg)
    assert script.get_heads() == ["20261214_0001"]


def test_alembic_offline_upgrade_creates_all_seven_tables(
    capsys: CaptureFixture[str],
) -> None:
    """Offline PostgreSQL SQL generation must create all 7 tables and constraints."""
    cfg = _make_alembic_config()
    command.upgrade(cfg, "head", sql=True)
    sql_output = capsys.readouterr().out

    for table_name in (
        "users",
        "user_preferences",
        "tasks",
        "schedule_blocks",
        "schedule_proposals",
        "schedule_proposal_items",
        "task_logs",
    ):
        assert f"CREATE TABLE {table_name}" in sql_output

    assert "CREATE UNIQUE INDEX ix_users_email" in sql_output
    assert "CREATE UNIQUE INDEX ix_user_preferences_user_id" in sql_output
    assert "ck_schedule_blocks_time_order" in sql_output


def test_alembic_offline_downgrade_drops_all_seven_tables(
    capsys: CaptureFixture[str],
) -> None:
    """Offline downgrade from head to base must cleanly drop all 7 tables."""
    cfg = _make_alembic_config()
    command.downgrade(cfg, "20261214_0001:base", sql=True)
    sql_output = capsys.readouterr().out

    for table_name in (
        "task_logs",
        "schedule_proposal_items",
        "schedule_blocks",
        "schedule_proposals",
        "tasks",
        "user_preferences",
        "users",
    ):
        assert f"DROP TABLE {table_name}" in sql_output
