import copy
import hashlib
import json

import pytest

from daily_messenger.daily_report.followup import (
    build_followup,
    evidence_digest,
    render_followup,
    validate_followup,
)

NOW = "2026-12-07T10:00:00+00:00"
OLD = "2026-12-07T00:00:00+00:00"
ROWS = [
    {
        "id": "fact-1",
        "value": 3,
        "source_url": "https://example.org/data",
        "source_time": OLD,
        "quality": "official",
    }
]


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
    ).hexdigest()


def test_unavailable_is_explicit_and_localized():
    value = build_followup(
        {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []}
    )
    assert value["baseline"]["status"] == "unavailable"
    assert "unavailable" in " ".join(render_followup(value)).lower()
    assert render_followup(value, "zh-CN") != render_followup(value)


def setup_review(status="open"):
    baseline = build_followup(
        {"report_id": "report-1", "cutoff_at": OLD, "evidence": ROWS, "coverage": []}
    )
    baseline["watchpoints"] = [
        {
            "watch_id": "rates",
            "text": {"en-US": "Check rates"},
            "status": "open",
            "due_at": OLD,
            "evidence_ids": ["fact-1"],
            "origin_report_id": "report-1",
            "known_at": OLD,
            "source_urls": ["https://example.org/data"],
        }
    ]
    review = {
        "baseline_sha256": digest(baseline),
        "evidence_sha256": evidence_digest(ROWS, ["fact-1"]),
        "updates": [
            {
                "watch_id": "rates",
                "text": {"en-US": "Check rates"},
                "status": status,
                "due_at": OLD,
                "evidence_ids": ["fact-1"],
                "known_at": OLD,
            }
        ],
    }
    return baseline, review


def test_carries_unanswered_watchpoint_and_due_time_does_not_resolve():
    baseline, _ = setup_review()
    result = build_followup(
        {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []}, baseline
    )
    assert result["watchpoints"][0]["status"] == "open"
    assert result["watchpoints"][0]["evidence_ids"] == ["fact-1"]


@pytest.mark.parametrize("status", ["resolved", "cancelled"])
def test_closes_only_explicit_evidence_bound_update(status):
    baseline, review = setup_review(status)
    result = build_followup(
        {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []},
        baseline,
        review,
    )
    assert result["watchpoints"][0]["status"] == status
    validate_followup(result, report_id="report-2", cutoff_at=NOW, evidence=ROWS)
    changed = copy.deepcopy(ROWS)
    changed[0]["value"] = 4
    with pytest.raises(ValueError):
        build_followup(
            {"report_id": "report-2", "cutoff_at": NOW, "evidence": changed, "coverage": []},
            baseline,
            review,
        )


@pytest.mark.parametrize("mutation", ["hash", "unknown", "empty", "future", "unsafe"])
def test_rejects_bad_review(mutation):
    baseline, review = setup_review("resolved")
    if mutation == "hash":
        review["baseline_sha256"] = "0" * 64
    elif mutation == "unknown":
        review["updates"][0]["watch_id"] = "unknown"
    elif mutation == "empty":
        review["updates"][0]["evidence_ids"] = []
        review["evidence_sha256"] = evidence_digest(ROWS, [])
    elif mutation == "future":
        baseline["cutoff_at"] = NOW
        review["baseline_sha256"] = digest(baseline)
    else:
        review["updates"][0]["text"]["en-US"] = "<script>private</script>"
    with pytest.raises(ValueError):
        build_followup(
            {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []},
            baseline,
            review,
        )


def test_digest_ignores_retrieval_and_headline_but_binds_actual():
    modified = copy.deepcopy(ROWS)
    modified[0].update(headline="new", retrieved_at=NOW)
    assert evidence_digest(ROWS, ["fact-1"]) == evidence_digest(modified, ["fact-1"])
    modified[0]["actual"] = 7
    assert evidence_digest(ROWS, ["fact-1"]) != evidence_digest(modified, ["fact-1"])


