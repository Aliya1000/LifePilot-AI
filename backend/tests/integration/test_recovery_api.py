"""API integration tests for Dynamic Schedule Recovery endpoints and atomic approval."""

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
    TaskLogAction,
    TaskStatus,
)
from app.models.schedule_block import ScheduleBlock
from app.models.schedule_proposal import ScheduleProposal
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


class _RecoveryStore:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.preferences: dict[UUID, UserPreference] = {}
        self.tasks: dict[UUID, Task] = {}
        self.task_logs: dict[UUID, TaskLog] = {}
        self.blocks: dict[UUID, ScheduleBlock] = {}
        self.proposals: dict[UUID, ScheduleProposal] = {}
        self.fail_next_commit: bool = False
        self.rollback_count: int = 0


class _RecoverySession:
    """Non-SQLite in-memory session supporting recovery, logs, blocks, and proposals."""

    def __init__(self, store: _RecoveryStore) -> None:
        self._store = store
        self._pending_add: list[object] = []
        self._uncommitted_block_ids: list[UUID] = []

    def add(self, obj: object) -> None:
        self._pending_add.append(obj)

    def flush(self) -> None:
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
            elif isinstance(obj, TaskLog):
                obj.id = obj.id or uuid4()
                obj.created_at = obj.created_at or now
                self._store.task_logs[obj.id] = obj
            elif isinstance(obj, ScheduleBlock):
                obj.id = obj.id or uuid4()
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self._store.blocks[obj.id] = obj
                self._uncommitted_block_ids.append(obj.id)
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
        self.flush()
        if self._store.fail_next_commit:
            self._store.fail_next_commit = False
            raise RuntimeError("Simulated database failure during commit")
        self._uncommitted_block_ids.clear()

    def rollback(self) -> None:
        self._pending_add.clear()
        for bid in self._uncommitted_block_ids:
            self._store.blocks.pop(bid, None)
        self._uncommitted_block_ids.clear()
        self._store.rollback_count += 1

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
            rows.sort(key=lambda p: p.created_at, reverse=True)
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
def recovery_ctx() -> Generator[tuple[TestClient, _RecoveryStore], None, None]:
    store = _RecoveryStore()

    def override_get_db() -> Generator[_RecoverySession, None, None]:
        yield _RecoverySession(store)

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, store
    finally:
        app.dependency_overrides.clear()


def _register(client: TestClient, email: str) -> tuple[dict[str, str], UUID]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "name": email.split("@")[0].title(),
            "email": email,
            "password": "StrongPassword!123",
            "timezone": "UTC",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, UUID(data["user"]["id"])


def test_task_delay_recovery_and_approval_flow(
    recovery_ctx: tuple[TestClient, _RecoveryStore],
) -> None:
    """Delay logs TaskLog, updates remaining minutes, creates PENDING proposal, and approves atomically."""
    client, store = recovery_ctx
    headers, user_id = _register(client, "delay@example.com")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    task_data = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "OS Lab", "estimated_duration_minutes": 40, "priority": "HIGH"},
    ).json()
    task_id = UUID(task_data["id"])

    # Generate and approve initial 40m schedule
    gen = client.post("/api/v1/schedule/generate", headers=headers, json={"horizon_days": 2}).json()
    client.post(f"/api/v1/proposals/{gen['proposal']['id']}/approve", headers=headers)
    assert len(store.blocks) == 1
    initial_block = next(iter(store.blocks.values()))
    old_end = initial_block.end_time

    # Report 50 extra minutes needed -> total remaining = 90m
    delay_resp = client.post(
        "/api/v1/recovery/delay",
        headers=headers,
        json={
            "task_id": str(task_id),
            "extra_minutes": 50,
            "reason": "Kernel debugging took longer",
            "horizon_days": 2,
        },
    )
    assert delay_resp.status_code == 200
    delay_data = delay_resp.json()
    assert delay_data["proposal"] is not None
    assert delay_data["proposal"]["proposal_type"] == "RECOVERY"
    assert delay_data["proposal"]["status"] == "PENDING"
    assert store.tasks[task_id].remaining_duration_minutes == 90
    assert store.tasks[task_id].status == TaskStatus.DELAYED
    assert any(log.action_type == TaskLogAction.DELAYED for log in store.task_logs.values())

    # Before approval, committed block end_time must NOT have changed
    assert store.blocks[initial_block.id].end_time == old_end

    # Approve recovery proposal
    approve_resp = client.post(
        f"/api/v1/proposals/{delay_data['proposal']['id']}/approve",
        headers=headers,
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "APPROVED"
    assert store.tasks[task_id].status == TaskStatus.SCHEDULED
    assert client.get("/api/v1/schedule/conflicts", headers=headers).json() == []


def test_interruption_recovery_and_rejection_safety(
    recovery_ctx: tuple[TestClient, _RecoveryStore],
) -> None:
    """Interruption proposes moving impacted block; rejecting leaves schedule untouched."""
    client, store = recovery_ctx
    headers, user_id = _register(client, "interrupt@example.com")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    task_data = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Interview Prep", "estimated_duration_minutes": 60},
    ).json()
    task_id = UUID(task_data["id"])

    gen = client.post("/api/v1/schedule/generate", headers=headers, json={"horizon_days": 2}).json()
    client.post(f"/api/v1/proposals/{gen['proposal']['id']}/approve", headers=headers)
    block = next(iter(store.blocks.values()))
    orig_start = block.start_time

    # Report 60-minute interruption overlapping the scheduled block
    int_resp = client.post(
        "/api/v1/recovery/interruption",
        headers=headers,
        json={
            "start_time": orig_start.isoformat(),
            "duration_minutes": 60,
            "title": "Urgent Family Call",
            "affected_task_id": str(task_id),
            "horizon_days": 2,
        },
    )
    assert int_resp.status_code == 200
    prop = int_resp.json()["proposal"]
    assert prop is not None
    assert any(item["action_type"] == "MOVE" for item in prop["items"])
    assert any(log.action_type == TaskLogAction.INTERRUPTED for log in store.task_logs.values())

    # Reject recovery proposal -> committed block stays at orig_start
    rej_resp = client.post(f"/api/v1/proposals/{prop['id']}/reject", headers=headers)
    assert rej_resp.status_code == 200
    assert rej_resp.json()["status"] == "REJECTED"
    assert store.blocks[block.id].start_time == orig_start


