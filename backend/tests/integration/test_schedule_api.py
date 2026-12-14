"""API integration tests for deterministic schedule generation and proposal approval safety."""

from collections.abc import Generator
from datetime import datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.sql.elements import BinaryExpression

from app.core.database import get_db
from app.main import app
from app.models.enums import BlockStatus, ProposalStatus, TaskStatus
from app.models.schedule_block import ScheduleBlock
from app.models.schedule_proposal import ScheduleProposal
from app.models.schedule_proposal_item import ScheduleProposalItem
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


class _ScheduleStore:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.preferences: dict[UUID, UserPreference] = {}
        self.tasks: dict[UUID, Task] = {}
        self.blocks: dict[UUID, ScheduleBlock] = {}
        self.proposals: dict[UUID, ScheduleProposal] = {}


class _ScheduleSession:
    """Non-SQLite in-memory session supporting User, Preference, Task, Block, and Proposal."""

    def __init__(self, store: _ScheduleStore) -> None:
        self._store = store
        self._pending_add: list[object] = []
        self._pending_delete: list[object] = []

    def add(self, obj: object) -> None:
        self._pending_add.append(obj)

    def delete(self, obj: object) -> None:
        self._pending_delete.append(obj)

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

    def commit(self) -> None:
        self.flush()
        self._pending_add.clear()
        for obj in self._pending_delete:
            if isinstance(obj, ScheduleBlock):
                self._store.blocks.pop(obj.id, None)
        self._pending_delete.clear()

    def rollback(self) -> None:
        self._pending_add.clear()
        self._pending_delete.clear()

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
            rows = [
                p for p in self._store.preferences.values()
                if all(self._matches(p, c) for c in criteria)
            ]
            return _InMemoryResult(rows)

        if "schedule_blocks" in table_hint:
            rows = [
                b for b in self._store.blocks.values()
                if all(self._matches(b, c) for c in criteria)
            ]
            rows.sort(key=lambda b: b.start_time)
            return _InMemoryResult(rows)

        if "schedule_proposals" in table_hint:
            rows = [
                p for p in self._store.proposals.values()
                if all(self._matches(p, c) for c in criteria)
            ]
            rows.sort(key=lambda p: p.created_at, reverse=True)
            return _InMemoryResult(rows)

        if "tasks" in table_hint:
            rows = [
                t for t in self._store.tasks.values()
                if all(self._matches(t, c) for c in criteria)
            ]
            return _InMemoryResult(rows)

        if "users" in table_hint:
            rows = [
                u for u in self._store.users.values()
                if all(self._matches(u, c) for c in criteria)
            ]
            return _InMemoryResult(rows)

        return _InMemoryResult([])


@pytest.fixture()
def schedule_ctx() -> Generator[tuple[TestClient, _ScheduleStore], None, None]:
    store = _ScheduleStore()

    def override_get_db() -> Generator[_ScheduleSession, None, None]:
        yield _ScheduleSession(store)

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, store
    finally:
        app.dependency_overrides.clear()


def _register_user(
    client: TestClient,
    email: str,
    tz: str = "UTC",
) -> tuple[dict[str, str], UUID]:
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


def test_schedule_and_proposal_endpoints_require_auth(
    schedule_ctx: tuple[TestClient, _ScheduleStore],
) -> None:
    """All schedule and proposal routes must return 401 when unauthenticated."""
    client, _ = schedule_ctx
    sample_id = uuid4()

    assert client.get("/api/v1/schedule/blocks").status_code == 401
    assert client.get("/api/v1/schedule/conflicts").status_code == 401
    assert client.post("/api/v1/schedule/generate", json={}).status_code == 401
    assert client.get("/api/v1/proposals").status_code == 401
    assert client.post(f"/api/v1/proposals/{sample_id}/approve").status_code == 401
    assert client.post(f"/api/v1/proposals/{sample_id}/reject").status_code == 401


