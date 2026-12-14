"""Worldwide IANA timezone validation helpers."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def validate_iana_timezone(tz_name: str) -> str:
    """Validate an IANA timezone name (e.g., 'UTC', 'America/New_York', 'Asia/Kolkata')."""
    cleaned = tz_name.strip()
    if not cleaned:
        return "UTC"
    try:
        ZoneInfo(cleaned)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unsupported IANA timezone: '{cleaned}'") from exc
    return cleaned
