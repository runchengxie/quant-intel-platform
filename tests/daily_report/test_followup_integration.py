import json
from datetime import UTC, datetime

import pytest

from daily_messenger.daily_report.coverage import us_coverage
from daily_messenger.daily_report.followup import build_followup
from daily_messenger.daily_report.models import DailyReport
from daily_messenger.daily_report.serialization import content_digest
from market_intel_publication.us_daily_contract import _public_payload


def _report():
    return DailyReport(
        "1.0",
        datetime(2026, 12, 7, 22, tzinfo=UTC),
        datetime(2026, 12, 7, 22, tzinfo=UTC),
        "daily-2026-12-07",
    )


def _context(report):
    return build_followup(
        {
            "report_id": report.run_id,
            "cutoff_at": report.generated_at.isoformat(),
            "evidence": [],
            "coverage": us_coverage({}, []),
        }
    )


def test_followup_is_hashed_round_tripped_and_absent_for_legacy():
    report = _report()
    legacy = report.to_dict()
    assert "report_followup" not in legacy
    context = _context(report)
    restored = DailyReport.from_dict(legacy | {"report_followup": context})
    assert restored.to_dict()["report_followup"] == context
    assert content_digest(restored.to_dict()) != content_digest(legacy)
    wrong = dict(context, report_id="wrong-report")
    with pytest.raises(ValueError):
        DailyReport.from_dict(legacy | {"report_followup": wrong})


def test_public_projection_preserves_optional_context_and_rejects_bad_binding():
    report = _report()
    payload = json.loads(json.dumps(report.to_dict(), default=lambda value: value.isoformat()))
    payload["report_followup"] = _context(report)
    projected = _public_payload(payload, {"report_sha256": "a" * 64})
    assert projected["report_followup"] == payload["report_followup"]
    payload["report_followup"]["report_id"] = "wrong-report"
    with pytest.raises(ValueError):
        _public_payload(payload, {"report_sha256": "a" * 64})


def test_edition_pipeline_and_markdown_have_real_coverage_and_no_invented_watchpoints(tmp_path):
    from daily_messenger.daily_report.pipeline import run_daily_report
    from daily_messenger.daily_report.render import render_markdown

    report = run_daily_report(
        datetime(2026, 12, 7, 22, tzinfo=UTC),
        tmp_path,
        provider_config={"mode": "fixture", "edition_date": "2026-12-08"},
    )
    assert report.report_followup["baseline"]["status"] == "unavailable"
    assert report.report_followup["watchpoints"] == []
    for locale, title in (("en-US", "Coverage and followup"), ("zh-CN", "覆盖情况与后续跟踪")):
        assert title in render_markdown(report, locale=locale)


def test_asia_markdown_transports_context_and_bound_evidence():
    from a_share_daily.public_report_refresh import public_markdown
    from daily_messenger.daily_report.followup_markdown import append_followup

    context = build_followup(
        {
            "report_id": "2026-12-08-evening",
            "cutoff_at": "2026-12-08T18:30:00+08:00",
            "evidence": [],
            "coverage": [],
        }
    )
    normalized = public_markdown("# Evening 2026-12-08\n", "2026-12-08", "evening", "scheduled")
    text = append_followup(normalized, context, [], report_id="2026-12-08-evening")
    assert "<!-- report-followup:" in text
    assert "<!-- report-followup-evidence:" in text
    assert "覆盖情况与后续跟踪" in text
    with pytest.raises(ValueError):
        append_followup(
            normalized, dict(context, report_id="other"), [], report_id="2026-12-08-evening"
        )


def test_followup_question_cannot_become_a_real_market_metric():
    from market_intel_commentary.insight_contract import extract_metrics

    report = {
        "id": "2026-12-08-evening",
        "sections": [
            {"title": "Facts", "paragraphs": ["上涨率44.0%"]},
            {"title": "覆盖情况与后续跟踪", "paragraphs": ["观察上涨率55.0%是否延续？"]},
        ],
    }
    assert extract_metrics(report)["advancing_pct"]["value"] == 44.0


def test_unused_markdown_evidence_cannot_smuggle_private_fields():
    from daily_messenger.daily_report.followup_markdown import read_followup_markdown

    context = build_followup(
        {
            "report_id": "2026-12-08-evening",
            "cutoff_at": "2026-12-08T18:30:00+08:00",
            "evidence": [],
            "coverage": [],
        }
    )
    text = (
        "<!-- report-followup: " + json.dumps(context) + " -->\n"
        '<!-- report-followup-evidence: [{"id":"unused","internal_secret":"private"}] -->'
    )
    with pytest.raises(ValueError):
        read_followup_markdown(text, "2026-12-08-evening")


def test_markdown_evidence_cannot_close_the_transport_comment():
    from daily_messenger.daily_report.followup import evidence_digest
    from daily_messenger.daily_report.followup_markdown import (
        followup_comments,
        read_followup_markdown,
    )

    evidence = [
        {
            "id": "event1",
            "actual": "Text --> outside <!-- text",
            "quality": "reviewed",
            "source_url": "https://example.test/release",
            "source_time": "2026-12-08T18:00:00+08:00",
        }
    ]
    review = {
        "baseline_sha256": None,
        "evidence_sha256": evidence_digest(evidence, ["event1"]),
        "updates": [
            {
                "watch_id": "watch.release",
                "text": {"en-US": "Watch release"},
                "status": "open",
                "due_at": None,
                "evidence_ids": ["event1"],
                "known_at": "2026-12-08T18:10:00+08:00",
            }
        ],
    }
    context = build_followup(
        {
            "report_id": "2026-12-08-evening",
            "cutoff_at": "2026-12-08T18:30:00+08:00",
            "evidence": evidence,
            "coverage": [],
        },
        review=review,
    )
    encoded = followup_comments(context, evidence)
    assert "outside <!-- text" not in encoded
    assert read_followup_markdown(encoded, context["report_id"]) == context
