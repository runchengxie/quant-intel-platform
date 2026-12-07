"""Edition boundaries must remain stable across retries and exchange exceptions."""

from datetime import UTC, date, datetime

import pytest

from daily_messenger.daily_report.models import DailyReport
from daily_messenger.daily_report.serialization import content_digest


@pytest.mark.parametrize(
    ("edition", "start", "cutoff", "delivery"),
    [
        (
            "morning",
            "2026-12-06T18:00:00+08:00",
            "2026-12-07T06:00:00+08:00",
            "2026-12-07T07:00:00+08:00",
        ),
        (
            "evening",
            "2026-12-07T06:00:00+08:00",
            "2026-12-07T18:00:00+08:00",
            "2026-12-07T19:00:00+08:00",
        ),
    ],
)
def test_fixed_edition_windows(edition, start, cutoff, delivery):
    from daily_messenger.daily_report.report_time import edition_window

    result = edition_window(date(2026, 12, 7), edition)
    assert result["news_window_start_at"] == start
    assert result["news_cutoff_at"] == cutoff
    assert result["scheduled_delivery_at"] == delivery


@pytest.mark.parametrize(
    ("day", "trade_date", "opening", "closing"),
    [
        ("2026-12-08", "2026-12-07", "2026-12-07T09:30:00-05:00", "2026-12-07T16:00:00-05:00"),
        ("2026-07-08", "2026-07-07", "2026-07-07T09:30:00-04:00", "2026-07-07T16:00:00-04:00"),
        ("2026-11-28", "2026-11-27", "2026-11-27T09:30:00-05:00", "2026-11-27T13:00:00-05:00"),
        ("2026-11-27", "2026-11-25", "2026-11-25T09:30:00-05:00", "2026-11-25T16:00:00-05:00"),
        ("2026-11-02", "2026-10-30", "2026-10-30T09:30:00-04:00", "2026-10-30T16:00:00-04:00"),
    ],
)
def test_actual_completed_us_session(day, trade_date, opening, closing):
    from daily_messenger.daily_report.report_time import edition_window, with_us_session

    result = with_us_session(edition_window(date.fromisoformat(day), "morning"))
    assert result["us_trade_date"] == trade_date
    assert result["us_regular_open_at"] == opening
    assert result["us_regular_close_at"] == closing
    assert result["us_market_data_scope"] == "official_close"
    assert result["us_extended_hours_coverage"] == "unverified"
    assert "session_end_at" not in result


def test_evening_references_completed_session_not_todays_future_close():
    from daily_messenger.daily_report.report_time import edition_window, with_us_session

    contract = with_us_session(edition_window(date(2026, 12, 8), "evening"))
    assert contract["us_trade_date"] == "2026-12-07"


@pytest.mark.parametrize(
    "mutation",
    [
        {"news_cutoff_at": "2026-12-07T06:00:00"},
        {"news_cutoff_at": "2026-12-07T07:00:00+08:00"},
        {"edition": "weekly"},
        {"edition_date": "2026-12-08"},
        {"schema_version": "report_time.v99"},
        {"published_at": "2026-12-07T07:00:00+08:00"},
        {"us_trade_date": "2026-12-07"},
    ],
)
def test_contract_rejects_inconsistent_or_guessed_metadata(mutation):
    from daily_messenger.daily_report.report_time import edition_window, validate_time_contract

    with pytest.raises(ValueError):
        validate_time_contract(edition_window(date(2026, 12, 7), "morning") | mutation)


def test_contract_is_hashed_and_round_tripped_without_changing_legacy_bytes():
    from daily_messenger.daily_report.report_time import edition_window

    report = DailyReport(
        "1.0",
        datetime(2026, 12, 7, tzinfo=UTC),
        datetime(2026, 12, 7, tzinfo=UTC),
        "daily-2026-12-06",
    )
    old = report.to_dict()
    assert "time_contract" not in old
    payload = old | {"time_contract": edition_window(date(2026, 12, 7), "morning")}
    restored = DailyReport.from_dict(payload)
    assert restored.to_dict()["time_contract"] == payload["time_contract"]
    assert content_digest(restored.to_dict()) != content_digest(old)


