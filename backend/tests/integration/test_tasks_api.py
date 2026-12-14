"""API integration tests for authenticated Task CRUD and ownership isolation."""

from collections.abc import Generator
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList

from app.core.database import get_db
from app.main import app
from app.models.enums import TaskLogAction, TaskPriority, TaskStatus
from app.models.task import Task
from app.models.task_log import TaskLog
from app.models.user import User


class _FakeExecuteResult:
    """Supports scalar_one(), scalar_one_or_none(), and scalars().all()."""

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one(self) -> Any:
        return self._rows[0]

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalars(self) -> "_FakeExecuteResult":
        return self

    def all(self) -> list[Any]:
        return list(self._rows)


class _InMemoryStore:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.tasks: dict[UUID, Task] = {}
        self.task_logs: dict[UUID, TaskLog] = {}


class _InMemoryAppSession:
    """Non-SQLite in-memory session supporting User, Task, and TaskLog queries."""

    def __init__(self, store: _InMemoryStore) -> None:
        self._store = store
        self._pending_add: list[object] = []
        self._pending_delete: list[object] = []

    def add(self, obj: object) -> None:
        self._pending_add.append(obj)

    def delete(self, obj: object) -> None:
        self._pending_delete.append(obj)

    def commit(self) -> None:
        now = datetime.now(timezone.utc)
        for obj in self._pending_add:
            if isinstance(obj, User):
                if obj.id is None:
                    obj.id = uuid4()
                obj.created_at = obj.created_at or now
                obj.updated_at = obj.updated_at or now
                if obj.preference is not None:
                    obj.preference.id = obj.preference.id or uuid4()
                    obj.preference.user_id = obj.id
                self._store.users[obj.id] = obj
            elif isinstance(obj, Task):
                if obj.id is None:
                    obj.id = uuid4()
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self._store.tasks[obj.id] = obj
            elif isinstance(obj, TaskLog):
                if obj.id is None:
                    obj.id = uuid4()
                obj.created_at = obj.created_at or now
                self._store.task_logs[obj.id] = obj
        self._pending_add.clear()

        for obj in self._pending_delete:
            if isinstance(obj, Task):
                self._store.tasks.pop(obj.id, None)
        self._pending_delete.clear()

    def rollback(self) -> None:
        self._pending_add.clear()
        self._pending_delete.clear()

    def refresh(self, obj: object) -> None:
        if isinstance(obj, Task):
            obj.updated_at = datetime.now(timezone.utc)

    @staticmethod
    def _matches_criterion(obj: Any, criterion: Any) -> bool:
        if isinstance(criterion, BooleanClauseList):
            # Handles OR search clauses: title ILIKE pattern OR description ILIKE pattern
            return any(
                _InMemoryAppSession._matches_criterion(obj, clause)
                for clause in criterion.clauses
            )
        if not isinstance(criterion, BinaryExpression):
            return True

        col_name = getattr(criterion.left, "key", None)
        op_name = getattr(criterion.operator, "__name__", "")
        right_val = getattr(criterion.right, "value", None)
        attr_val = getattr(obj, col_name, None)

        if op_name == "eq":
            return attr_val == right_val
        if op_name == "le":
            return attr_val is not None and attr_val <= right_val
        if op_name == "is_not" and right_val is None:
            return attr_val is not None
        if op_name == "ilike":
            needle = str(right_val).strip("%").lower()
            return attr_val is not None and needle in str(attr_val).lower()
        return True

    def execute(self, statement: Any) -> _FakeExecuteResult:
        columns = list(getattr(statement, "selected_columns", ()))
        criteria = list(getattr(statement, "_where_criteria", ()))

        # Identify target model from selected columns
        first_col_str = str(columns[0]) if columns else ""
        if "count(" in first_col_str.lower() or first_col_str.startswith("count"):
            matched = [
                t
                for t in self._store.tasks.values()
                if all(self._matches_criterion(t, c) for c in criteria)
            ]
            return _FakeExecuteResult([len(matched)])

        if "task_logs" in first_col_str:
            matched_logs = [
                log.id
                for log in self._store.task_logs.values()
                if all(self._matches_criterion(log, c) for c in criteria)
            ]
            return _FakeExecuteResult(matched_logs)

        if "users" in first_col_str:
            matched_users = [
                u
                for u in self._store.users.values()
                if all(self._matches_criterion(u, c) for c in criteria)
            ]
            return _FakeExecuteResult(matched_users)

        matched_tasks = [
            t
            for t in self._store.tasks.values()
            if all(self._matches_criterion(t, c) for c in criteria)
        ]

        # Deterministic ordering matching task_service.list_tasks
        matched_tasks.sort(
            key=lambda t: (
                t.deadline is None,
                t.deadline or datetime.max.replace(tzinfo=timezone.utc),
                -t.created_at.timestamp(),
            )
        )
        offset = getattr(statement, "_offset", None) or 0
        limit = getattr(statement, "_limit", None)
        sliced = (
            matched_tasks[offset : offset + limit]
            if limit is not None
            else matched_tasks[offset:]
        )
        return _FakeExecuteResult(sliced)