def test_generate_creates_pending_proposal_only_and_approve_commits_atomically(
    schedule_ctx: tuple[TestClient, _ScheduleStore],
) -> None:
    """Generation must not alter schedule_blocks; approval commits blocks and updates task status."""
    client, store = schedule_ctx
    headers, user_id = _register_user(client, "planner@example.com", tz="UTC")
    # Force wide 24h working window in store so test works reliably at any UTC hour of day
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    task_resp = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Build Scheduler Tests",
            "estimated_duration_minutes": 60,
            "priority": "HIGH",
            "deadline": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
        },
    )
    assert task_resp.status_code == 201
    task_id = UUID(task_resp.json()["id"])

    gen_resp = client.post(
        "/api/v1/schedule/generate",
        headers=headers,
        json={"horizon_days": 2},
    )
    assert gen_resp.status_code == 200
    gen_data = gen_resp.json()

    assert gen_data["proposal"] is not None
    proposal_id = UUID(gen_data["proposal"]["id"])
    assert gen_data["proposal"]["status"] == "PENDING"
    assert len(gen_data["proposal"]["items"]) == 1

    # Committed schedule_blocks MUST remain empty and Task MUST stay TODO until approved
    assert len(store.blocks) == 0
    assert store.tasks[task_id].status == TaskStatus.TODO

    # Approve proposal
    approve_resp = client.post(
        f"/api/v1/proposals/{proposal_id}/approve",
        headers=headers,
    )
    assert approve_resp.status_code == 200
    approved = approve_resp.json()
    assert approved["status"] == "APPROVED"
    assert approved["decision_at"] is not None
    assert len(store.blocks) == 1
    assert store.tasks[task_id].status == TaskStatus.SCHEDULED

    # Duplicate approval must fail with 409 Conflict
    dup_resp = client.post(
        f"/api/v1/proposals/{proposal_id}/approve",
        headers=headers,
    )
    assert dup_resp.status_code == 409


def test_reject_proposal_leaves_schedule_blocks_and_task_untouched(
    schedule_ctx: tuple[TestClient, _ScheduleStore],
) -> None:
    """Rejecting a PENDING proposal marks it REJECTED without changing blocks or tasks."""
    client, store = schedule_ctx
    headers, user_id = _register_user(client, "rejecter@example.com", tz="UTC")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    task_resp = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Review Notes", "estimated_duration_minutes": 45},
    ).json()
    task_id = UUID(task_resp["id"])

    gen_data = client.post(
        "/api/v1/schedule/generate",
        headers=headers,
        json={"horizon_days": 2},
    ).json()
    proposal_id = gen_data["proposal"]["id"]

    reject_resp = client.post(
        f"/api/v1/proposals/{proposal_id}/reject",
        headers=headers,
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["status"] == "REJECTED"
    assert len(store.blocks) == 0
    assert store.tasks[task_id].status == TaskStatus.TODO

    # Cannot approve a rejected proposal
    assert (
        client.post(f"/api/v1/proposals/{proposal_id}/approve", headers=headers).status_code
        == 409
    )


def test_stale_or_conflicting_proposal_rejected_safely_with_409(
    schedule_ctx: tuple[TestClient, _ScheduleStore],
) -> None:
    """Approval must re-check conflicts and task state and reject stale proposals with 409."""
    client, store = schedule_ctx
    headers, user_id = _register_user(client, "stale@example.com", tz="UTC")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    task_data = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Conflict Target", "estimated_duration_minutes": 60},
    ).json()
    task_id = UUID(task_data["id"])

    gen_data = client.post(
        "/api/v1/schedule/generate",
        headers=headers,
        json={"horizon_days": 2},
    ).json()
    proposal_id = gen_data["proposal"]["id"]
    proposed_item = gen_data["proposal"]["items"][0]

    # Case 1: User adds a fixed event overlapping the proposed slot before approving
    fixed_resp = client.post(
        "/api/v1/schedule/blocks",
        headers=headers,
        json={
            "title": "Sudden Meeting",
            "start_time": proposed_item["proposed_start_time"],
            "end_time": proposed_item["proposed_end_time"],
            "is_locked": True,
        },
    )
    assert fixed_resp.status_code == 201

    conflict_approve = client.post(
        f"/api/v1/proposals/{proposal_id}/approve",
        headers=headers,
    )
    assert conflict_approve.status_code == 409
    assert len(store.blocks) == 1  # Only the fixed meeting exists; proposed block NOT added
    assert store.proposals[UUID(proposal_id)].status == ProposalStatus.PENDING

    # Case 2: Remove fixed event, mark task COMPLETED, then try approving -> 409 stale task
    client.delete(f"/api/v1/schedule/blocks/{fixed_resp.json()['id']}", headers=headers)
    client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"status": "COMPLETED"},
    )
    stale_task_approve = client.post(
        f"/api/v1/proposals/{proposal_id}/approve",
        headers=headers,
    )
    assert stale_task_approve.status_code == 409
    assert len(store.blocks) == 0