def test_window_membership_does_not_mislabel_background_or_boundary_evidence():
    from daily_messenger.daily_report.report_time import edition_window, news_window_role

    contract = edition_window(date(2026, 12, 7), "morning")
    assert news_window_role(contract, "2026-12-06T18:00:00+08:00") == "background"
    assert news_window_role(contract, "2026-12-07T06:00:00+08:00") == "incremental"
    assert news_window_role(contract, None) == "background"
    with pytest.raises(ValueError, match="cutoff"):
        news_window_role(contract, "2026-12-07T06:00:01+08:00")


def test_pipeline_attaches_explicit_edition_and_renders_same_contract(tmp_path):
    from daily_messenger.daily_report.pipeline import run_daily_report
    from daily_messenger.daily_report.render import render_markdown

    report = run_daily_report(
        datetime(2026, 12, 7, 22, tzinfo=UTC),
        tmp_path,
        provider_config={"mode": "fixture", "edition_date": "2026-12-08"},
    )
    assert report.time_contract["us_trade_date"] == "2026-12-07"
    text = render_markdown(report, locale="en-US")
    assert "2026-12-08T06:00:00+08:00" in text
    assert "2026-12-08T07:00:00+08:00" in text
    assert "official close" in text


def test_public_projection_preserves_and_validates_time_contract():
    from daily_messenger.daily_report.report_time import edition_window, with_us_session
    from market_intel_publication.us_daily_contract import _public_payload

    payload = {
        "schema_version": "1.0",
        "run_id": "daily-2026-12-07",
        "as_of": "2026-12-08T06:10:00+08:00",
        "generated_at": "2026-12-08T06:10:00+08:00",
        "facts": [],
        "claims": [],
        "time_contract": with_us_session(edition_window(date(2026, 12, 8), "morning")),
    }
    result = _public_payload(payload, {"report_sha256": "a" * 64})
    assert result["time_contract"] == payload["time_contract"]
    payload["time_contract"]["news_cutoff_at"] = "2026-12-08T07:00:00+08:00"
    with pytest.raises(ValueError):
        _public_payload(payload, {"report_sha256": "a" * 64})


def test_morning_cli_freezes_date_across_new_york_midnight(monkeypatch, tmp_path):
    import argparse
    import logging

    from daily_messenger import cli

    seen = {}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 7, 8, 5, 15, tzinfo=UTC).astimezone(tz)

    def generate(cutoff, output, *, provider_config):
        seen.update(cutoff=cutoff, config=provider_config)
        return DailyReport("1.0", cutoff, cutoff, "daily-2026-07-07")

    monkeypatch.setattr(cli, "datetime", Clock)
    monkeypatch.setattr("daily_messenger.daily_report.pipeline.run_daily_report", generate)
    args = argparse.Namespace(
        date="2026-07-07",
        out=str(tmp_path),
        backfill=False,
        reviewed_draft=None,
        reviewed_decisions=None,
        edition_date="2026-07-08",
    )
    assert cli._dispatch_daily_report(args, logging.getLogger(__name__)) == 0
    assert seen["cutoff"].isoformat() == "2026-07-08T06:00:00+08:00"
    assert seen["config"]["edition_date"] == "2026-07-08"


def test_window_cli_is_offline_and_does_not_load_runtime_secrets(monkeypatch, capsys):
    import json

    from daily_messenger import cli

    monkeypatch.setattr(
        cli,
        "_load_runtime_env_files",
        lambda: pytest.fail("window calculation loaded runtime configuration"),
    )
    assert cli.main(["report-window", "--edition-date", "2026-07-08", "--edition", "morning"]) == 0
    window = json.loads(capsys.readouterr().out)
    assert window["news_cutoff_at"] == "2026-07-08T06:00:00+08:00"


