"""API integration tests for read-only What-If Schedule Simulation."""

from collections.abc import Generator
from datetime import datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.sql.elements import BinaryExpression

from app.core.database import get_db
from app.main import app
from app.models.enums import BlockStatus, BlockType, TaskStatus
from app.models.schedule_block import ScheduleBlock
from app.models.schedule_proposal import ScheduleProposal
from app.models.task import Task
from app.models.user import User
from app.models.user_preference import UserPreference


class _InMemoryResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def unique(self) -> "_InMemoryResult":
        return self

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalars(self) -> "_InMemoryResult":
        return self

    def all(self) -> list[Any]:
        return list(self._rows)


class _WhatIfStore:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.preferences: dict[UUID, UserPreference] = {}
        self.tasks: dict[UUID, Task] = {}
        self.blocks: dict[UUID, ScheduleBlock] = {}
        self.proposals: dict[UUID, ScheduleProposal] = {}
        self.forbid_writes: bool = False


class _WhatIfSession:
    """Non-SQLite in-memory session that raises immediately if a simulation attempts writes."""

    def __init__(self, store: _WhatIfStore) -> None:
        self._store = store
        self._pending_add: list[object] = []

    def add(self, obj: object) -> None:
        if self._store.forbid_writes:
            raise AssertionError("Simulation attempted to call db.add()!")
        self._pending_add.append(obj)

    def delete(self, obj: object) -> None:
        if self._store.forbid_writes:
            raise AssertionError("Simulation attempted to call db.delete()!")

    def flush(self) -> None:
        if self._store.forbid_writes:
            raise AssertionError("Simulation attempted to call db.flush()!")
        now = datetime.now(timezone.utc)
        for obj in list(self._pending_add):
            if isinstance(obj, User):
                obj.id = obj.id or uuid4()
                obj.created_at = obj.created_at or now
                obj.updated_at = obj.updated_at or now
                if obj.preference is not None:
                    obj.preference.id = obj.preference.id or uuid4()
                    obj.preference.user_id = obj.id
                    obj.preference.work_start_time = obj.preference.work_start_time or time(9, 0)
                    obj.preference.work_end_time = obj.preference.work_end_time or time(21, 0)
                    if obj.preference.default_buffer_minutes is None:
                        obj.preference.default_buffer_minutes = 10
                    if obj.preference.max_focus_block_minutes is None:
                        obj.preference.max_focus_block_minutes = 90
                    if obj.preference.min_split_minutes is None:
                        obj.preference.min_split_minutes = 30
                    self._store.preferences[obj.id] = obj.preference
                self._store.users[obj.id] = obj
            elif isinstance(obj, Task):
                obj.id = obj.id or uuid4()
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self._store.tasks[obj.id] = obj
            elif isinstance(obj, ScheduleBlock):
                obj.id = obj.id or uuid4()
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self._store.blocks[obj.id] = obj
            elif isinstance(obj, ScheduleProposal):
                obj.id = obj.id or uuid4()
                obj.created_at = obj.created_at or now
                for item in obj.items:
                    item.id = item.id or uuid4()
                    item.proposal_id = obj.id
                    item.created_at = item.created_at or now
                self._store.proposals[obj.id] = obj
        self._pending_add.clear()

    def commit(self) -> None:
        if self._store.forbid_writes:
            raise AssertionError("Simulation attempted to call db.commit()!")
        self.flush()

    def rollback(self) -> None:
        self._pending_add.clear()

    def refresh(self, obj: object) -> None:
        return None

    @staticmethod
    def _matches(obj: Any, criterion: Any) -> bool:
        if not isinstance(criterion, BinaryExpression):
            return True
        col_name = getattr(criterion.left, "key", None)
        op_name = getattr(criterion.operator, "__name__", "")
        right_val = getattr(criterion.right, "value", None)
        attr_val = getattr(obj, col_name, None)

        if op_name == "eq":
            return attr_val == right_val
        if op_name == "ge":
            return attr_val is not None and attr_val >= right_val
        if op_name == "le":
            return attr_val is not None and attr_val <= right_val
        if op_name == "in_op":
            return attr_val in (right_val or ())
        return True

    def execute(self, statement: Any) -> _InMemoryResult:
        columns = list(getattr(statement, "selected_columns", ()))
        criteria = list(getattr(statement, "_where_criteria", ()))
        table_hint = str(columns[0]) if columns else ""

        if "user_preferences" in table_hint:
            return _InMemoryResult(
                [p for p in self._store.preferences.values() if all(self._matches(p, c) for c in criteria)]
            )
        if "schedule_blocks" in table_hint:
            rows = [b for b in self._store.blocks.values() if all(self._matches(b, c) for c in criteria)]
            rows.sort(key=lambda b: b.start_time)
            return _InMemoryResult(rows)
        if "schedule_proposals" in table_hint:
            rows = [p for p in self._store.proposals.values() if all(self._matches(p, c) for c in criteria)]
            return _InMemoryResult(rows)
        if "tasks" in table_hint:
            return _InMemoryResult(
                [t for t in self._store.tasks.values() if all(self._matches(t, c) for c in criteria)]
            )
        if "users" in table_hint:
            return _InMemoryResult(
                [u for u in self._store.users.values() if all(self._matches(u, c) for c in criteria)]
            )
        return _InMemoryResult([])


@pytest.fixture()
def what_if_ctx() -> Generator[tuple[TestClient, _WhatIfStore], None, None]:
    store = _WhatIfStore()

    def override_get_db() -> Generator[_WhatIfSession, None, None]:
        yield _WhatIfSession(store)

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, store
    finally:
        app.dependency_overrides.clear()


