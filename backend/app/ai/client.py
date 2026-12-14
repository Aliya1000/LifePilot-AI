"""Isolated backend-only Google Gemini client for structured task extraction."""

import logging

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class AIConfigurationError(Exception):
    """Raised when GEMINI_API_KEY is missing or unconfigured."""


class AIRateLimitError(Exception):
    """Raised when Gemini API quota or rate limits are exceeded."""


class AIServiceError(Exception):
    """Raised when the upstream Gemini API call fails or times out."""


class GeminiTaskClient:
    """Backend-only wrapper around the official google-genai SDK."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = (api_key if api_key is not None else settings.gemini_api_key).strip()
        self._model = model or settings.gemini_model
        self._timeout_seconds = timeout_seconds or settings.gemini_timeout_seconds

    def generate_task_json(self, system_instruction: str, user_prompt: str) -> str:
        """Send a structured JSON extraction request to Gemini without exposing secrets."""
        if not self._api_key or self._api_key == "your_gemini_api_key_here":
            raise AIConfigurationError(
                "AI task extraction is not configured on the server."
            )

        timeout_ms = max(1000, int(self._timeout_seconds * 1000))
        retry_options = types.HttpRetryOptions(
            attempts=2,
            initial_delay=0.5,
            max_delay=2.0,
            exp_base=2.0,
            http_status_codes=[503, 504],
        )
        client = genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(
                timeout=timeout_ms,
                retry_options=retry_options,
            ),
        )

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.1,
            max_output_tokens=512,
            thinking_config=types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.LOW,
            ),
            response_mime_type="application/json",
            response_schema={
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING", "nullable": True},
                    "description": {"type": "STRING", "nullable": True},
                    "deadline": {"type": "STRING", "nullable": True},
                    "estimated_duration_minutes": {"type": "INTEGER", "nullable": True},
                    "priority": {
                        "type": "STRING",
                        "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
                        "nullable": True,
                    },
                    "splittable": {"type": "BOOLEAN", "nullable": True},
                    "confidence": {"type": "NUMBER", "nullable": True},
                    "extraction_notes": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"},
                    },
                },
                "required": ["title"],
            },
        )

        try:
            response = client.models.generate_content(
                model=self._model,
                contents=user_prompt,
                config=config,
            )
        except genai_errors.APIError as exc:
            error_code = getattr(exc, "code", None)
            error_status = getattr(exc, "status", None)
            logger.warning(
                "Gemini API error: code=%s status=%s",
                error_code,
                error_status,
            )
            if error_code == 429:
                raise AIRateLimitError(
                    "AI extraction rate limit reached. Please try again shortly."
                ) from exc
            raise AIServiceError(
                "AI task extraction service is temporarily unavailable."
            ) from exc
        except Exception as exc:
            logger.warning(
                "Gemini client communication failure: type=%s",
                type(exc).__name__,
            )
            raise AIServiceError(
                "Failed to communicate with the AI task extraction service."
            ) from exc

        text = getattr(response, "text", None)
        if not isinstance(text, str) or not text.strip():
            raise AIServiceError("AI service returned an empty response.")

        return text


def get_task_extraction_client() -> GeminiTaskClient:
    """FastAPI dependency returning the configured GeminiTaskClient."""
    return GeminiTaskClient()