def test_present_malformed_and_identity_rejected():
    with pytest.raises(ValueError):
        validate_followup({})
    value = build_followup(
        {"report_id": "report-2", "cutoff_at": NOW, "evidence": [], "coverage": []}
    )
    with pytest.raises(ValueError):
        validate_followup(value, report_id="wrong")


def test_known_at_is_explicit_and_not_fabricated():
    baseline, review = setup_review("resolved")
    result = build_followup(
        {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []},
        baseline,
        review,
    )
    assert result["watchpoints"][0]["known_at"] == OLD
    del review["updates"][0]["known_at"]
    with pytest.raises(ValueError):
        build_followup(
            {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []},
            baseline,
            review,
        )


def test_closed_points_retire_next_edition():
    baseline, review = setup_review("resolved")
    result = build_followup(
        {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []},
        baseline,
        review,
    )
    later = build_followup(
        {
            "report_id": "report-3",
            "cutoff_at": "2026-12-09T10:00:00+00:00",
            "evidence": ROWS,
            "coverage": [],
        },
        result,
    )
    assert later["watchpoints"] == []


def test_offline_cli_creates_only_new_output(tmp_path):
    from daily_messenger.daily_report.followup_cli import main

    source = tmp_path / "input.json"
    output = tmp_path / "output.json"
    source.write_text(
        json.dumps({"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []})
    )
    assert main(["--current", str(source), "--out", str(output)]) == 0
    before = output.read_bytes()
    with pytest.raises(SystemExit):
        main(["--current", str(source), "--out", str(output)])
    assert output.read_bytes() == before


def test_numeric_evidence_digest_is_cross_language_stable():
    import struct

    row = dict(ROWS[0], value=1.0, unit="percent", previous=2)
    normalized = dict(
        row,
        value={"number": struct.pack(">d", 1.0).hex()},
        previous={"number": struct.pack(">d", 2).hex()},
    )
    from daily_messenger.daily_report.followup import _FIELDS

    normalized = {key: normalized.get(key) for key in _FIELDS}
    assert evidence_digest([row], ["fact-1"]) == digest([normalized])
    for bad in (True, float("nan"), 9007199254740992):
        with pytest.raises(ValueError):
            evidence_digest([dict(ROWS[0], value=bad)], ["fact-1"])


def test_reader_labels_hide_internal_scope_and_explain_news_limit():
    value = build_followup(
        {
            "report_id": "report-2",
            "cutoff_at": NOW,
            "evidence": [],
            "coverage": [
                {"scope": "asia_CN", "status": "unavailable", "evidence_count": 0},
                {"scope": "asia_news", "status": "partial", "evidence_count": 0},
            ],
        },
    )
    rendered = " ".join(render_followup(value))
    assert "asia_CN" not in rendered
    assert "not establish a quiet market" in rendered


@pytest.mark.parametrize("text", ["/Users/person/private", "email@example.org", "token=private"])
def test_rejects_private_text_markers(text):
    baseline, review = setup_review()
    review["updates"][0]["text"]["en-US"] = text
    with pytest.raises(ValueError):
        build_followup(
            {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []},
            baseline,
            review,
        )


@pytest.mark.parametrize("ids", [[{}], [True], "fact-1"])
def test_malformed_reference_lists_fail_closed(ids):
    with pytest.raises(ValueError):
        evidence_digest(ROWS, ids)


@pytest.mark.parametrize("status", ["pending", "closed"])
def test_session_status_remains_distinct(status):
    value = build_followup(
        {
            "report_id": "report-2",
            "cutoff_at": NOW,
            "evidence": [],
            "coverage": [{"scope": "asia_CN", "status": status, "evidence_count": 0}],
        }
    )
    assert value["coverage"][0]["status"] == status
    assert render_followup(value)


def test_absent_optional_evidence_fields_equal_explicit_null():
    assert evidence_digest(ROWS, ["fact-1"]) == evidence_digest(
        [dict(ROWS[0], previous=None, revised=None)], ["fact-1"]
    )


def test_carried_points_require_baseline_and_earlier_knowledge():
    baseline, review = setup_review()
    value = build_followup(
        {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []},
        baseline,
        review,
    )
    point = value["watchpoints"][0]
    point["origin_report_id"] = "other"
    for status in ("resolved", "cancelled"):
        point["status"] = status
        with pytest.raises(ValueError):
            validate_followup(value)
    point["status"] = "open"
    point["known_at"] = NOW
    with pytest.raises(ValueError):
        validate_followup(value)
    point["known_at"] = OLD
    value["baseline"] = {
        "status": "unavailable",
        "report_id": None,
        "cutoff_at": None,
        "sha256": None,
    }
    with pytest.raises(ValueError):
        validate_followup(value)


def test_every_point_requires_evidence_and_markdown_is_plain():
    baseline, review = setup_review()
    review["updates"][0]["text"]["en-US"] = "*question* [click](javascript:alert(1))"
    value = build_followup(
        {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []},
        baseline,
        review,
    )
    assert "\\*question\\*" in " ".join(render_followup(value, markdown=True))
    assert NOW in " ".join(render_followup(value))
    assert value["watchpoints"][0]["text"]["en-US"].startswith("*question*")
    value["watchpoints"][0]["evidence_ids"] = []
    value["watchpoints"][0]["source_urls"] = []
    with pytest.raises(ValueError):
        validate_followup(value)


def test_cli_extract_json_markdown_and_legacy(tmp_path):
    from daily_messenger.daily_report.followup_cli import main
    from daily_messenger.daily_report.followup_markdown import followup_comments

    value = build_followup(
        {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []}
    )
    source = tmp_path / "report.json"
    output = tmp_path / "context.json"
    source.write_text(
        json.dumps(
            {"run_id": "report-2", "generated_at": NOW, "facts": ROWS, "report_followup": value}
        )
    )
    assert (
        main(["--extract-report", str(source), "--report-id", "report-2", "--out", str(output)])
        == 0
    )
    assert output.stat().st_mode & 0o777 == 0o600
    with pytest.raises(SystemExit):
        main(
            [
                "--extract-report",
                str(source),
                "--report-id",
                "wrong",
                "--out",
                str(tmp_path / "wrong"),
            ]
        )
    source.write_text(json.dumps({"run_id": "report-2"}))
    assert (
        main(
            [
                "--extract-report",
                str(source),
                "--report-id",
                "report-2",
                "--out",
                str(tmp_path / "legacy"),
            ]
        )
        == 3
    )
    source = tmp_path / "report.md"
    source.write_text(followup_comments(value, ROWS))
    assert (
        main(
            [
                "--extract-report",
                str(source),
                "--report-id",
                "report-2",
                "--out",
                str(tmp_path / "markdown"),
            ]
        )
        == 0
    )


@pytest.mark.parametrize("status", ["open", "resolved"])
def test_update_cannot_know_evidence_released_later(status):
    baseline, review = setup_review(status)
    rows = [dict(ROWS[0], source_time="2026-12-07T01:00:00+00:00")]
    review["evidence_sha256"] = evidence_digest(rows, ["fact-1"])
    with pytest.raises(ValueError):
        build_followup(
            {"report_id": "report-2", "cutoff_at": NOW, "evidence": rows, "coverage": []},
            baseline,
            review,
        )
    value = build_followup(
        {"report_id": "report-2", "cutoff_at": NOW, "evidence": ROWS, "coverage": []},
        baseline,
        review | {"evidence_sha256": evidence_digest(ROWS, ["fact-1"])},
    )
    value["evidence_sha256"] = evidence_digest(rows, ["fact-1"])
    with pytest.raises(ValueError):
        validate_followup(value, evidence=rows)
