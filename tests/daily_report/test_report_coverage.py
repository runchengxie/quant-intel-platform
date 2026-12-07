from daily_messenger.daily_report.coverage import asia_coverage, us_coverage


def test_failed_news_is_not_quiet_and_reviewed_news_is_not_comprehensive():
    failed = us_coverage({"research": {"quality": "degraded", "reason": "provider_error"}}, [])
    assert next(row for row in failed if row["scope"] == "research")["status"] == "unavailable"
    reviewed = us_coverage(
        {"research": {"quality": "reviewed"}},
        [{"id": "reviewed.1", "quality": "reviewed", "event_type": "web_event"}],
    )
    assert next(row for row in reviewed if row["scope"] == "research") == {
        "scope": "research",
        "status": "partial",
        "evidence_count": 1,
    }


def test_absent_news_and_fixture_metadata_never_become_healthy():
    rows = us_coverage({"quotes": {"quality": "fixture"}}, [])
    assert next(row for row in rows if row["scope"] == "research")["status"] == "not_provided"
    assert next(row for row in rows if row["scope"] == "quotes")["status"] == "unknown"
    assert next(row for row in rows if row["scope"] == "extended_hours")["status"] == "not_provided"


def test_holiday_reference_and_partial_price_coverage_are_distinct():
    rows = us_coverage(
        {
            "quotes": {"quality": "lagged", "reason": "holiday_reference"},
            "equities": {"quality": "degraded"},
        },
        [{"id": "index.spx.close"}, {"id": "equity.NVDA.close"}],
    )
    assert next(row for row in rows if row["scope"] == "quotes")["status"] == "reference"
    assert next(row for row in rows if row["scope"] == "equities")["status"] == "partial"


def test_claimed_healthy_source_without_evidence_is_unknown():
    rows = us_coverage({"quotes": {"quality": "ok"}}, [])
    assert next(row for row in rows if row["scope"] == "quotes")["status"] == "unknown"


def test_asia_closed_pending_missing_and_observed_are_not_conflated():
    rows = asia_coverage(
        {
            "markets": {
                "CN": {"status": "closed"},
                "HK": {"status": "open", "close": 1},
                "JP": {"status": "pending"},
                "KR": {"status": "missing"},
            }
        },
        cn_observed=False,
    )
    assert {row["scope"]: row["status"] for row in rows} == {
        "asia_CN": "closed",
        "asia_HK": "available",
        "asia_JP": "pending",
        "asia_KR": "unavailable",
        "asia_news": "not_provided",
    }


def test_a_share_open_calendar_does_not_establish_an_observed_close():
    row = asia_coverage({"markets": {"CN": {"status": "open"}}}, cn_observed=False)[0]
    assert row == {"scope": "asia_CN", "status": "unknown", "evidence_count": 0}
    row = asia_coverage({"markets": {"CN": {"status": "open"}}}, cn_observed=True)[0]
    assert row["status"] == "available"
