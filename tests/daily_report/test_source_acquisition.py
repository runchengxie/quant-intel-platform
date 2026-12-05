"""Offline acquisition evidence must not change source selection or expose secrets."""

import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import requests

from daily_messenger.daily_report import pipeline, treasury
from daily_messenger.etl.fetchers import fred

CSV = 'Date,"2 Yr","5 Yr","10 Yr","30 Yr"\n09/23/2026,4,4,4,4\n09/22/2026,3,3,3,3\n'


def records(root):
    return [json.loads(path.read_text()) for path in root.glob("*/*/requests/*/record.json")]


def response(body, status=200, url=None):
    result = requests.Response()
    result.status_code = status
    result.url = url or (
        fred.FRED_GRAPH_URL
        if body.startswith("observation_date")
        else treasury.source_url(date(2026, 9, 23))
    )
    result._content = body.encode()
    return result


def test_treasury_records_received_bytes_without_changing_observations(tmp_path, monkeypatch):
    from daily_messenger.source_acquisition import acquisition_attempt

    root = tmp_path / "evidence"
    monkeypatch.setattr(treasury.requests, "get", lambda *a, **kw: response(CSV))
    with acquisition_attempt(root, "2026-09-23"):
        observed = treasury.fetch_treasury_yield_observations(date(2026, 9, 23))
    assert observed["10y"]["change_bp"] == 100
    record = records(root)[0]
    assert record["latest_received_observation_date"] == "2026-09-23"
    assert record["http_status"] == 200
    assert record["failure_category"] is None
    assert record["response_sha256"] == hashlib.sha256(CSV.encode()).hexdigest()
    assert record["response_byte_count"] == len(CSV.encode())
    assert record["parsed_observation_count"] == 2
    body = next(root.glob("*/*/requests/*/response.bin"))
    assert body.read_bytes() == CSV.encode()
    assert body.stat().st_mode & 0o777 == 0o600
    assert body.parent.stat().st_mode & 0o777 == 0o700
    assert json.loads(next(root.glob("*/*/attempt.json")).read_text())["outcome"] == "succeeded"


def test_authenticated_failure_and_public_fallback_keep_secret_out(tmp_path, monkeypatch):
    from daily_messenger.source_acquisition import acquisition_attempt

    monkeypatch.setattr(fred, "resolve_api_key", lambda *a, **kw: "secret-token")

    def get(url, **kwargs):
        if url == fred.FRED_OBSERVATIONS_URL:
            return response("secret-token", 403)
        return response("observation_date,DGS10\n2026-09-22,3\n2026-09-23,4\n")

    monkeypatch.setattr(fred.requests, "get", get)
    root = tmp_path / "evidence"
    with acquisition_attempt(root, "2026-09-23"):
        rows = fred.fetch_observations("DGS10")
    assert rows[-1].value == 4
    by_endpoint = {row["endpoint"]: row for row in records(root)}
    private = by_endpoint["fred_authenticated"]
    assert private["http_status"] == 403
    assert private["failure_category"] == "http_error"
    assert private["response_sha256"] is None
    assert private["response_byte_count"] is None
    assert not private["body_retained"]
    assert "secret-token" not in "".join(path.read_text() for path in root.rglob("*.json"))
    assert by_endpoint["fred_public_csv"]["latest_received_observation_date"] == "2026-09-23"


def test_attempt_survives_report_failure_outside_output(tmp_path, monkeypatch):
    root = tmp_path / "evidence"
    monkeypatch.setenv("DAILY_REPORT_ACQUISITION_ROOT", str(root))

    def fail(*args):
        raise ValueError("private report error")

    monkeypatch.setattr(pipeline, "_live_inputs", fail)
    with pytest.raises(ValueError, match="private report error"):
        pipeline.run_daily_report(datetime(2026, 9, 23, 22, tzinfo=UTC), tmp_path / "out")
    record = json.loads(next(root.glob("*/*/attempt.json")).read_text())
    assert record["outcome"] == "failed"
    assert record["evidence_complete"]
    assert list((tmp_path / "out").iterdir()) == []
    assert "private report error" not in json.dumps(record)


def test_recording_symlink_root_warns_and_preserves_original_outcome(tmp_path, capsys):
    from daily_messenger.source_acquisition import acquisition_attempt

    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)
    with acquisition_attempt(link, "2026-09-23"):
        pass
    assert list(target.iterdir()) == []
    assert capsys.readouterr().err == "source acquisition evidence unavailable\n"


