"""Private attempt linkage binds only the report written by the current invocation."""

import hashlib
import json
import os
from datetime import UTC, datetime

import pytest

from daily_messenger import source_acquisition as acquisition
from daily_messenger.daily_report import pipeline

AS_OF = datetime(2026, 9, 23, 22, tzinfo=UTC)


def completion(root):
    return json.loads(next(root.glob("*/*/attempt.json")).read_text())


def live_inputs(*args, **kwargs):
    return pipeline.LiveInputs((), {}, (), "ok", None)


def test_successful_attempt_binds_exact_written_report_bytes(tmp_path, monkeypatch):
    root = tmp_path / "evidence"
    out = tmp_path / "report"
    monkeypatch.setenv("DAILY_REPORT_ACQUISITION_ROOT", str(root))
    monkeypatch.setattr(pipeline, "_live_inputs", live_inputs)
    report = pipeline.run_daily_report(AS_OF, out)
    body = (out / "daily_report.json").read_bytes()
    assert body.endswith(b"\n")
    assert completion(root)["generated_report"] == {
        "sha256": hashlib.sha256(body).hexdigest(),
        "content_hash": report.content_hash,
        "run_id": "daily-2026-09-23",
    }


def test_failed_generation_never_links_existing_report(tmp_path, monkeypatch):
    root = tmp_path / "evidence"
    out = tmp_path / "report"
    out.mkdir()
    stale = b'{"run_id":"daily-2026-09-23","content_hash":"' + b"a" * 64 + b'"}\n'
    (out / "daily_report.json").write_bytes(stale)
    monkeypatch.setenv("DAILY_REPORT_ACQUISITION_ROOT", str(root))

    def failed(*args, **kwargs):
        raise RuntimeError("original generation failure")

    monkeypatch.setattr(pipeline, "_live_inputs", failed)
    with pytest.raises(RuntimeError, match="original generation failure"):
        pipeline.run_daily_report(AS_OF, out)
    assert completion(root)["outcome"] == "failed"
    assert "generated_report" not in completion(root)
    assert (out / "daily_report.json").read_bytes() == stale


@pytest.mark.parametrize("kind", ["missing", "stale", "symlink", "hardlink", "oversized"])
def test_unwritten_or_substituted_file_never_links_and_preserves_return(
    tmp_path, monkeypatch, capsys, kind
):
    root = tmp_path / "evidence"
    out = tmp_path / "report"
    out.mkdir()
    if kind == "stale":
        (out / "daily_report.json").write_text("old report")
    elif kind == "oversized":
        (out / "daily_report.json").write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    elif kind == "hardlink":
        target = tmp_path / "unrelated-private-file"
        target.write_text("unrelated")
        os.link(target, out / "daily_report.json")
    elif kind == "symlink":
        target = tmp_path / "unrelated-private-file"
        target.write_text("unrelated")
        (out / "daily_report.json").symlink_to(target)
    monkeypatch.setenv("DAILY_REPORT_ACQUISITION_ROOT", str(root))
    monkeypatch.setattr(pipeline, "_live_inputs", live_inputs)
    monkeypatch.setattr(pipeline, "write_json", lambda *args: None)
    report = pipeline.run_daily_report(AS_OF, out)
    assert report.run_id == "daily-2026-09-23"
    assert "generated_report" not in completion(root)
    assert not completion(root)["evidence_complete"]
    assert capsys.readouterr().err == "source acquisition evidence unavailable\n"


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"run_id": "daily-2026-09-23", "content_hash": "private-invalid"},
        {"run_id": "daily-2026-09-24", "content_hash": "a" * 64},
        {"run_id": "private-invalid", "content_hash": "a" * 64},
    ],
)
def test_malformed_identity_is_not_serialized_or_linked(tmp_path, capsys, payload):
    root = tmp_path / "evidence"
    path = tmp_path / "daily_report.json"
    body = json.dumps(payload).encode()
    path.write_bytes(body)
    with acquisition.acquisition_attempt(root, "2026-09-23"):
        acquisition.record_generated_report(path, expected_bytes=body)
    record = completion(root)
    assert "generated_report" not in record
    assert not record["evidence_complete"]
    assert "private-invalid" not in json.dumps(record)
    assert capsys.readouterr().err == "source acquisition evidence unavailable\n"


def test_failed_attempt_discards_link_created_before_failure(tmp_path):
    root = tmp_path / "evidence"
    body = json.dumps({"run_id": "daily-2026-09-23", "content_hash": "a" * 64}).encode()
    path = tmp_path / "daily_report.json"
    path.write_bytes(body)
    with pytest.raises(RuntimeError), acquisition.acquisition_attempt(root, "2026-09-23"):
        acquisition.record_generated_report(path, expected_bytes=body)
        raise RuntimeError("original failure")
    assert "generated_report" not in completion(root)


def test_disabled_linkage_never_reads_report_path(tmp_path):
    acquisition.record_generated_report(tmp_path / "absent.json", expected_bytes=b"unused")


def test_failed_write_does_not_link_stale_output(tmp_path, monkeypatch):
    root = tmp_path / "evidence"
    out = tmp_path / "report"
    out.mkdir()
    path = out / "daily_report.json"
    path.write_bytes(b"existing report")
    monkeypatch.setenv("DAILY_REPORT_ACQUISITION_ROOT", str(root))
    monkeypatch.setattr(pipeline, "_live_inputs", live_inputs)

    def failed_write(*args):
        raise OSError("original write failure")

    monkeypatch.setattr(pipeline, "write_json", failed_write)
    with pytest.raises(OSError, match="original write failure"):
        pipeline.run_daily_report(AS_OF, out)
    assert "generated_report" not in completion(root)
    assert completion(root)["outcome"] == "failed"
    assert path.read_bytes() == b"existing report"


def test_supplementary_serialization_failure_does_not_fail_business(tmp_path, monkeypatch, capsys):
    root = tmp_path / "evidence"
    out = tmp_path / "report"
    monkeypatch.setenv("DAILY_REPORT_ACQUISITION_ROOT", str(root))
    monkeypatch.setattr(pipeline, "_live_inputs", live_inputs)

    def failed_serialization(*args):
        raise ValueError("private supplementary details")

    monkeypatch.setattr(pipeline, "dumps_json", failed_serialization)
    report = pipeline.run_daily_report(AS_OF, out)
    assert report.run_id == "daily-2026-09-23"
    assert (out / "daily_report.json").is_file()
    record = completion(root)
    assert record["outcome"] == "succeeded"
    assert not record["evidence_complete"]
    assert "generated_report" not in record
    assert capsys.readouterr().err == "source acquisition evidence unavailable\n"
