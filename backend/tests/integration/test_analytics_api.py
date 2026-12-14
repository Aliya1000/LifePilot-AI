"""API integration tests for read-only Productivity Intelligence endpoints."""

from collections.abc import Generator
from datetime import datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.sql.elements import BinaryExpression

from app.core.database import get_db
from app.main import app
from app.models.enums import (
    BlockStatus,
    BlockType,
    ProposalActionType,
    ProposalStatus,
    ProposalType,
    TaskLogAction,
    TaskPriority,
    TaskStatus,
)
from app.models.schedule_block import ScheduleBlock
from app.models.schedule_proposal import ScheduleProposal
from app.models.schedule_proposal_item import ScheduleProposalItem
from app.models.task import Task
from app.models.task_log import TaskLog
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


class _AnalyticsStore:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.preferences: dict[UUID, UserPreference] = {}
        self.tasks: dict[UUID, Task] = {}
        self.blocks: dict[UUID, ScheduleBlock] = {}
        self.logs: dict[UUID, TaskLog] = {}
        self.proposals: dict[UUID, ScheduleProposal] = {}
        self.forbid_writes: bool = False


class _AnalyticsSession:
    """Non-SQLite in-memory session asserting analytics routes never write to DB."""

    def __init__(self, store: _AnalyticsStore) -> None:
        self._store = store
        self._pending_add: list[object] = []

    def add(self, obj: object) -> None:
        if self._store.forbid_writes:
            raise AssertionError("Analytics endpoint attempted to call db.add()!")
        self._pending_add.append(obj)

    def delete(self, obj: object) -> None:
        if self._store.forbid_writes:
            raise AssertionError("Analytics endpoint attempted to call db.delete()!")

    def flush(self) -> None:
        if self._store.forbid_writes:
            raise AssertionError("Analytics endpoint attempted to call db.flush()!")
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
                obj.updated_at = obj.updated_at or now
                self._store.tasks[obj.id] = obj
            elif isinstance(obj, ScheduleBlock):
                obj.id = obj.id or uuid4()
                obj.created_at = obj.created_at or now
                obj.updated_at = obj.updated_at or now
                self._store.blocks[obj.id] = obj
            elif isinstance(obj, TaskLog):
                obj.id = obj.id or uuid4()
                obj.created_at = obj.created_at or now
                self._store.logs[obj.id] = obj
            elif isinstance(obj, ScheduleProposal):
                obj.id = obj.id or uuid4()
                obj.created_at = obj.created_at or now
                self._store.proposals[obj.id] = obj
        self._pending_add.clear()

    def commit(self) -> None:
        if self._store.forbid_writes:
            raise AssertionError("Analytics endpoint attempted to call db.commit()!")
        self.flush()

    def refresh(self, obj: object) -> None:
        return None

    def rollback(self) -> None:
        self._pending_add.clear()

    def close(self) -> None:
        return None

    def execute(self, stmt: Any) -> _InMemoryResult:
        entity = stmt.column_descriptions[0].get("entity")
        filters: dict[str, Any] = {}
        for criterion in getattr(stmt, "_where_criteria", ()):
            if isinstance(criterion, BinaryExpression) and hasattr(criterion.left, "key"):
                filters[criterion.left.key] = getattr(criterion.right, "value", None)

        if entity is User:
            rows = list(self._store.users.values())
            if "id" in filters:
                rows = [u for u in rows if u.id == filters["id"]]
            if "email" in filters:
                rows = [u for u in rows if u.email == filters["email"]]
            return _InMemoryResult(rows)

        if entity is UserPreference:
            rows = list(self._store.preferences.values())
            if "user_id" in filters:
                rows = [p for p in rows if p.user_id == filters["user_id"]]
            return _InMemoryResult(rows)

        if entity is Task:
            rows = list(self._store.tasks.values())
            if "user_id" in filters:
                rows = [t for t in rows if t.user_id == filters["user_id"]]
            return _InMemoryResult(rows)

        if entity is ScheduleBlock:
            rows = list(self._store.blocks.values())
            if "user_id" in filters:
                rows = [b for b in rows if b.user_id == filters["user_id"]]
            return _InMemoryResult(rows)

        if entity is TaskLog:
            rows = list(self._store.logs.values())
            if "user_id" in filters:
                rows = [l for l in rows if l.user_id == filters["user_id"]]
            return _InMemoryResult(rows)

        if entity is ScheduleProposal:
            rows = list(self._store.proposals.values())
            if "user_id" in filters:
                rows = [p for p in rows if p.user_id == filters["user_id"]]
            return _InMemoryResult(rows)

        return _InMemoryResult([])


