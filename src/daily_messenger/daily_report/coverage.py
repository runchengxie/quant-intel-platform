"""Conservative reader coverage derived from existing structured observations."""

from collections.abc import Mapping, Sequence
from typing import Any

_PREFIXES = {
    "rates": "treasury.",
    "macro": "macro.",
    "quotes": "index.",
    "equities": "equity.",
    "cross_asset": "cross_asset.",
    "btc_spot": "cross_asset.bitcoin_spot.",
}


def _source_coverage(status: Mapping[str, Any], count: int) -> str:
    quality = status.get("quality")
    if status.get("reason") == "holiday_reference":
        return "reference" if count else "unknown"
    if quality in {"ok", "reviewed"}:
        return "available" if count else "unknown"
    if quality in {"degraded", "lagged"}:
        return "partial" if count else "unavailable"
    return "unknown" if status else "not_provided"


def us_coverage(
    statuses: Mapping[str, Any], evidence: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Availability is not market quietness or a comprehensive news search."""
    result = []
    for scope, prefix in _PREFIXES.items():
        count = sum(str(row.get("id", "")).startswith(prefix) for row in evidence)
        status = statuses.get(scope, {})
        result.append(
            {"scope": scope, "status": _source_coverage(status, count), "evidence_count": count}
        )
    research = statuses.get("research", {})
    count = sum(row.get("quality") == "reviewed" and "event_type" in row for row in evidence)
    news_status = (
        "partial"
        if count
        else "unavailable"
        if research.get("quality") == "degraded" and research.get("reason") != "not_connected"
        else "not_provided"
    )
    result.append({"scope": "research", "status": news_status, "evidence_count": count})
    result.append({"scope": "extended_hours", "status": "not_provided", "evidence_count": 0})
    return result


def _asia_status(row: Mapping[str, Any], *, cn_observed: bool) -> tuple[str, int]:
    status = row.get("status")
    observed = row.get("close") is not None or cn_observed
    if status == "open":
        return ("available", 1) if observed else ("unknown", 0)
    return {"closed": ("closed", 0), "pending": ("pending", 0), "missing": ("unavailable", 0)}.get(
        status, ("unknown", 0)
    )


def asia_coverage(
    payload: Mapping[str, Any], *, cn_observed: bool = False, news_count: int | None = None
) -> list[dict[str, Any]]:
    """Use validated Asian session states; a calendar open is not a close observation."""
    result = []
    markets = payload.get("markets", {})
    for market in ("CN", "HK", "JP", "KR"):
        if market not in markets:
            continue
        status, count = _asia_status(markets[market], cn_observed=cn_observed and market == "CN")
        result.append({"scope": f"asia_{market}", "status": status, "evidence_count": count})
    result.append(
        {
            "scope": "asia_news",
            "status": "partial" if news_count else "not_provided",
            "evidence_count": news_count or 0,
        }
    )
    return result
