from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from daily_messenger.etl.fetchers import quotes


def _read(monkeypatch, symbol, hours, /, **meta):
    timestamps = [
        int(datetime(2025, 12, day, hour, tzinfo=ZoneInfo("America/New_York")).timestamp())
        for day, hour in [(11, 0), *[(12, h) for h in hours]]
    ]
    data = {
        "meta": {
            "symbol": symbol,
            "regularMarketTime": timestamps[-1],
            "exchangeTimezoneName": "America/New_York",
            "instrumentType": "FUTURE",
            "dataGranularity": "1d",
            **meta,
        },
        "timestamp": timestamps,
        "indicators": {"quote": [{"close": [100, 102, 88, 80][: len(timestamps)]}]},
    }
    monkeypatch.setattr(quotes, "_fetch_yahoo_chart", lambda _: data)
    return quotes.fetch_yahoo_daily_snapshot(
        symbol, target_date=date(2025, 12, 12), completed_after=time(18, 15)
    )


@pytest.mark.parametrize("symbol", ["BZG26.NYM", "GCG26.CMX", "SIH26.CMX"])
def test_session_close_excludes_trailing_live_update(monkeypatch, symbol):
    snapshot = _read(monkeypatch, symbol, [0, 21])
    assert (snapshot.close, snapshot.change_pct) == (102, 2)


@pytest.mark.parametrize(
    "hours,meta",
    [
        ([0, 0], {}),
        ([0, 17], {}),
        ([0, 20, 21], {}),
        ([21], {}),
        ([0, 21], {"symbol": "OTHER"}),
        ([0, 21], {"dataGranularity": "1h"}),
        ([0, 21], {"instrumentType": "EQUITY"}),
        ([0, 21], {"regularMarketTime": 0}),
        ([1, 21], {}),
    ],
)
def test_do_not_guess_missing_or_ambiguous_close(monkeypatch, hours, meta):
    with pytest.raises(RuntimeError):
        _read(monkeypatch, "GCG26.CMX", hours, **meta)


def test_no_general_duplicate_exception(monkeypatch):
    with pytest.raises(RuntimeError):
        _read(monkeypatch, "GC=F", [0, 21])