def test_cross_user_isolation_and_fixed_block_overlap_guard(
    schedule_ctx: tuple[TestClient, _ScheduleStore],
) -> None:
    """Users cannot view/approve/reject/delete another user's blocks or proposals."""
    client, store = schedule_ctx
    headers_a, user_a = _register_user(client, "alice@example.com")
    headers_b, _ = _register_user(client, "bob@example.com")
    store.preferences[user_a].work_start_time = time(0, 0)
    store.preferences[user_a].work_end_time = time(23, 59)

    start = datetime.now(timezone.utc) + timedelta(hours=2)
    end = start + timedelta(hours=1)
    block_a = client.post(
        "/api/v1/schedule/blocks",
        headers=headers_a,
        json={"title": "Alice Class", "start_time": start.isoformat(), "end_time": end.isoformat()},
    )
    assert block_a.status_code == 201
    block_a_id = block_a.json()["id"]

    # Overlapping fixed block for Alice -> 409
    overlap_a = client.post(
        "/api/v1/schedule/blocks",
        headers=headers_a,
        json={
            "title": "Overlapping Event",
            "start_time": (start + timedelta(minutes=15)).isoformat(),
            "end_time": (end + timedelta(minutes=15)).isoformat(),
        },
    )
    assert overlap_a.status_code == 409

    task_a = client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={"title": "Alice Task", "estimated_duration_minutes": 30},
    ).json()
    gen_a = client.post(
        "/api/v1/schedule/generate",
        headers=headers_a,
        json={"horizon_days": 2},
    ).json()
    prop_a_id = gen_a["proposal"]["id"]

    # Bob cannot see or mutate Alice's blocks, tasks, or proposals
    assert client.get("/api/v1/schedule/blocks", headers=headers_b).json() == []
    assert client.get("/api/v1/proposals", headers=headers_b).json() == []
    assert client.get(f"/api/v1/proposals/{prop_a_id}", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/proposals/{prop_a_id}/approve", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/proposals/{prop_a_id}/reject", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/schedule/blocks/{block_a_id}", headers=headers_b).status_code == 404
    assert (
        client.post(
            "/api/v1/schedule/generate",
            headers=headers_b,
            json={"task_ids": [task_a["id"]]},
        ).status_code
        == 404
    )


def test_generated_slots_respect_minimum_lead_time_and_approve_cleanly(
    schedule_ctx: tuple[TestClient, _ScheduleStore],
) -> None:
    """Generated slots start at least 5 minutes in the future so users can review and approve."""
    client, store = schedule_ctx
    headers, user_id = _register_user(client, "leadtime@example.com", tz="UTC")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Review Lead Time", "estimated_duration_minutes": 45},
    )

    before_gen = datetime.now(timezone.utc)
    gen_resp = client.post(
        "/api/v1/schedule/generate",
        headers=headers,
        json={"horizon_days": 2},
    )
    assert gen_resp.status_code == 200
    gen_data = gen_resp.json()
    proposal_id = gen_data["proposal"]["id"]
    first_start = datetime.fromisoformat(
        gen_data["proposal"]["items"][0]["proposed_start_time"].replace("Z", "+00:00")
    )

    # Minimum 5-minute lead time from request start
    assert first_start >= before_gen + timedelta(minutes=5)

    approve_resp = client.post(
        f"/api/v1/proposals/{proposal_id}/approve",
        headers=headers,
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "APPROVED"


def test_proposal_that_becomes_stale_is_rejected_with_409(
    schedule_ctx: tuple[TestClient, _ScheduleStore],
) -> None:
    """Approval must reject proposals whose proposed start time is now in the past."""
    client, store = schedule_ctx
    headers, user_id = _register_user(client, "pastslot@example.com", tz="UTC")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Stale Slot Task", "estimated_duration_minutes": 30},
    )
    gen_data = client.post(
        "/api/v1/schedule/generate",
        headers=headers,
        json={"horizon_days": 2},
    ).json()
    proposal_id = UUID(gen_data["proposal"]["id"])

    # Simulate time passing so the proposed slot is now in the past
    past_start = datetime.now(timezone.utc) - timedelta(minutes=2)
    store.proposals[proposal_id].items[0].proposed_start_time = past_start
    store.proposals[proposal_id].items[0].proposed_end_time = past_start + timedelta(minutes=30)

    stale_resp = client.post(
        f"/api/v1/proposals/{proposal_id}/approve",
        headers=headers,
    )
    assert stale_resp.status_code == 409
    assert "past" in stale_resp.json()["detail"].lower()
    assert len(store.blocks) == 0


