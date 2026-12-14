"""Unit tests for natural-language prompt building and untrusted Gemini JSON validation."""

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.ai.prompts import build_task_extraction_prompt
from app.ai.task_parser import (
    AIResponseValidationError,
    extract_task_draft,
    validate_gemini_task_json,
)
from app.models.enums import TaskPriority
from app.schemas.ai_task import NaturalLanguageTaskRequest


class _FakeGeminiClient:
    def __init__(self, response_text: str) -> None:
        self.response_text = response_text
        self.last_system_instruction = ""
        self.last_user_prompt = ""

    def generate_task_json(self, system_instruction: str, user_prompt: str) -> str:
        self.last_system_instruction = system_instruction
        self.last_user_prompt = user_prompt
        return self.response_text


def test_request_rejects_client_now_and_blank_input() -> None:
    """Request schema must forbid client_now and reject blank strings."""
    with pytest.raises(ValidationError):
        NaturalLanguageTaskRequest(
            raw_input="Study DBMS tomorrow",
            client_now="2026-01-01T00:00:00Z",  # type: ignore[call-arg]
        )

    with pytest.raises(ValidationError):
        NaturalLanguageTaskRequest(raw_input="   ")


def test_prompt_uses_server_utc_converted_to_user_timezone() -> None:
    """Prompt must anchor Gemini using server UTC converted to user's IANA timezone."""
    fixed_utc = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    prompt_ny = build_task_extraction_prompt(
        raw_input="Finish lab by tomorrow 5pm",
        user_timezone="America/New_York",
        now_utc=fixed_utc,
    )
    assert "2026-12-14T07:00:00-05:00" in prompt_ny
    assert "America/New_York" in prompt_ny

    prompt_ist = build_task_extraction_prompt(
        raw_input="Finish lab by tomorrow 5pm",
        user_timezone="Asia/Kolkata",
        now_utc=fixed_utc,
    )
    assert "2026-12-14T17:30:00+05:30" in prompt_ist
    assert "Asia/Kolkata" in prompt_ist


def test_extract_valid_gemini_response() -> None:
    """Valid structured Gemini JSON produces a clean draft normalized to UTC."""
    fake_json = """
    {
      "title": "Submit OS Lab Report",
      "description": "Include paging diagrams",
      "deadline": "2026-12-18T18:30:00+05:30",
      "estimated_duration_minutes": 120,
      "priority": "HIGH",
      "splittable": true,
      "confidence": 0.94,
      "extraction_notes": []
    }
    """
    fake_client = _FakeGeminiClient(fake_json)
    result = extract_task_draft(
        raw_input="Submit OS lab report by Friday 6:30pm, takes 2 hours, high priority",
        user_timezone="Asia/Kolkata",
        client=fake_client,
        now_utc=datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc),
    )

    assert result.requires_user_correction is False
    assert result.invalid_fields == []
    assert result.missing_fields == []
    assert result.assumed_fields == []
    assert result.draft.title == "Submit OS Lab Report"
    assert result.draft.description == "Include paging diagrams"
    assert result.draft.deadline == datetime(2026, 12, 18, 13, 0, tzinfo=timezone.utc)
    assert result.draft.estimated_duration_minutes == 120
    assert result.draft.priority == TaskPriority.HIGH
    assert result.draft.splittable is True
    assert result.confidence == 0.94


def test_missing_duration_suggests_60_minutes_clearly_marked_as_assumption() -> None:
    """When duration is omitted, 60m is suggested and explicitly flagged as an assumption."""
    raw_json = """
    {
      "title": "Prepare Resume",
      "description": null,
      "deadline": null,
      "estimated_duration_minutes": null,
      "priority": null,
      "splittable": null,
      "confidence": 0.8
    }
    """
    result = validate_gemini_task_json(
        raw_json_text=raw_json,
        raw_input="Prepare Resume",
        user_timezone="UTC",
    )

    assert result.draft.estimated_duration_minutes == 60
    assert "estimated_duration_minutes" in result.missing_fields
    assert "estimated_duration_minutes" in result.assumed_fields
    assert "deadline" in result.missing_fields
    assert "priority" in result.assumed_fields
    assert any("assumption" in w.lower() and "60" in w for w in result.warnings)


@pytest.mark.parametrize("bad_duration", [-30, 0, 50000, "two hours", True, 45.5])
def test_invalid_or_unreasonable_durations_are_never_clamped(bad_duration: object) -> None:
    """Invalid durations must be set to None and require user correction—never clamped."""
    import json

    raw_json = json.dumps(
        {
            "title": "Study Algorithms",
            "estimated_duration_minutes": bad_duration,
            "priority": "MEDIUM",
            "splittable": True,
        }
    )
    result = validate_gemini_task_json(
        raw_json_text=raw_json,
        raw_input="Study Algorithms",
        user_timezone="UTC",
    )

    assert result.draft.estimated_duration_minutes is None
    assert "estimated_duration_minutes" in result.invalid_fields
    assert result.requires_user_correction is True
    assert any("duration" in w.lower() for w in result.warnings)