def test_public_body_is_bounded_and_attempts_are_not_overwritten(tmp_path, monkeypatch):
    from daily_messenger.source_acquisition import acquisition_attempt

    root = tmp_path / "evidence"
    large = CSV + "\n" * (2 * 1024 * 1024)
    monkeypatch.setattr(treasury.requests, "get", lambda *a, **kw: response(large))
    for _ in range(2):
        with acquisition_attempt(root, "2026-09-23"):
            treasury.fetch_treasury_yield_observations(date(2026, 9, 23))
    assert len(list(root.glob("*/*/attempt.json"))) == 2
    assert all(row["body_truncated"] for row in records(root))
    assert all(path.stat().st_size == 2 * 1024 * 1024 for path in root.rglob("response.bin"))
    assert all(
        row["response_sha256"] == hashlib.sha256(large.encode()).hexdigest()
        for row in records(root)
    )


def test_public_failure_evidence_preserves_timeout_category(tmp_path, monkeypatch):
    from daily_messenger.source_acquisition import acquisition_attempt

    def timeout(*args, **kwargs):
        raise requests.Timeout("private endpoint details")

    monkeypatch.setattr(treasury.requests, "get", timeout)
    root = tmp_path / "evidence"
    with acquisition_attempt(root, "2026-09-23"):
        assert treasury.fetch_treasury_yield_observations(date(2026, 9, 23)) is None
    record = records(root)[0]
    assert record["failure_category"] == "timeout"
    assert record["http_status"] is None
    assert record["response_sha256"] is None
    assert "private endpoint" not in json.dumps(record)


def test_received_latest_is_distinct_from_cutoff_selected_observation(tmp_path, monkeypatch):
    from daily_messenger.daily_report.macro import _available_observations
    from daily_messenger.source_acquisition import acquisition_attempt

    monkeypatch.setattr(fred, "resolve_api_key", lambda *a, **kw: None)
    monkeypatch.setattr(
        fred.requests,
        "get",
        lambda *a, **kw: response(
            "observation_date,DGS10\n2026-09-22,3\n2026-09-23,4\n2026-09-24,5\n"
        ),
    )
    root = tmp_path / "evidence"
    with acquisition_attempt(root, "2026-09-23"):
        rows = _available_observations(
            "DGS10", datetime(2026, 9, 23, 22, tzinfo=UTC), days=14, max_age_days=4
        )
    assert rows[-1].date == "2026-09-23"
    assert records(root)[0]["latest_received_observation_date"] == "2026-09-24"


def test_record_write_failure_is_visible_without_changing_fetch(tmp_path, monkeypatch, capsys):
    from daily_messenger import source_acquisition as evidence

    root = tmp_path / "evidence"
    original = evidence._write

    def fail_record(parent, name, data):
        if name == "record.json":
            raise OSError("private disk location")
        original(parent, name, data)

    monkeypatch.setattr(evidence, "_write", fail_record)
    monkeypatch.setattr(treasury.requests, "get", lambda *a, **kw: response(CSV))
    with evidence.acquisition_attempt(root, "2026-09-23"):
        assert (
            treasury.fetch_treasury_yield_observations(date(2026, 9, 23))["10y"]["change_bp"] == 100
        )
    assert capsys.readouterr().err == "source acquisition evidence unavailable\n"
    completion = json.loads(next(root.glob("*/*/attempt.json")).read_text())
    assert completion["outcome"] == "succeeded"
    assert not completion["evidence_complete"]


def test_record_response_inspection_failure_does_not_break_fetch(tmp_path, monkeypatch, capsys):
    from daily_messenger.source_acquisition import acquisition_attempt

    class Uninspectable:
        text = CSV
        status_code = 200
        url = treasury.source_url(date(2026, 9, 23))

        @property
        def content(self):
            raise OSError("private inspection error")

        def raise_for_status(self):
            pass

    monkeypatch.setattr(treasury.requests, "get", lambda *a, **kw: Uninspectable())
    with acquisition_attempt(tmp_path / "evidence", "2026-09-23"):
        assert (
            treasury.fetch_treasury_yield_observations(date(2026, 9, 23))["10y"]["change_bp"] == 100
        )
    assert capsys.readouterr().err == "source acquisition evidence unavailable\n"


