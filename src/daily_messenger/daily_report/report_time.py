"""Versioned business windows, separate from retrieval and publication times."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .equity_calendar import (
    expected_observation_date,
    previous_session_date,
    session_close,
    session_metadata,
)

SHANGHAI = ZoneInfo("Asia/Shanghai")
NEW_YORK = ZoneInfo("America/New_York")


def edition_window(report_date: date, edition: str) -> dict[str, str]:
    """Select a fixed (start, cutoff] publication window; never use retry time."""
    if edition not in {"morning", "evening"}:
        raise ValueError("unsupported report edition")
    cutoff = datetime.combine(report_date, time(6 if edition == "morning" else 18), SHANGHAI)
    return {
        "schema_version": "report_time.v1",
        "edition_date": report_date.isoformat(),
        "edition": edition,
        "timezone": "Asia/Shanghai",
        "news_window_start_at": (cutoff - timedelta(hours=12)).isoformat(),
        "news_cutoff_at": cutoff.isoformat(),
        "scheduled_delivery_at": (cutoff + timedelta(hours=1)).isoformat(),
    }


def with_us_session(window: dict[str, str]) -> dict[str, str]:
    """Describe the latest completed official session, without asserting 23/5 coverage."""
    cutoff = datetime.fromisoformat(window["news_cutoff_at"])
    day = expected_observation_date(cutoff.astimezone(NEW_YORK).date())
    if session_close(day) > cutoff:
        day = previous_session_date(day)
    close = session_close(day).astimezone(NEW_YORK)
    return window | {
        "us_trade_date": day.isoformat(),
        "us_regular_open_at": close.replace(hour=9, minute=30).isoformat(),
        "us_regular_close_at": close.isoformat(),
        "us_calendar_version": session_metadata(day)["calendar_version"],
        "us_market_data_scope": "official_close",
        "us_extended_hours_coverage": "unverified",
    }


def validate_time_contract(value: object) -> dict[str, str]:
    """Reject unknown fields and metadata inconsistent with its pinned rules."""
    if not isinstance(value, dict) or not all(isinstance(v, str) for v in value.values()):
        raise ValueError("invalid report time contract")
    try:
        expected = edition_window(date.fromisoformat(value["edition_date"]), value["edition"])
        if any(key.startswith("us_") for key in value):
            expected = with_us_session(expected)
    except (KeyError, TypeError) as exc:
        raise ValueError("invalid report time contract identity") from exc
    if value != expected:
        raise ValueError("inconsistent report time contract")
    return dict(expected)


def news_window_role(window: dict[str, str], published_at: str | None) -> str:
    """Older/uncertain evidence is background, not a new publication in this edition."""
    if published_at is None:
        return "background"
    published = datetime.fromisoformat(published_at)
    if published.tzinfo is None or published.utcoffset() is None:
        raise ValueError("publication requires timezone")
    if published > datetime.fromisoformat(window["news_cutoff_at"]):
        raise ValueError("source after news cutoff")
    return (
        "incremental"
        if published > datetime.fromisoformat(window["news_window_start_at"])
        else "background"
    )


def morning_cutoff(edition_date: str, now: datetime, requested_date: str | None) -> datetime:
    """Bind a generation invocation to a local edition, including midnight retries."""
    window = edition_window(date.fromisoformat(edition_date), "morning")
    cutoff = datetime.fromisoformat(window["news_cutoff_at"])
    if now.tzinfo is None or now < cutoff:
        raise ValueError("morning generation precedes news cutoff")
    if requested_date and requested_date != cutoff.astimezone(NEW_YORK).date().isoformat():
        raise ValueError("edition and report dates disagree")
    if now.astimezone(SHANGHAI).date().isoformat() != edition_date:
        raise ValueError("edition is not today's scheduled report")
    return cutoff


def validate_us_report_time(payload: dict) -> dict[str, str] | None:
    """Validate temporal claims at raw and public report boundaries."""
    if "time_contract" not in payload:
        return None
    window = validate_time_contract(payload["time_contract"])
    cutoff = datetime.fromisoformat(window["news_cutoff_at"])
    if (
        window["edition"] != "morning"
        or "us_trade_date" not in window
        or payload.get("run_id") != f"daily-{cutoff.astimezone(NEW_YORK).date().isoformat()}"
    ):
        raise ValueError("US report edition identity mismatch")
    generated = datetime.fromisoformat(payload["generated_at"])
    if generated.tzinfo is None or generated < cutoff:
        raise ValueError("generation precedes news cutoff")
    revision = payload.get("quality_summary", {}).get("news_revision")
    if revision and datetime.fromisoformat(revision["news_cutoff"]) != cutoff:
        raise ValueError("news revision changed edition cutoff")
    for event in payload.get("events", []):
        news_window_role(window, event.get("source_time"))
    return window
