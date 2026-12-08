"""Complete-first delivery changes delivery metadata, never news or quote eligibility."""

import json
from datetime import UTC, date, datetime

import pytest

from daily_messenger.daily_report.report_time import (
    edition_window,
    validate_time_contract,
    with_us_session,
)


def options(day, target="07:45:00", deadline="08:00:00"):
    return {
        "delivery_policy": "complete-first.v1",
        "delivery_target_at": f"{day}T{target}+08:00",
        "delivery_deadline_at": f"{day}T{deadline}+08:00",
    }


@pytest.mark.parametrize(
    "day,ready,trade",
    [
        ("2026-12-08", "07:15:00", "2026-12-07"),
        ("2026-07-08", "06:15:00", "2026-07-07"),
        ("2026-11-02", "07:15:00", "2026-10-30"),
        ("2026-11-27", "07:15:00", "2026-11-25"),
    ],
)
def test_ready_gate_uses_cutoff_ny_date_even_when_equity_session_differs(day, ready, trade):
    window = edition_window(date.fromisoformat(day), "morning", **options(day))
    assert window["schema_version"] == "report_time.v2"
    assert window["data_ready_not_before"] == f"{day}T{ready}+08:00"
    assert window["scheduled_delivery_at"] == f"{day}T07:45:00+08:00"
    assert window["news_cutoff_at"] == f"{day}T06:00:00+08:00"
    assert with_us_session(window)["us_trade_date"] == trade
    assert validate_time_contract(with_us_session(window)) == with_us_session(window)


def test_legacy_v1_and_evening_are_unchanged():
    for edition, cutoff, target in [
        ("morning", "06:00:00", "07:00:00"),
        ("evening", "18:00:00", "19:00:00"),
    ]:
        window = edition_window(date(2026, 12, 8), edition)
        assert window["schema_version"] == "report_time.v1"
        assert window["news_cutoff_at"] == f"2026-12-08T{cutoff}+08:00"
        assert window["scheduled_delivery_at"] == f"2026-12-08T{target}+08:00"
        assert validate_time_contract(window) == window
        assert set(window) == {
            "schema_version",
            "edition_date",
            "edition",
            "timezone",
            "news_window_start_at",
            "news_cutoff_at",
            "scheduled_delivery_at",
        }


@pytest.mark.parametrize(
    "mutation",
    [
        {"schema_version": "report_time.v99"},
        {"data_ready_not_before": "2026-12-08T06:15:00+08:00"},
        {"scheduled_delivery_at": "2026-12-08T07:00:00+08:00"},
        {"delivery_deadline_at": "2026-12-08T07:44:00+08:00"},
        {"delivery_policy": "best-effort"},
        {"unexpected": "x"},
        {"us_trade_date": "2026-12-07"},
        {"news_cutoff_at": "2026-12-08T07:00:00+08:00"},
    ],
)
def test_v2_identity_rejects_relaxed_guessed_or_partial_metadata(mutation):
    window = edition_window(date(2026, 12, 8), "morning", **options("2026-12-08"))
    with pytest.raises(ValueError):
        validate_time_contract(window | mutation)


@pytest.mark.parametrize(
    "missing", ["delivery_policy", "delivery_deadline_at", "data_ready_not_before"]
)
def test_v2_required_fields_cannot_be_omitted(missing):
    window = edition_window(date(2026, 12, 8), "morning", **options("2026-12-08"))
    del window[missing]
    with pytest.raises(ValueError):
        validate_time_contract(window)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"delivery_policy": "complete-first.v1"},
        options("2026-12-09"),
        options("2026-12-08", "07:14:59"),
        options("2026-12-08", "08:00:01"),
        options("2026-12-08") | {"delivery_target_at": "2026-12-08T07:45:00"},
        options("2026-12-08") | {"delivery_target_at": "2026-12-08T07:45:00.5+08:00"},
    ],
)
def test_builder_rejects_incomplete_out_of_day_or_unready_delivery_options(kwargs):
    with pytest.raises(ValueError):
        edition_window(date(2026, 12, 8), "morning", **kwargs)


def test_evening_cannot_opt_into_morning_policy():
    with pytest.raises(ValueError):
        edition_window(date(2026, 12, 8), "evening", **options("2026-12-08"))


def test_aware_cli_offsets_normalize_to_canonical_shanghai_seconds():
    window = edition_window(
        date(2026, 12, 8),
        "morning",
        **(
            options("2026-12-08")
            | {
                "delivery_target_at": "2026-12-07T23:45:00Z",
                "delivery_deadline_at": "2026-12-08T00:00:00Z",
            }
        ),
    )
    assert window["scheduled_delivery_at"] == "2026-12-08T07:45:00+08:00"
    assert window["delivery_deadline_at"] == "2026-12-08T08:00:00+08:00"
    with pytest.raises(ValueError):
        validate_time_contract(window | {"scheduled_delivery_at": "2026-12-07T23:45:00Z"})


