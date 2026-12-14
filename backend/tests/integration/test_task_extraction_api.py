"""API integration tests for POST /api/v1/tasks/extract and confirm-to-save flow."""

from collections.abc import Generator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.ai.client import (
    AIConfigurationError,
    AIRateLimitError,
    AIServiceError,
    get_task_extraction_client,
)
from app.core.database import get_db
from app.main import app
from tests.integration.test_tasks_api import _InMemoryAppSession, _InMemoryStore


class _MockTaskExtractionClient:
    def __init__(self, response_text: str | Exception) -> None:
        self._response_text = response_text
        self.last_user_prompt = ""

    def generate_task_json(self, system_instruction: str, user_prompt: str) -> str:
        self.last_user_prompt = user_prompt
        if isinstance(self._response_text, Exception):
            raise self._response_text
        return self._response_text


@pytest.fixture()
def extract_test_context() -> Generator[
    tuple[TestClient, _InMemoryStore, dict[str, object]], None, None
]:
    store = _InMemoryStore()
    ai_holder: dict[str, object] = {
        "client": _MockTaskExtractionClient(
            '{"title": "Study DBMS", "estimated_duration_minutes": 90, "priority": "HIGH"}'
        )
    }

    def override_get_db() -> Generator[_InMemoryAppSession, None, None]:
        yield _InMemoryAppSession(store)

    def override_ai_client() -> object:
        return ai_holder["client"]

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_task_extraction_client] = override_ai_client
    try:
        with TestClient(app) as client:
            yield client, store, ai_holder
    finally:
        app.dependency_overrides.clear()


def _register_headers(client: TestClient, timezone: str = "America/New_York") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Extract Tester",
            "email": "extract@example.com",
            "password": "StrongPassword!123",
            "timezone": timezone,
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_extract_requires_authentication(
    extract_test_context: tuple[TestClient, _InMemoryStore, dict[str, object]],
) -> None:
    """Unauthenticated calls to /tasks/extract must return 401."""
    client, _, _ = extract_test_context
    resp = client.post(
        "/api/v1/tasks/extract",
        json={"raw_input": "Finish OS assignment tomorrow"},
    )
    assert resp.status_code == 401


def test_extract_rejects_client_now_and_performs_zero_db_writes(
    extract_test_context: tuple[TestClient, _InMemoryStore, dict[str, object]],
) -> None:
    """Extraction must reject client_now, use user's IANA timezone, and write 0 tasks."""
    client, store, ai_holder = extract_test_context
    headers = _register_headers(client, timezone="Asia/Kolkata")

    # client_now must be rejected (422)
    spoof_resp = client.post(
        "/api/v1/tasks/extract",
        headers=headers,
        json={
            "raw_input": "Finish OS lab tomorrow 5pm",
            "client_now": "2026-01-01T00:00:00Z",
        },
    )
    assert spoof_resp.status_code == 422

    mock_client = _MockTaskExtractionClient(
        """
        {
          "title": "Finish OS Lab",
          "description": "Memory paging exercises",
          "deadline": "2026-12-18T17:00:00+05:30",
          "estimated_duration_minutes": 120,
          "priority": "HIGH",
          "splittable": true,
          "confidence": 0.91
        }
        """
    )
    ai_holder["client"] = mock_client

    resp = client.post(
        "/api/v1/tasks/extract",
        headers=headers,
        json={"raw_input": "Finish OS lab by Friday 5pm, 2 hours, high priority"},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert "Asia/Kolkata" in mock_client.last_user_prompt
    assert data["draft"]["title"] == "Finish OS Lab"
    assert data["draft"]["estimated_duration_minutes"] == 120
    assert data["draft"]["deadline"].startswith("2026-12-18T11:30:00")
    assert data["requires_user_correction"] is False

    # Critical guarantee: extraction MUST perform zero DB writes
    assert len(store.tasks) == 0
    list_resp = client.get("/api/v1/tasks", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 0


def test_extract_then_explicit_confirm_saves_task(
    extract_test_context: tuple[TestClient, _InMemoryStore, dict[str, object]],
) -> None:
    """Draft from /extract can be reviewed/edited and saved via existing POST /tasks."""
    client, store, ai_holder = extract_test_context
    headers = _register_headers(client, timezone="UTC")

    ai_holder["client"] = _MockTaskExtractionClient(
        '{"title": "Draft Resume", "estimated_duration_minutes": null, "priority": "MEDIUM"}'
    )
    extract_resp = client.post(
        "/api/v1/tasks/extract",
        headers=headers,
        json={"raw_input": "Update my resume"},
    )
    assert extract_resp.status_code == 200
    extract_data = extract_resp.json()
    assert extract_data["draft"]["estimated_duration_minutes"] == 60
    assert "estimated_duration_minutes" in extract_data["assumed_fields"]
    assert len(store.tasks) == 0

    # User reviews/edits duration from 60 to 90 and explicitly confirms via POST /tasks
    draft = extract_data["draft"]
    draft["estimated_duration_minutes"] = 90
    save_resp = client.post("/api/v1/tasks", headers=headers, json=draft)
    assert save_resp.status_code == 201
    saved = save_resp.json()
    assert UUID(saved["id"]) in store.tasks
    assert saved["estimated_duration_minutes"] == 90
    assert saved["raw_input"] == "Update my resume"


def test_extract_ai_error_mappings(
    extract_test_context: tuple[TestClient, _InMemoryStore, dict[str, object]],
) -> None:
    """Missing key -> 503, rate limit -> 429, upstream/bad JSON -> 502; never leaks secrets."""
    client, store, ai_holder = extract_test_context
    headers = _register_headers(client)

    ai_holder["client"] = _MockTaskExtractionClient(
        AIConfigurationError("AI task extraction is not configured on the server.")
    )
    assert (
        client.post(
            "/api/v1/tasks/extract",
            headers=headers,
            json={"raw_input": "Read chapter 4"},
        ).status_code
        == 503
    )

    ai_holder["client"] = _MockTaskExtractionClient(
        AIRateLimitError("AI extraction rate limit reached.")
    )
    assert (
        client.post(
            "/api/v1/tasks/extract",
            headers=headers,
            json={"raw_input": "Read chapter 4"},
        ).status_code
        == 429
    )

    ai_holder["client"] = _MockTaskExtractionClient(
        AIServiceError("AI service is unavailable.")
    )
    assert (
        client.post(
            "/api/v1/tasks/extract",
            headers=headers,
            json={"raw_input": "Read chapter 4"},
        ).status_code
        == 502
    )

    ai_holder["client"] = _MockTaskExtractionClient("not-json-at-all")
    assert (
        client.post(
            "/api/v1/tasks/extract",
            headers=headers,
            json={"raw_input": "Read chapter 4"},
        ).status_code
        == 502
    )

    assert len(store.tasks) == 0