@pytest.mark.parametrize("kind", ["symlink_parent", "public_root", "traversal"])
def test_unsafe_root_is_rejected_without_writes(tmp_path, capsys, kind):
    from daily_messenger.source_acquisition import acquisition_attempt

    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    if kind == "public_root":
        root.chmod(0o755)
        selected = root
    elif kind == "symlink_parent":
        link = tmp_path / "alias"
        link.symlink_to(root, target_is_directory=True)
        selected = link / "evidence"
    else:
        selected = root / ".." / "evidence"
    with acquisition_attempt(selected, "2026-09-23"):
        pass
    assert list(root.iterdir()) == []
    assert capsys.readouterr().err == "source acquisition evidence unavailable\n"


@pytest.mark.parametrize(
    "body,category",
    [
        ('Date,"2 Yr","5 Yr","10 Yr","30 Yr"\n', "no_observations"),
        ("<html>Maintenance</html>", "invalid_response"),
    ],
)
def test_treasury_empty_and_malformed_responses_remain_unavailable(
    tmp_path, monkeypatch, body, category
):
    from daily_messenger.source_acquisition import acquisition_attempt

    monkeypatch.setattr(treasury.requests, "get", lambda *a, **kw: response(body))
    root = tmp_path / "evidence"
    with acquisition_attempt(root, "2026-09-23"):
        assert treasury.fetch_treasury_yield_observations(date(2026, 9, 23)) is None
    assert records(root)[0]["failure_category"] == category


def test_authenticated_success_records_only_sanitized_observation_metadata(tmp_path, monkeypatch):
    from daily_messenger.source_acquisition import acquisition_attempt

    monkeypatch.setattr(fred, "resolve_api_key", lambda *a, **kw: "secret-token")
    payload = '{"observations":[{"date":"2026-09-23","value":"4.2"}],"private":"secret-token"}'
    monkeypatch.setattr(fred.requests, "get", lambda *a, **kw: response(payload))
    root = tmp_path / "evidence"
    with acquisition_attempt(root, "2026-09-23"):
        assert fred.fetch_observations("DGS10")[0].value == 4.2
    row = records(root)[0]
    assert row["latest_received_observation_date"] == "2026-09-23"
    assert row["parsed_observation_count"] == 1
    assert row["response_sha256"] is None
    assert row["response_byte_count"] is None
    assert not list(root.rglob("response.bin"))
    assert "secret-token" not in json.dumps(row)


def test_request_bound_marks_incomplete_without_blocking_fetch(tmp_path, monkeypatch, capsys):
    from daily_messenger.source_acquisition import acquisition_attempt

    monkeypatch.setattr(treasury.requests, "get", lambda *a, **kw: response(CSV))
    root = tmp_path / "evidence"
    with acquisition_attempt(root, "2026-09-23"):
        for _ in range(65):
            assert (
                treasury.fetch_treasury_yield_observations(date(2026, 9, 23))["10y"]["change_bp"]
                == 100
            )
    assert len(records(root)) == 64
    assert not json.loads(next(root.glob("*/*/attempt.json")).read_text())["evidence_complete"]
    assert capsys.readouterr().err == "source acquisition evidence unavailable\n"


def test_root_inside_report_output_is_rejected_without_sidecars(tmp_path, monkeypatch, capsys):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setenv("DAILY_REPORT_ACQUISITION_ROOT", str(out / "evidence"))

    def fail(*args):
        raise ValueError("original report failure")

    monkeypatch.setattr(pipeline, "_live_inputs", fail)
    with pytest.raises(ValueError, match="original report failure"):
        pipeline.run_daily_report(datetime(2026, 9, 23, 22, tzinfo=UTC), out)
    assert list(out.iterdir()) == []
    assert capsys.readouterr().err == "source acquisition evidence unavailable\n"


def test_previous_month_fetch_has_separate_immutable_request_evidence(tmp_path, monkeypatch):
    from daily_messenger.source_acquisition import acquisition_attempt

    def get(url, **kwargs):
        day = "09/01/2026" if "202609" in url else "08/31/2026"
        return response('Date,"2 Yr","5 Yr","10 Yr","30 Yr"\n' + day + ",4,4,4,4\n")

    monkeypatch.setattr(treasury.requests, "get", get)
    root = tmp_path / "evidence"
    with acquisition_attempt(root, "2026-09-01"):
        assert treasury.fetch_treasury_yield_observations(date(2026, 9, 1))["10y"]["change_bp"] == 0
    assert {row["latest_received_observation_date"] for row in records(root)} == {
        "2026-08-31",
        "2026-09-01",
    }