def _register(client: TestClient, email: str, tz: str = "UTC") -> tuple[dict[str, str], UUID]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "name": email.split("@")[0].title(),
            "email": email,
            "password": "StrongPassword!123",
            "timezone": tz,
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, UUID(data["user"]["id"])


def test_what_if_requires_authentication(
    what_if_ctx: tuple[TestClient, _WhatIfStore],
) -> None:
    """POST /api/v1/what-if/simulate must reject unauthenticated callers with 401."""
    client, _ = what_if_ctx
    assert client.post("/api/v1/what-if/simulate", json={}).status_code == 401


def test_what_if_simulation_never_writes_to_database_or_creates_proposals(
    what_if_ctx: tuple[TestClient, _WhatIfStore],
) -> None:
    """Running a simulation must perform zero DB writes and create zero blocks or proposals."""
    client, store = what_if_ctx
    headers, user_id = _register(client, "sim@example.com", tz="America/New_York")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    task_resp = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "ML Project", "estimated_duration_minutes": 60, "priority": "HIGH"},
    ).json()
    task_id = UUID(task_resp["id"])

    gen = client.post("/api/v1/schedule/generate", headers=headers, json={"horizon_days": 2}).json()
    prop_id = gen["proposal"]["id"]
    client.post(f"/api/v1/proposals/{prop_id}/approve", headers=headers)

    blocks_before = len(store.blocks)
    proposals_before = len(store.proposals)
    tasks_before = len(store.tasks)
    orig_block = next(iter(store.blocks.values()))
    orig_start = orig_block.start_time

    # Strictly forbid any DB write operation during simulation
    store.forbid_writes = True
    sim_resp = client.post(
        "/api/v1/what-if/simulate",
        headers=headers,
        json={
            "horizon_days": 2,
            "task_overrides": [
                {
                    "task_id": str(task_id),
                    "remaining_duration_minutes": 120,
                    "priority": "CRITICAL",
                }
            ],
            "hypothetical_tasks": [
                {
                    "title": "Extra Mock Interview",
                    "duration_minutes": 45,
                    "priority": "MEDIUM",
                }
            ],
            "interruptions": [
                {
                    "start_time": orig_start.isoformat(),
                    "duration_minutes": 60,
                    "title": "Hypothetical Errand",
                }
            ],
        },
    )
    store.forbid_writes = False

    assert sim_resp.status_code == 200
    sim_data = sim_resp.json()

    assert sim_data["metrics"]["original_scheduled_minutes"] == 60
    assert sim_data["metrics"]["simulated_scheduled_minutes"] == 165
    assert sim_data["metrics"]["scheduled_minutes_delta"] == 105
    assert sim_data["metrics"]["moved_blocks_count"] >= 1
    assert sim_data["metrics"]["added_blocks_count"] >= 1

    # Verify DB state is 100% untouched
    assert len(store.blocks) == blocks_before
    assert len(store.proposals) == proposals_before
    assert len(store.tasks) == tasks_before
    assert store.tasks[task_id].remaining_duration_minutes == 60
    assert store.tasks[task_id].status == TaskStatus.SCHEDULED
    assert store.blocks[orig_block.id].start_time == orig_start


def test_what_if_cross_user_isolation_validation_and_protected_blocks(
    what_if_ctx: tuple[TestClient, _WhatIfStore],
) -> None:
    """Cross-user task overrides return 404, naive datetimes 422, and locked blocks stay protected."""
    client, store = what_if_ctx
    headers_a, user_a = _register(client, "alice_sim@example.com", tz="UTC")
    headers_b, _ = _register(client, "bob_sim@example.com", tz="UTC")
    store.preferences[user_a].work_start_time = time(0, 0)
    store.preferences[user_a].work_end_time = time(23, 59)

    task_a_id = client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={"title": "Alice Task", "estimated_duration_minutes": 45},
    ).json()["id"]

    now = datetime.now(timezone.utc)
    locked_id = uuid4()
    store.blocks[locked_id] = ScheduleBlock(
        id=locked_id,
        user_id=user_a,
        title="Locked Lecture",
        start_time=now + timedelta(minutes=20),
        end_time=now + timedelta(minutes=80),
        block_type=BlockType.FIXED_EVENT,
        status=BlockStatus.PLANNED,
        is_locked=True,
        created_at=now,
        updated_at=now,
    )

    # Bob cannot override Alice's task_id
    assert (
        client.post(
            "/api/v1/what-if/simulate",
            headers=headers_b,
            json={"task_overrides": [{"task_id": task_a_id, "remaining_duration_minutes": 30}]},
        ).status_code
        == 404
    )

    # Naive datetime rejected with 422
    assert (
        client.post(
            "/api/v1/what-if/simulate",
            headers=headers_a,
            json={
                "interruptions": [
                    {"start_time": "2026-12-20T10:00:00", "duration_minutes": 30}
                ]
            },
        ).status_code
        == 422
    )

    # Interruption colliding with Alice's locked lecture reports conflict & preserves locked block
    sim_resp = client.post(
        "/api/v1/what-if/simulate",
        headers=headers_a,
        json={
            "horizon_days": 1,
            "interruptions": [
                {
                    "start_time": (now + timedelta(minutes=30)).isoformat(),
                    "duration_minutes": 60,
                    "title": "Overlapping Call",
                }
            ],
        },
    )
    assert sim_resp.status_code == 200
    data = sim_resp.json()
    assert len(data["conflicts"]) == 1
    assert any(
        b["block_id"] == str(locked_id) and b["is_immovable"] is True
        for b in data["simulated_blocks"]
    )
