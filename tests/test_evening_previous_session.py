"""Evening validation must use the immediately preceding exchange session."""

import json
from pathlib import Path

import pandas as pd
import pytest

from a_share_daily.review import load_previous_market_temperature


@pytest.fixture
def archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("DATA_PLATFORM_ROOT", str(tmp_path))
    monkeypatch.delenv("A_SHARE_EVENING_ARCHIVE_DIR", raising=False)
    calendar = tmp_path / "assets/tushare/a_share/trade_cal"
    calendar.mkdir(parents=True)
    pd.DataFrame(
        {
            "cal_date": pd.date_range("2026-09-24", "2026-10-09").strftime("%Y%m%d"),
            "exchange": "SSE",
            "is_open": [1, 1, 0, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 1, 1],
        }
    ).to_parquet(calendar / "a_share_trade_cal_latest.parquet")
    history = tmp_path / "reports/market-intel/a_share_daily/history"
    history.mkdir(parents=True)
    for day in ("20260929", "20260930", "20261009"):
        record = {"trade_date": day, "validation_conditions": [{"origin_trade_date": day}]}
        (history / f"evening_review_{day}.json").write_text(
            json.dumps({"trade_date": day, "market_temperature": record})
        )
    return history


def test_calendar_selects_exact_session_across_holiday(archive: Path) -> None:
    result = load_previous_market_temperature("20261008")
    assert result and result["trade_date"] == "20260930"
    assert load_previous_market_temperature("20261007") is None
    assert load_previous_market_temperature("20261009") is None


@pytest.mark.parametrize(
    "fault", ["missing", "invalid", "report", "temperature", "condition", "bad_list"]
)
def test_bad_session_never_falls_back_to_older_report(
    archive: Path, fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("A_SHARE_EVENING_ARCHIVE_DIR", str(archive))
    path = archive / "evening_review_20260930.json"
    data = json.loads(path.read_text())
    temperature = data["market_temperature"]
    if fault == "missing":
        path.unlink()
    elif fault == "invalid":
        path.write_text("{")
    else:
        if fault == "report":
            data["trade_date"] = "20260929"
        elif fault == "temperature":
            temperature["trade_date"] = "20260929"
        elif fault == "condition":
            temperature["validation_conditions"][0]["origin_trade_date"] = "20260929"
        else:
            temperature["validation_conditions"] = [None]
        path.write_text(json.dumps(data))
    assert load_previous_market_temperature("20261008") is None


def test_missing_calendar_omits_validation(archive: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("A_SHARE_EVENING_ARCHIVE_DIR", str(archive))
    monkeypatch.setenv("DATA_PLATFORM_ROOT", str(archive))
    assert load_previous_market_temperature("20261008") is None
