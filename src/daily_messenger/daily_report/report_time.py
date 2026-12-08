"""Versioned business windows, separate from retrieval and publication times."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .equity_calendar import (
    expected_observation_date,
    previous_session_date,
    session_close,
    session_metadata,
)

SHANGHAI = ZoneInfo("Asia/Shanghai")
NEW_YORK = ZoneInfo("America/New_York")


def edition_window(
    report_date: date,
    edition: str,
    *,
    delivery_policy: str | None = None,
    delivery_target_at: str | None = None,
    delivery_deadline_at: str | None = None,
) -> dict[str, str]:
    """Select a fixed (start, cutoff] publication window; never use retry time."""
    if edition not in {"morning", "evening"}:
        raise ValueError("unsupported report edition")
    cutoff = datetime.combine(report_date, time(6 if edition == "morning" else 18), SHANGHAI)
    window = {
        "schema_version": "report_time.v1",
        "edition_date": report_date.isoformat(),
        "edition": edition,
        "timezone": "Asia/Shanghai",
        "news_window_start_at": (cutoff - timedelta(hours=12)).isoformat(),
        "news_cutoff_at": cutoff.isoformat(),
        "scheduled_delivery_at": (cutoff + timedelta(hours=1)).isoformat(),
    }

    if all(value is None for value in (delivery_policy, delivery_target_at, delivery_deadline_at)):
        return window
    return _complete_first(window, delivery_policy, delivery_target_at, delivery_deadline_at)


def _delivery_stamp(value: str | None) -> datetime:
    if not isinstance(value, str):
        raise ValueError("complete-first requires explicit delivery timestamps")
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None or stamp.utcoffset() is None or stamp.microsecond:
        raise ValueError("complete-first delivery requires aware whole-second timestamps")
    return stamp.astimezone(SHANGHAI)


def _complete_first(window, policy, target_at, deadline_at):
    from .cross_asset import COMPLETED_AFTER

    if policy != "complete-first.v1" or window["edition"] != "morning":
        raise ValueError("unsupported complete-first edition or delivery policy")
    cutoff = datetime.fromisoformat(window["news_cutoff_at"])
    # Commodity report date follows the cutoff, independently of NYSE holidays/weekends.
    report_date = cutoff.astimezone(NEW_YORK).date()
    ready = datetime.combine(report_date, max(COMPLETED_AFTER.values()), NEW_YORK).astimezone(
        SHANGHAI
    )
    target, deadline = _delivery_stamp(target_at), _delivery_stamp(deadline_at)
    if (
        target.date().isoformat() != window["edition_date"]
        or deadline.date().isoformat() != window["edition_date"]
        or not ready <= target <= deadline
        or not cutoff < target
    ):
        raise ValueError("complete-first delivery timestamps violate edition or readiness bounds")
    return window | {
        "schema_version": "report_time.v2",
        "delivery_policy": policy,
        "scheduled_delivery_at": target.isoformat(timespec="seconds"),
        "delivery_deadline_at": deadline.isoformat(timespec="seconds"),
        "data_ready_not_before": ready.isoformat(timespec="seconds"),
    }


def configured_window(config: Mapping[str, Any]) -> dict[str, str] | None:
    options = {
        name: config.get(name)
        for name in ("delivery_policy", "delivery_target_at", "delivery_deadline_at")
    }
    if not config.get("edition_date"):
        if any(value is not None for value in options.values()):
            raise ValueError("delivery policy requires an explicit morning edition date")
        return None
    return with_us_session(
        edition_window(date.fromisoformat(config["edition_date"]), "morning", **options)
    )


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
        options = {}
        if value.get("schema_version") == "report_time.v2":
            options = {
                "delivery_policy": value["delivery_policy"],
                "delivery_target_at": value["scheduled_delivery_at"],
                "delivery_deadline_at": value["delivery_deadline_at"],
            }
        expected = edition_window(
            date.fromisoformat(value["edition_date"]), value["edition"], **options
        )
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