@pytest.fixture()
def test_context() -> Generator[tuple[TestClient, _InMemoryStore], None, None]:
    store = _InMemoryStore()

    def override_get_db() -> Generator[_InMemoryAppSession, None, None]:
        yield _InMemoryAppSession(store)

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, store
    finally:
        app.dependency_overrides.clear()


def _register_and_headers(
    client: TestClient,
    name: str,
    email: str,
) -> tuple[dict[str, str], UUID]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "email": email,
            "password": "StrongPassword!123",
            "timezone": "UTC",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, UUID(data["user"]["id"])


def test_task_endpoints_require_authentication(
    test_context: tuple[TestClient, _InMemoryStore],
) -> None:
    """All five /tasks endpoints must return 401 when unauthenticated."""
    client, _ = test_context
    sample_id = uuid4()

    assert client.post("/api/v1/tasks", json={"title": "A", "estimated_duration_minutes": 30}).status_code == 401
    assert client.get("/api/v1/tasks").status_code == 401
    assert client.get(f"/api/v1/tasks/{sample_id}").status_code == 401
    assert client.patch(f"/api/v1/tasks/{sample_id}", json={"title": "B"}).status_code == 401
    assert client.delete(f"/api/v1/tasks/{sample_id}").status_code == 401


def test_create_task_initializes_remaining_duration_and_normalizes_utc(
    test_context: tuple[TestClient, _InMemoryStore],
) -> None:
    """POST /tasks assigns user_id, defaults remaining duration, and normalizes deadline to UTC."""
    client, _ = test_context
    headers, user_id = _register_and_headers(client, "Alice", "alice@example.com")

    resp = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Prepare CN Viva",
            "description": "Review TCP congestion control",
            "deadline": "2026-12-20T18:30:00+05:30",
            "estimated_duration_minutes": 120,
            "priority": "HIGH",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["user_id"] == str(user_id)
    assert data["title"] == "Prepare CN Viva"
    assert data["estimated_duration_minutes"] == 120
    assert data["remaining_duration_minutes"] == 120
    assert data["priority"] == "HIGH"
    assert data["status"] == "TODO"
    assert data["deadline"].startswith("2026-12-20T13:00:00")