@pytest.fixture()
def analytics_env() -> Generator[tuple[TestClient, _AnalyticsStore], None, None]:
    store = _AnalyticsStore()

    def override_get_db() -> Generator[_AnalyticsSession, None, None]:
        db = _AnalyticsSession(store)
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, store
    app.dependency_overrides.clear()


def _register_and_login(
    client: TestClient, email: str, tz: str = "UTC"
) -> tuple[UUID, dict[str, str]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": email.split("@")[0],
            "email": email,
            "password": "StrongPassword123!",
            "timezone": tz,
        },
    )
    assert reg.status_code == 201
    data = reg.json()
    user_id = UUID(data["user"]["id"])
    return user_id, {"Authorization": f"Bearer {data['access_token']}"}


def test_analytics_endpoints_require_authentication(
    analytics_env: tuple[TestClient, _AnalyticsStore],
) -> None:
    client, _ = analytics_env
    assert client.get("/api/v1/analytics/productivity").status_code == 401
    assert client.get("/api/v1/analytics/overview").status_code == 401


def test_analytics_enforces_user_isolation_and_zero_db_writes(
    analytics_env: tuple[TestClient, _AnalyticsStore],
) -> None:
    client, store = analytics_env
    user_a_id, headers_a = _register_and_login(client, "usera@example.com", "UTC")
    user_b_id, _ = _register_and_login(client, "userb@example.com", "UTC")

    now = datetime.now(timezone.utc)
    task_a1_id = uuid4()
    task_a2_id = uuid4()
    task_b_id = uuid4()

    store.tasks[task_a1_id] = Task(
        id=task_a1_id,
        user_id=user_a_id,
        title="User A Completed Task",
        priority=TaskPriority.HIGH,
        status=TaskStatus.COMPLETED,
        estimated_duration_minutes=60,
        remaining_duration_minutes=0,
        splittable=True,
        created_at=now - timedelta(hours=4),
        updated_at=now - timedelta(hours=1),
    )
    store.tasks[task_a2_id] = Task(
        id=task_a2_id,
        user_id=user_a_id,
        title="User A Overdue Task",
        priority=TaskPriority.CRITICAL,
        status=TaskStatus.DELAYED,
        estimated_duration_minutes=45,
        remaining_duration_minutes=45,
        splittable=False,
        deadline=now - timedelta(hours=1),
        created_at=now - timedelta(hours=3),
        updated_at=now - timedelta(minutes=30),
    )
    # Other user's records should never leak into User A's analytics
    store.tasks[task_b_id] = Task(
        id=task_b_id,
        user_id=user_b_id,
        title="Secret User B Task",
        priority=TaskPriority.LOW,
        status=TaskStatus.COMPLETED,
        estimated_duration_minutes=120,
        remaining_duration_minutes=0,
        splittable=True,
        created_at=now - timedelta(hours=4),
        updated_at=now - timedelta(hours=1),
    )

    store.blocks[uuid4()] = ScheduleBlock(
        id=uuid4(),
        user_id=user_a_id,
        task_id=task_a1_id,
        title="User A Completed Task",
        start_time=now - timedelta(hours=3),
        end_time=now - timedelta(hours=2),
        block_type=BlockType.TASK,
        status=BlockStatus.COMPLETED,
        is_locked=False,
        created_at=now - timedelta(hours=4),
        updated_at=now - timedelta(hours=2),
    )
    store.logs[uuid4()] = TaskLog(
        id=uuid4(),
        user_id=user_a_id,
        task_id=task_a1_id,
        action_type=TaskLogAction.COMPLETED,
        logged_minutes=50,
        details="Finished ahead of estimate",
        created_at=now - timedelta(hours=1),
    )
    store.logs[uuid4()] = TaskLog(
        id=uuid4(),
        user_id=user_a_id,
        task_id=task_a2_id,
        action_type=TaskLogAction.DELAYED,
        logged_minutes=15,
        details="Scope grew",
        created_at=now - timedelta(minutes=30),
    )
    prop_id = uuid4()
    store.proposals[prop_id] = ScheduleProposal(
        id=prop_id,
        user_id=user_a_id,
        title="Delay Recovery",
        proposal_type=ProposalType.RECOVERY,
        status=ProposalStatus.APPROVED,
        created_at=now - timedelta(minutes=25),
        decision_at=now - timedelta(minutes=20),
        items=[
            ScheduleProposalItem(
                id=uuid4(),
                proposal_id=prop_id,
                task_id=task_a2_id,
                action_type=ProposalActionType.MOVE,
                title="User A Overdue Task",
            )
        ],
    )

    # Enable strict write barrier
    store.forbid_writes = True

    prod_resp = client.get("/api/v1/analytics/productivity", headers=headers_a)
    assert prod_resp.status_code == 200
    data = prod_resp.json()

    assert data["eligible_tasks_count"] == 2
    assert data["completed_tasks_count"] == 1
    assert data["task_completion_rate"]["available"] is True
    assert data["task_completion_rate"]["value"] == 50.0
    assert data["focus_summary"]["completed_focus_minutes"] == 60
    assert data["planned_vs_actual"]["status"] == "AVAILABLE"
    assert data["planned_vs_actual"]["actual_logged_minutes"] == 50
    assert data["planned_vs_actual"]["variance_minutes"] == -10
    assert data["overdue_tasks_count"] == 1
    assert len(data["frequently_postponed_tasks"]) == 1
    assert data["frequently_postponed_tasks"][0]["title"] == "User A Overdue Task"
    assert all(
        "Secret User B Task" not in t["title"]
        for t in data["delayed_and_overdue_tasks"]
    )

    overview_resp = client.get("/api/v1/analytics/overview", headers=headers_a)
    assert overview_resp.status_code == 200
    overview = overview_resp.json()
    assert overview["completed_tasks_count"] == 1
    assert overview["frequently_postponed_count"] == 1
    assert overview["completed_focus_minutes"] == 60