def test_missed_task_detection_status_and_completed_locked_protection(
    recovery_ctx: tuple[TestClient, _RecoveryStore],
) -> None:
    """Detects missed past PLANNED blocks, protects COMPLETED/locked blocks, and reschedules cleanly."""
    client, store = recovery_ctx
    headers, user_id = _register(client, "missed@example.com")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    now = datetime.now(timezone.utc)
    t_missed_data = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Missed Essay", "estimated_duration_minutes": 45},
    ).json()
    t_missed_id = UUID(t_missed_data["id"])
    store.tasks[t_missed_id].status = TaskStatus.SCHEDULED

    missed_block_id = uuid4()
    store.blocks[missed_block_id] = ScheduleBlock(
        id=missed_block_id,
        user_id=user_id,
        task_id=t_missed_id,
        title="Missed Essay",
        start_time=now - timedelta(hours=2),
        end_time=now - timedelta(hours=1),
        block_type=BlockType.TASK,
        status=BlockStatus.PLANNED,
        is_locked=False,
        created_at=now,
        updated_at=now,
    )

    completed_block_id = uuid4()
    store.blocks[completed_block_id] = ScheduleBlock(
        id=completed_block_id,
        user_id=user_id,
        title="Completed Morning Session",
        start_time=now - timedelta(hours=4),
        end_time=now - timedelta(hours=3),
        block_type=BlockType.TASK,
        status=BlockStatus.COMPLETED,
        is_locked=False,
        created_at=now,
        updated_at=now,
    )

    locked_block_id = uuid4()
    store.blocks[locked_block_id] = ScheduleBlock(
        id=locked_block_id,
        user_id=user_id,
        title="Locked Exam",
        start_time=now + timedelta(minutes=10),
        end_time=now + timedelta(minutes=70),
        block_type=BlockType.FIXED_EVENT,
        status=BlockStatus.PLANNED,
        is_locked=True,
        created_at=now,
        updated_at=now,
    )

    status_resp = client.get("/api/v1/recovery/status", headers=headers)
    assert status_resp.status_code == 200
    assert [b["id"] for b in status_resp.json()["missed_blocks"]] == [str(missed_block_id)]

    analyze_resp = client.post("/api/v1/recovery/analyze", headers=headers, json={"horizon_days": 2})
    assert analyze_resp.status_code == 200
    analyze_data = analyze_resp.json()
    assert str(missed_block_id) in analyze_data["missed_block_ids"]
    prop = analyze_data["proposal"]
    assert prop is not None
    assert any(
        i["action_type"] == "CANCEL" and i["schedule_block_id"] == str(missed_block_id)
        for i in prop["items"]
    )
    assert any(
        i["action_type"] == "CREATE" and i["task_id"] == str(t_missed_id)
        for i in prop["items"]
    )

    # Approve recovery
    approve_resp = client.post(f"/api/v1/proposals/{prop['id']}/approve", headers=headers)
    assert approve_resp.status_code == 200
    assert store.blocks[missed_block_id].status == BlockStatus.CANCELLED
    assert store.blocks[completed_block_id].status == BlockStatus.COMPLETED
    assert store.blocks[locked_block_id].is_locked is True
    assert client.get("/api/v1/schedule/conflicts", headers=headers).json() == []