def test_authenticated_payload_text_is_never_inspected_for_evidence(tmp_path, monkeypatch):
    from daily_messenger.source_acquisition import acquisition_attempt

    class AuthResponse:
        status_code = 200

        @property
        def content(self):
            pytest.fail("authenticated content must not be read for evidence")

        @property
        def text(self):
            pytest.fail("authenticated text must not be read for evidence")

        def raise_for_status(self):
            pass

        def json(self):
            return {"observations": [{"date": "2026-09-23", "value": "4"}]}

    monkeypatch.setattr(fred, "resolve_api_key", lambda *a, **kw: "secret-token")
    monkeypatch.setattr(fred.requests, "get", lambda *a, **kw: AuthResponse())
    root = tmp_path / "evidence"
    with acquisition_attempt(root, "2026-09-23"):
        assert fred.fetch_observations("DGS10")[0].value == 4
    assert records(root)[0]["response_sha256"] is None


def test_unwritable_warning_stream_does_not_replace_report_exception(tmp_path):
    import io
    from contextlib import redirect_stderr

    from daily_messenger.source_acquisition import acquisition_attempt

    stream = io.StringIO()
    stream.close()
    with (
        redirect_stderr(stream),
        pytest.raises(RuntimeError, match="original report failure"),
        acquisition_attempt(Path("relative-root"), "2026-09-23"),
    ):
        raise RuntimeError("original report failure")


@pytest.mark.parametrize(
    "url,status,body",
    [
        ("https://unapproved.example/data", 200, CSV),
        ("https://user:password@home.treasury.gov/data", 200, CSV),
        ("https://home.treasury.gov:444/data", 200, CSV),
        ("http://home.treasury.gov/data", 200, CSV),
        (treasury.source_url(date(2026, 9, 23)), 403, "private upstream error"),
        (treasury.source_url(date(2026, 9, 23)), 200, "<html>private upstream error</html>"),
    ],
)
def test_unapproved_public_response_never_retains_body_or_hash(
    tmp_path, monkeypatch, url, status, body
):
    from daily_messenger.source_acquisition import acquisition_attempt

    monkeypatch.setattr(treasury.requests, "get", lambda *a, **kw: response(body, status, url))
    root = tmp_path / "evidence"
    with acquisition_attempt(root, "2026-09-23"):
        observed = treasury.fetch_treasury_yield_observations(date(2026, 9, 23))
    assert (observed is not None) == (body == CSV and status == 200)
    record = records(root)[0]
    assert not record["body_retained"]
    assert record["response_sha256"] is None
    assert record["response_byte_count"] is None
    assert not list(root.rglob("response.bin"))
    assert "private upstream error" not in json.dumps(record)


def test_disabled_recording_does_not_reinspect_treasury_response(tmp_path, monkeypatch):
    class SingleReadResponse:
        reads = 0

        @property
        def text(self):
            self.reads += 1
            if self.reads > 1:
                raise ValueError("supplementary parsing must not affect acquisition")
            return CSV

        def raise_for_status(self):
            pass

    monkeypatch.delenv("DAILY_REPORT_ACQUISITION_ROOT", raising=False)
    monkeypatch.setattr(treasury.requests, "get", lambda *a, **kw: SingleReadResponse())
    assert treasury.fetch_treasury_yield_observations(date(2026, 9, 23))["10y"]["change_bp"] == 100


def test_fred_public_redirect_is_metadata_only_and_keeps_returned_observations(
    tmp_path, monkeypatch
):
    from daily_messenger.source_acquisition import acquisition_attempt

    monkeypatch.setattr(fred, "resolve_api_key", lambda *a, **kw: None)
    monkeypatch.setattr(
        fred.requests,
        "get",
        lambda *a, **kw: response(
            "observation_date,DGS10\n2026-09-23,4\n",
            url="https://unapproved.example/redirected.csv",
        ),
    )
    root = tmp_path / "evidence"
    with acquisition_attempt(root, "2026-09-23"):
        assert fred.fetch_observations("DGS10")[0].value == 4
    record = records(root)[0]
    assert record["latest_received_observation_date"] == "2026-09-23"
    assert not record["body_retained"]
    assert record["response_sha256"] is None