def test_analytics_date_filtering_timezone_override_and_validation(
    analytics_env: tuple[TestClient, _AnalyticsStore],
) -> None:
    client, store = analytics_env
    user_id, headers = _register_and_login(client, "tzuser@example.com", "UTC")

    # Task from 2 months ago should not appear in last week's closed window
    old_ts = datetime.now(timezone.utc) - timedelta(days=60)
    old_id = uuid4()
    store.tasks[old_id] = Task(
        id=old_id,
        user_id=user_id,
        title="Old Archived Work",
        priority=TaskPriority.MEDIUM,
        status=TaskStatus.COMPLETED,
        estimated_duration_minutes=40,
        remaining_duration_minutes=0,
        splittable=True,
        created_at=old_ts,
        updated_at=old_ts,
    )

    store.forbid_writes = True

    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=6)).isoformat()
    end = today.isoformat()

    resp = client.get(
        f"/api/v1/analytics/productivity?start_date={start}&end_date={end}&timezone=Asia/Kolkata",
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["timezone"] == "Asia/Kolkata"
    assert body["eligible_tasks_count"] == 0
    assert body["task_completion_rate"]["available"] is False
    assert body["task_completion_rate"]["value"] is None
    assert body["planned_vs_actual"]["status"] == "UNAVAILABLE"

    bad_tz = client.get(
        "/api/v1/analytics/overview?timezone=Mars/Olympus",
        headers=headers,
    )
    assert bad_tz.status_code == 422

    bad_dates = client.get(
        f"/api/v1/analytics/productivity?start_date={end}&end_date={start}",
        headers=headers,
    )
    assert bad_dates.status_code == 422