def test_invalid_deadline_and_naive_deadline_handling() -> None:
    """Invalid date strings are flagged; naive valid dates use user's IANA timezone."""
    invalid_date_json = """
    {
      "title": "Submit Form",
      "deadline": "sometime next month maybe",
      "estimated_duration_minutes": 30
    }
    """
    invalid_res = validate_gemini_task_json(invalid_date_json, "Submit Form", "UTC")
    assert invalid_res.draft.deadline is None
    assert "deadline" in invalid_res.invalid_fields
    assert invalid_res.requires_user_correction is True

    naive_date_json = """
    {
      "title": "Evening Review",
      "deadline": "2026-12-20T18:30:00",
      "estimated_duration_minutes": 45
    }
    """
    naive_res = validate_gemini_task_json(naive_date_json, "Evening Review", "Asia/Kolkata")
    assert naive_res.draft.deadline == datetime(2026, 12, 20, 13, 0, tzinfo=timezone.utc)
    assert naive_res.requires_user_correction is False


def test_malformed_ai_json_raises_validation_error() -> None:
    """Non-JSON or non-object AI responses must raise AIResponseValidationError."""
    with pytest.raises(AIResponseValidationError):
        validate_gemini_task_json("not valid json {", "Read notes", "UTC")

    with pytest.raises(AIResponseValidationError):
        validate_gemini_task_json('["array", "not", "object"]', "Read notes", "UTC")


def test_default_gemini_model_is_35_flash_lite() -> None:
    """Default Settings.gemini_model must use gemini-3.5-flash-lite."""
    from app.core.config import Settings

    settings = Settings(_env_file=None)
    assert settings.gemini_model == "gemini-3.5-flash-lite"


def test_gemini_client_missing_key_raises_config_error() -> None:
    """Placeholder or blank API keys must raise AIConfigurationError."""
    from app.ai.client import AIConfigurationError, GeminiTaskClient

    for bad_key in ("", "   ", "your_gemini_api_key_here"):
        client = GeminiTaskClient(api_key=bad_key)
        with pytest.raises(AIConfigurationError):
            client.generate_task_json("sys", "user")


def test_gemini_client_logs_only_code_and_status_without_secrets(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Upstream APIError logs only HTTP code & status, never API keys or payloads."""
    from google import genai
    from google.genai import errors as genai_errors

    from app.ai.client import AIRateLimitError, AIServiceError, GeminiTaskClient

    secret_key = "SECRET_API_KEY_MUST_NOT_APPEAR_IN_LOGS"

    def _raise_404(*args: object, **kwargs: object) -> object:
        raise genai_errors.APIError(
            404,
            {"error": {"code": 404, "message": "model not found", "status": "NOT_FOUND"}},
        )

    class _FakeGenAIClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.models = type("_Models", (), {"generate_content": staticmethod(_raise_404)})()

    monkeypatch.setattr(genai, "Client", _FakeGenAIClient)

    client = GeminiTaskClient(api_key=secret_key, model="gemini-3.8-flash")
    with caplog.at_level("WARNING"):
        with pytest.raises(AIServiceError):
            client.generate_task_json("sys", "user")

    assert "code=404" in caplog.text
    assert "status=NOT_FOUND" in caplog.text
    assert secret_key not in caplog.text

    caplog.clear()

    def _raise_429(*args: object, **kwargs: object) -> object:
        raise genai_errors.APIError(
            429,
            {"error": {"code": 429, "message": "quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
        )

    class _FakeRateLimitClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.models = type("_Models", (), {"generate_content": staticmethod(_raise_429)})()

    monkeypatch.setattr(genai, "Client", _FakeRateLimitClient)

    with caplog.at_level("WARNING"):
        with pytest.raises(AIRateLimitError):
            client.generate_task_json("sys", "user")

    assert "code=429" in caplog.text
    assert "status=RESOURCE_EXHAUSTED" in caplog.text
    assert secret_key not in caplog.text


def test_gemini_client_uses_low_thinking_level_and_retry_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Client must configure LOW thinking level, max_output_tokens=512, and bounded retries."""
    from google import genai
    from google.genai import types

    from app.ai.client import GeminiTaskClient

    captured: dict[str, object] = {}

    class _FakeGenAIClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            captured["http_options"] = kwargs.get("http_options")
            self.models = self

        def generate_content(
            self,
            *,
            model: str,
            contents: str,
            config: types.GenerateContentConfig,
        ) -> object:
            captured["model"] = model
            captured["contents"] = contents
            captured["config"] = config
            return type(
                "_Response",
                (),
                {"text": '{"title": "Test Task", "estimated_duration_minutes": 45}'},
            )()

    monkeypatch.setattr(genai, "Client", _FakeGenAIClient)

    client = GeminiTaskClient(
        api_key="test-key-value",
        model="gemini-3.8-flash",
        timeout_seconds=15.0,
    )
    result = client.generate_task_json("sys instruction", "user prompt")
    assert '"title": "Test Task"' in result

    http_options = captured["http_options"]
    assert isinstance(http_options, types.HttpOptions)
    assert http_options.timeout == 15000
    assert http_options.retry_options is not None
    assert http_options.retry_options.attempts == 2
    assert http_options.retry_options.initial_delay == 0.5
    assert http_options.retry_options.max_delay == 2.0
    assert http_options.retry_options.exp_base == 2.0
    assert http_options.retry_options.http_status_codes == [503, 504]

    config = captured["config"]
    assert isinstance(config, types.GenerateContentConfig)
    assert config.max_output_tokens == 512
    assert config.thinking_config is not None
    assert config.thinking_config.thinking_level == types.ThinkingLevel.LOW
    assert config.response_mime_type == "application/json"