def test_pipeline_raw_public_and_render_preserve_v2_without_json_patching(tmp_path):
    from daily_messenger.daily_report.models import DailyReport
    from daily_messenger.daily_report.pipeline import run_daily_report
    from daily_messenger.daily_report.render import render_markdown
    from market_intel_publication.us_daily_contract import _public_payload

    report = run_daily_report(
        datetime(2026, 12, 7, 22, tzinfo=UTC),
        tmp_path,
        provider_config={"mode": "fixture", "edition_date": "2026-12-08", **options("2026-12-08")},
    )
    window = report.time_contract
    assert window is not None
    assert window["schema_version"] == "report_time.v2"
    assert DailyReport.from_dict(report.to_dict()).time_contract == window
    public = _public_payload(
        json.loads((tmp_path / "daily_report.json").read_text()), {"report_sha256": "a" * 64}
    )
    assert public["time_contract"] == window
    invalid = json.loads((tmp_path / "daily_report.json").read_text())
    invalid["time_contract"]["unexpected"] = "x"
    with pytest.raises(ValueError):
        DailyReport.from_dict(invalid)
    with pytest.raises(ValueError):
        _public_payload(invalid, {"report_sha256": "a" * 64})
    for locale in ["en-US", "zh-CN"]:
        text = render_markdown(report, locale=locale)
        assert "2026-12-08T07:45:00+08:00" in text
        assert "2026-12-08T08:00:00+08:00" in text
        assert "2026-12-08T07:15:00+08:00" in text


def test_offline_window_cli_exposes_identical_explicit_policy(capsys, monkeypatch):
    from daily_messenger import cli

    monkeypatch.setattr(
        cli, "_load_runtime_env_files", lambda: pytest.fail("offline window read credentials")
    )
    flags = [
        "--delivery-policy",
        "complete-first.v1",
        "--delivery-target-at",
        "2026-12-08T07:45:00+08:00",
        "--delivery-deadline-at",
        "2026-12-08T08:00:00+08:00",
    ]
    assert (
        cli.main(["report-window", "--edition-date", "2026-12-08", "--edition", "morning", *flags])
        == 0
    )
    assert json.loads(capsys.readouterr().out) == edition_window(
        date(2026, 12, 8), "morning", **options("2026-12-08")
    )


def test_daily_report_cli_forwards_policy_into_generator_configuration(monkeypatch, tmp_path):
    import argparse
    import logging

    from daily_messenger import cli
    from daily_messenger.daily_report.models import DailyReport

    observed = []

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 8, 0, tzinfo=UTC).astimezone(tz)

    def generate(cutoff, output, *, provider_config):
        observed.append(provider_config)
        return DailyReport("1.0", cutoff, cutoff, "daily-2026-12-07")

    monkeypatch.setattr(cli, "datetime", Clock)
    monkeypatch.setattr("daily_messenger.daily_report.pipeline.run_daily_report", generate)
    args = argparse.Namespace(
        date="2026-12-07", out=str(tmp_path), edition_date="2026-12-08", **options("2026-12-08")
    )
    assert cli._dispatch_daily_report(args, logging.getLogger(__name__)) == 0
    assert {key: observed[0][key] for key in options("2026-12-08")} == options("2026-12-08")


def test_invalid_policy_is_rejected_before_any_live_collection_or_output(tmp_path, monkeypatch):
    from daily_messenger.daily_report import pipeline

    monkeypatch.setattr(
        pipeline,
        "_live_inputs",
        lambda *args: pytest.fail("invalid timing triggered live collectors"),
    )
    with pytest.raises(ValueError):
        pipeline.run_daily_report(
            datetime(2026, 12, 7, 22, tzinfo=UTC),
            tmp_path / "absent",
            provider_config={"mode": "live", **options("2026-12-08")},
        )
    assert not (tmp_path / "absent").exists()


def test_delivery_options_cannot_be_silently_ignored_by_news_revision(monkeypatch):
    import argparse
    import logging

    from daily_messenger import cli

    monkeypatch.setattr(
        cli, "_dispatch_news_revision", lambda *args: pytest.fail("delivery options ignored")
    )
    args = argparse.Namespace(revise_news="old.json", **options("2026-12-08"))
    assert cli._dispatch_daily_report(args, logging.getLogger(__name__)) == 2