def test_stale_recovery_proposal_and_protected_block_tampering_rejected(
    recovery_ctx: tuple[TestClient, _RecoveryStore],
) -> None:
    """Stale recovery proposals and attempts to MOVE/CANCEL locked blocks return 409."""
    client, store = recovery_ctx
    headers, user_id = _register(client, "stale_rec@example.com")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    now = datetime.now(timezone.utc)
    locked_id = uuid4()
    store.blocks[locked_id] = ScheduleBlock(
        id=locked_id,
        user_id=user_id,
        title="Locked Meeting",
        start_time=now + timedelta(hours=2),
        end_time=now + timedelta(hours=3),
        block_type=BlockType.FIXED_EVENT,
        status=BlockStatus.PLANNED,
        is_locked=True,
        created_at=now,
        updated_at=now,
    )

    task_id = UUID(
        client.post(
            "/api/v1/tasks",
            headers=headers,
            json={"title": "Work Item", "estimated_duration_minutes": 30},
        ).json()["id"]
    )
    delay_data = client.post(
        "/api/v1/recovery/delay",
        headers=headers,
        json={"task_id": str(task_id), "extra_minutes": 15},
    ).json()
    prop_id = UUID(delay_data["proposal"]["id"])

    # Make proposed slot stale (in the past)
    store.proposals[prop_id].items[0].proposed_start_time = now - timedelta(minutes=5)
    store.proposals[prop_id].items[0].proposed_end_time = now + timedelta(minutes=40)
    assert client.post(f"/api/v1/proposals/{prop_id}/approve", headers=headers).status_code == 409

    # Also verify a proposal attempting to MOVE a locked block is rejected with 409
    store.proposals[prop_id].items[0].action_type = ProposalActionType.MOVE
    store.proposals[prop_id].items[0].schedule_block_id = locked_id
    store.proposals[prop_id].items[0].proposed_start_time = now + timedelta(hours=4)
    store.proposals[prop_id].items[0].proposed_end_time = now + timedelta(hours=5)
    assert client.post(f"/api/v1/proposals/{prop_id}/approve", headers=headers).status_code == 409


def test_cross_user_recovery_isolation_and_atomic_rollback(
    recovery_ctx: tuple[TestClient, _RecoveryStore],
) -> None:
    """Cross-user recovery calls return 404, and DB commit errors trigger full rollback."""
    client, store = recovery_ctx
    headers_a, user_a = _register(client, "alice_rec@example.com")
    headers_b, _ = _register(client, "bob_rec@example.com")
    store.preferences[user_a].work_start_time = time(0, 0)
    store.preferences[user_a].work_end_time = time(23, 59)

    task_a_id = client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={"title": "Alice Recovery Task", "estimated_duration_minutes": 45},
    ).json()["id"]

    # Bob cannot trigger delay/interruption/analyze on Alice's task
    assert (
        client.post(
            "/api/v1/recovery/delay",
            headers=headers_b,
            json={"task_id": task_a_id, "extra_minutes": 15},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/recovery/interruption",
            headers=headers_b,
            json={
                "start_time": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
                "duration_minutes": 30,
                "affected_task_id": task_a_id,
            },
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/recovery/analyze",
            headers=headers_b,
            json={"delayed_task_ids": [task_a_id]},
        ).status_code
        == 404
    )

    # Atomic rollback check on commit failure during approve
    delay_resp = client.post(
        "/api/v1/recovery/delay",
        headers=headers_a,
        json={"task_id": task_a_id, "extra_minutes": 15},
    ).json()
    prop_id = UUID(delay_resp["proposal"]["id"])

    store.fail_next_commit = True
    with pytest.raises(RuntimeError, match="Simulated database failure"):
        client.post(f"/api/v1/proposals/{prop_id}/approve", headers=headers_a)

    assert store.rollback_count >= 1
    assert len(store.blocks) == 0  # Nothing committed on failure


def test_recovery_reports_deadline_warnings_and_unscheduled_tasks(
    recovery_ctx: tuple[TestClient, _RecoveryStore],
) -> None:
    """When delayed task cannot fit before deadline, recovery reports explicit warning and unscheduled minutes."""
    client, store = recovery_ctx
    headers, user_id = _register(client, "deadline_rec@example.com")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    now = datetime.now(timezone.utc)
    task_id = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Tight Deadline Task",
            "estimated_duration_minutes": 30,
            "deadline": (now + timedelta(minutes=45)).isoformat(),
        },
    ).json()["id"]

    resp = client.post(
        "/api/v1/recovery/delay",
        headers=headers,
        json={"task_id": task_id, "extra_minutes": 90, "horizon_days": 1},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["unscheduled_tasks"]) == 1
    assert data["unscheduled_tasks"][0]["unscheduled_minutes"] > 0
    assert len(data["deadline_warnings"]) == 1
