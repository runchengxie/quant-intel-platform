"""Fill missing evening index pairs from a single dated operational receipt."""

import hashlib
from datetime import datetime
from pathlib import Path

import exchange_calendars as xcals

from .asia_session import MARKETS, _day, _observation
from .cross_market_index_receipt import _read, _time, _validate_receipt, _verified_closes

_INVALID = (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError)


def _backup_row(key: str, receipt: dict, path: Path, primary: dict) -> dict:
    calendar, symbol, _ = MARKETS[key]
    code = symbol.removeprefix("^")
    source = receipt["sources"][code]
    day = _day(receipt["requested_date"])
    target, preceding, close, previous = _verified_closes(code, source, receipt, path)
    if target != day.date() or _time(source["request_started_utc"]) < xcals.get_calendar(
        calendar
    ).session_close(day):
        raise ValueError("index capture outside the completed session")
    backup_url = "https://tushare.pro/document/2?doc_id=211"
    mixed = close is None
    if mixed:
        close = primary["session_close"]
    quote = {"date": receipt["requested_date"], "close": close, "previous_close": previous}
    row = _observation(key, day, quote)
    if mixed:
        row["previous_source_url"] = backup_url
    else:
        row["source_url"] = backup_url
    identity = f"{row['evidence_id']}:{row['source_url']}:{source['sha256']}"
    digest = hashlib.sha256(identity.encode()).hexdigest()
    row.update(
        previous_session=preceding.isoformat(),
        previous_close=previous,
        retrieved_at=primary["retrieved_at"] if mixed else source["request_completed_utc"],
        previous_retrieved_at=source["request_completed_utc"],
        source_sha256=source["sha256"],
        evidence_id=f"asia.close.{digest}",
    )
    return row


def recover_evening(payload: dict, path: Path, primary: dict | None = None) -> None:
    """Keep primary observations and diagnostics intact on any backup failure."""
    try:
        raw = _read(path, path.parent, 1_000_000)
        receipt = _validate_receipt(
            raw, payload["date"], datetime.fromisoformat(payload["generated_at"])
        )
        if receipt["status"] == "failed":
            return
    except _INVALID:
        return
    for key, (_, symbol, _) in MARKETS.items():
        if payload["markets"][key]["status"] != "missing":
            continue
        try:
            row = _backup_row(key, receipt, path, (primary or {}).get(key, {}))
        except _INVALID:
            continue
        payload["markets"][key] = row
        payload["errors"] = [e for e in payload["errors"] if not e.startswith(f"{symbol}:")]