def test_existing_locked_and_completed_blocks_remain_protected(
    schedule_ctx: tuple[TestClient, _ScheduleStore],
) -> None:
    """Completed and locked blocks are never moved, deleted, or overlapped during generation/approval."""
    client, store = schedule_ctx
    headers, user_id = _register_user(client, "protected@example.com", tz="UTC")
    store.preferences[user_id].work_start_time = time(0, 0)
    store.preferences[user_id].work_end_time = time(23, 59)

    now = datetime.now(timezone.utc)
    completed_id = uuid4()
    completed_block = ScheduleBlock(
        id=completed_id,
        user_id=user_id,
        title="Completed Morning Study",
        start_time=now + timedelta(minutes=6),
        end_time=now + timedelta(minutes=36),
        block_type="TASK",
        status=BlockStatus.COMPLETED,
        is_locked=False,
        created_at=now,
        updated_at=now,
    )
    locked_id = uuid4()
    locked_block = ScheduleBlock(
        id=locked_id,
        user_id=user_id,
        title="Locked Lecture",
        start_time=now + timedelta(minutes=45),
        end_time=now + timedelta(minutes=105),
        block_type="FIXED_EVENT",
        status=BlockStatus.PLANNED,
        is_locked=True,
        created_at=now,
        updated_at=now,
    )
    store.blocks[completed_id] = completed_block
    store.blocks[locked_id] = locked_block

    client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "New Focus Session", "estimated_duration_minutes": 45},
    )
    gen_data = client.post(
        "/api/v1/schedule/generate",
        headers=headers,
        json={"horizon_days": 2},
    ).json()
    proposal_id = gen_data["proposal"]["id"]

    approve_resp = client.post(
        f"/api/v1/proposals/{proposal_id}/approve",
        headers=headers,
    )
    assert approve_resp.status_code == 200

    # Completed and locked blocks remain untouched and 0 conflicts exist
    assert store.blocks[completed_id].start_time == completed_block.start_time
    assert store.blocks[completed_id].status == BlockStatus.COMPLETED
    assert store.blocks[locked_id].start_time == locked_block.start_time
    assert store.blocks[locked_id].is_locked is True
    assert client.get("/api/v1/schedule/conflicts", headers=headers).json() == []