@pytest.mark.parametrize(
    "now,requested",
    [
        ("2026-12-07T05:59:59+08:00", None),
        ("2026-12-08T07:00:00+08:00", None),
        ("2026-12-07T07:00:00+08:00", "2026-12-07"),
    ],
)
def test_morning_invocation_cannot_change_date_or_see_future_cutoff(now, requested):
    from daily_messenger.daily_report.report_time import morning_cutoff

    with pytest.raises(ValueError):
        morning_cutoff("2026-12-07", datetime.fromisoformat(now), requested)


def test_news_validation_cannot_advance_a_fixed_editions_cutoff():
    from daily_messenger.daily_report.report_time import edition_window, with_us_session
    from market_intel_publication.us_news_contract import validate_news_payload

    payload = {
        "run_id": "daily-2026-12-07",
        "as_of": "2026-12-08T06:10:00+08:00",
        "generated_at": "2026-12-08T06:10:00+08:00",
        "facts": [],
        "claims": [],
        "events": [],
        "time_contract": with_us_session(edition_window(date(2026, 12, 8), "morning")),
    }
    payload["time_contract"]["news_cutoff_at"] = "2026-12-08T07:00:00+08:00"
    with pytest.raises(ValueError):
        validate_news_payload(payload)


def test_asia_markdown_uses_the_same_versioned_window():
    from a_share_daily.public_report_refresh import public_markdown
    from daily_messenger.daily_report.report_time import edition_window

    text = public_markdown(
        "# 2026-12-07\n\n已核实行情。",
        "2026-12-07",
        "evening",
        "scheduled",
        time_contract=edition_window(date(2026, 12, 7), "evening"),
    )
    assert "2026-12-07T18:00:00+08:00" in text
    assert "2026-12-07T19:00:00+08:00" in text


def test_date_only_publication_interval_is_checked_against_fixed_cutoff():
    from daily_messenger.daily_report.report_time import edition_window, with_us_session
    from market_intel_publication.us_news_contract import validate_news_payload

    payload = {
        "run_id": "daily-2026-12-07",
        "as_of": "2026-12-08T09:00:00+08:00",
        "generated_at": "2026-12-08T09:00:00+08:00",
        "facts": [],
        "claims": [],
        "events": [
            {
                "id": "e",
                "event_type": "web_macro_event",
                "publication_precision": "date",
                "source_date": "2026-12-07",
                "source_timezone": "UTC",
                "source_time": None,
                "time_role": "publication",
                "usage": "background",
            }
        ],
        "time_contract": with_us_session(edition_window(date(2026, 12, 8), "morning")),
    }
    with pytest.raises(ValueError, match="cutoff"):
        validate_news_payload(payload)


def test_old_news_shows_original_time_and_background_label():
    from daily_messenger.daily_report.models import MarketEvent, ReportSection, ResearchClaim
    from daily_messenger.daily_report.render import render_markdown
    from daily_messenger.daily_report.report_time import edition_window

    event = MarketEvent(
        "old",
        "web_macro_event",
        "Old release",
        "Reviewed background",
        None,
        None,
        None,
        "example.org",
        "https://example.org/release",
        datetime(2026, 12, 7, 9, tzinfo=UTC),
        "reviewed",
    )
    report = DailyReport(
        "1.1",
        datetime(2026, 12, 7, 22, tzinfo=UTC),
        datetime(2026, 12, 7, 22, tzinfo=UTC),
        "daily-2026-12-07",
        events=(event,),
        claims=(
            ResearchClaim(
                "Reviewed background", ("old",), ("https://example.org/release",), "confirmed"
            ),
        ),
        sections=(ReportSection("macro", "Macro", claims=("old",)),),
        time_contract=edition_window(date(2026, 12, 8), "morning"),
    )
    text = render_markdown(report, locale="en-US")
    assert "Background / catch-up" in text
    assert "2026-12-07T09:00:00+00:00" in text
