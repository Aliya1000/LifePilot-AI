"""Prompt templates for natural-language task understanding via Gemini."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.core.timezone import validate_iana_timezone

TASK_EXTRACTION_SYSTEM_INSTRUCTION = """You are LifePilot AI's task understanding assistant.
Your ONLY job is to extract structured task details from a user's natural-language text.

Strict rules:
1. Do NOT invent calendar start/end times or schedule the task.
2. Only extract information supported by the user's text and the provided local reference time.
3. If duration is NOT mentioned in the text, return null for estimated_duration_minutes (do not guess).
4. If deadline is NOT mentioned, return null for deadline.
5. If priority is NOT mentioned, return null for priority.
6. Return valid JSON matching the requested schema with:
   - title: concise actionable task title (max 200 chars)
   - description: optional extra context or null
   - deadline: ISO-8601 datetime string with timezone offset (e.g. 2026-12-18T17:00:00+05:30) or null
   - estimated_duration_minutes: integer minutes if mentioned, else null
   - priority: one of LOW, MEDIUM, HIGH, CRITICAL, or null
   - splittable: boolean (true unless the task clearly requires one continuous block like an exam or meeting)
   - confidence: number between 0.0 and 1.0
   - extraction_notes: short list of ambiguities if any
"""


def build_task_extraction_prompt(
    raw_input: str,
    user_timezone: str,
    now_utc: datetime | None = None,
) -> str:
    """Build a prompt anchored to server UTC time converted into the user's IANA timezone."""
    safe_tz = validate_iana_timezone(user_timezone)
    utc_now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    local_now = utc_now.astimezone(ZoneInfo(safe_tz))

    return (
        f"Reference current local date/time: {local_now.isoformat()} "
        f"({local_now.strftime('%A')}, IANA timezone: {safe_tz})\n"
        f"User task input: {raw_input}\n\n"
        "Extract the structured task JSON."
    )