def test_list_tasks_filters_pagination_and_validation(
    test_context: tuple[TestClient, _InMemoryStore],
) -> None:
    """GET /tasks returns only the caller's tasks and validates filters & pagination."""
    client, _ = test_context
    headers_a, _ = _register_and_headers(client, "Alice", "alice@example.com")
    headers_b, _ = _register_and_headers(client, "Bob", "bob@example.com")

    client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={
            "title": "DBMS Lab",
            "estimated_duration_minutes": 60,
            "priority": "HIGH",
            "status": "TODO",
            "deadline": "2026-12-16T12:00:00Z",
        },
    )
    client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={
            "title": "Gym Workout",
            "estimated_duration_minutes": 45,
            "priority": "LOW",
            "status": "COMPLETED",
            "deadline": "2026-12-18T12:00:00Z",
        },
    )
    client.post(
        "/api/v1/tasks",
        headers=headers_b,
        json={"title": "Bob Secret Task", "estimated_duration_minutes": 30},
    )

    all_a = client.get("/api/v1/tasks", headers=headers_a)
    assert all_a.status_code == 200
    assert all_a.json()["total"] == 2
    assert all(item["title"] != "Bob Secret Task" for item in all_a.json()["items"])

    filtered = client.get(
        "/api/v1/tasks",
        headers=headers_a,
        params={
            "status": "TODO",
            "priority": "HIGH",
            "due_before": "2026-12-17T00:00:00Z",
            "search": "dbms",
            "limit": 10,
            "offset": 0,
        },
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["title"] == "DBMS Lab"

    assert client.get("/api/v1/tasks?limit=0", headers=headers_a).status_code == 422
    assert client.get("/api/v1/tasks?offset=-1", headers=headers_a).status_code == 422
    assert client.get(
        "/api/v1/tasks?due_before=2026-12-17T00:00:00",
        headers=headers_a,
    ).status_code == 422


def test_cross_user_isolation_returns_404_for_read_update_delete(
    test_context: tuple[TestClient, _InMemoryStore],
) -> None:
    """User B must receive 404 when attempting GET, PATCH, or DELETE on User A's task."""
    client, _ = test_context
    headers_a, _ = _register_and_headers(client, "Alice", "alice@example.com")
    headers_b, _ = _register_and_headers(client, "Bob", "bob@example.com")

    created = client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={"title": "Alice Private Task", "estimated_duration_minutes": 90},
    ).json()
    task_id = created["id"]

    assert client.get(f"/api/v1/tasks/{task_id}", headers=headers_a).status_code == 200
    assert client.get(f"/api/v1/tasks/{task_id}", headers=headers_b).status_code == 404
    assert (
        client.patch(
            f"/api/v1/tasks/{task_id}",
            headers=headers_b,
            json={"title": "Hijacked"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/tasks/{task_id}", headers=headers_b).status_code == 404

    # Verify Alice's task was untouched
    still_there = client.get(f"/api/v1/tasks/{task_id}", headers=headers_a)
    assert still_there.status_code == 200
    assert still_there.json()["title"] == "Alice Private Task"


def test_patch_updates_only_explicitly_provided_fields(
    test_context: tuple[TestClient, _InMemoryStore],
) -> None:
    """PATCH /tasks/{id} must update provided fields while preserving omitted ones."""
    client, _ = test_context
    headers, _ = _register_and_headers(client, "Alice", "alice@example.com")

    created = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Original Title",
            "description": "Keep this note",
            "estimated_duration_minutes": 100,
            "priority": "MEDIUM",
        },
    ).json()
    task_id = created["id"]

    patched = client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"status": "IN_PROGRESS", "remaining_duration_minutes": 40},
    )
    assert patched.status_code == 200
    data = patched.json()
    assert data["title"] == "Original Title"
    assert data["description"] == "Keep this note"
    assert data["priority"] == "MEDIUM"
    assert data["status"] == "IN_PROGRESS"
    assert data["estimated_duration_minutes"] == 100
    assert data["remaining_duration_minutes"] == 40

    # Explicitly passing null for a non-nullable field must be rejected with 422
    bad_null = client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"title": None},
    )
    assert bad_null.status_code == 422


def test_delete_unlogged_task_succeeds_and_logged_task_is_protected(
    test_context: tuple[TestClient, _InMemoryStore],
) -> None:
    """DELETE removes unlogged tasks (204) but refuses to destroy tasks with TaskLogs (409)."""
    client, store = test_context
    headers, user_id = _register_and_headers(client, "Alice", "alice@example.com")

    unlogged = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Draft Task", "estimated_duration_minutes": 30},
    ).json()
    del_resp = client.delete(f"/api/v1/tasks/{unlogged['id']}", headers=headers)
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/tasks/{unlogged['id']}", headers=headers).status_code == 404

    logged_task = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Logged Study Session", "estimated_duration_minutes": 60},
    ).json()
    log_id = uuid4()
    store.task_logs[log_id] = TaskLog(
        id=log_id,
        user_id=user_id,
        task_id=UUID(logged_task["id"]),
        action_type=TaskLogAction.STARTED,
        logged_minutes=25,
        details="Focused session started",
        created_at=datetime.now(timezone.utc),
    )

    blocked_delete = client.delete(
        f"/api/v1/tasks/{logged_task['id']}",
        headers=headers,
    )
    assert blocked_delete.status_code == 409
    assert "CANCELLED" in blocked_delete.json()["detail"]
    assert log_id in store.task_logs
    assert client.get(f"/api/v1/tasks/{logged_task['id']}", headers=headers).status_code == 200
