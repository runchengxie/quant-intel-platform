"""Optional private, immutable acquisition evidence; never a source-selection input."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import stat
import sys
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import requests

SCHEMA = "market_intel.source_acquisition.v1"
ATTEMPT_SCHEMA = "market_intel.source_acquisition_attempt.v1"
MAX_BODY_BYTES = 2 * 1024 * 1024
MAX_RECORD_BYTES = 16 * 1024
MAX_REQUESTS = 64
MAX_GENERATED_REPORT_BYTES = 2 * 1024 * 1024
ENDPOINTS = {"treasury_csv": "treasury", "fred_authenticated": "fred", "fred_public_csv": "fred"}
SERIES = frozenset({"DGS2", "DGS5", "DGS10", "DGS30", "CPIAUCNS", "PCEPI", "UNRATE", "PAYEMS"})
_ACTIVE: ContextVar[Attempt | None] = ContextVar("source_acquisition", default=None)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _warning() -> None:
    with suppress(OSError, ValueError):
        print("source acquisition evidence unavailable", file=sys.stderr)


def _directory(parent: int, name: str, *, create: bool = False) -> int:
    if create:
        os.mkdir(name, mode=0o700, dir_fd=parent)
    descriptor = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    details = os.fstat(descriptor)
    if details.st_uid != os.getuid() or stat.S_IMODE(details.st_mode) & 0o077:
        os.close(descriptor)
        raise ValueError("acquisition directory is not private")
    return descriptor


def _root(path: Path) -> int:
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("invalid acquisition root")
    parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        with suppress(FileExistsError):
            os.mkdir(path.name, mode=0o700, dir_fd=parent)
        return _directory(parent, path.name)
    finally:
        os.close(parent)


def _write(parent: int, name: str, data: bytes) -> None:
    descriptor = os.open(
        name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent
    )
    with os.fdopen(descriptor, "wb") as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())


def _json(parent: int, name: str, value: dict[str, Any]) -> None:
    data = (json.dumps(value, sort_keys=True) + "\n").encode()
    if len(data) > MAX_RECORD_BYTES:
        raise ValueError("acquisition record too large")
    _write(parent, name, data)


def _approved_public_url(endpoint: str, url: str) -> bool:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.username
        or parsed.password
        or parsed.port not in {None, 443}
    ):
        return False
    if endpoint == "fred_public_csv":
        return parsed.hostname == "fred.stlouisfed.org" and parsed.path == "/graph/fredgraph.csv"
    return parsed.hostname == "home.treasury.gov" and bool(
        re.fullmatch(
            r"/resource-center/data-chart-center/interest-rates/daily-treasury-rates\.csv/all/[0-9]{6}",
            parsed.path,
        )
    )


class Attempt:
    """Own one private attempt directory and bounded immutable request children."""

    def __init__(self, root: Path, report_date: str, output_dir: Path | None = None):
        if output_dir is not None and root.resolve().is_relative_to(output_dir.resolve()):
            raise ValueError("acquisition root inside report output")
        if date.fromisoformat(report_date).isoformat() != report_date:
            raise ValueError("invalid report date")
        self.identity = {
            "schema_version": ATTEMPT_SCHEMA,
            "attempt_id": uuid4().hex,
            "report_date": report_date,
            "started_at": _now(),
        }
        self.complete = True
        self.generated_report: dict[str, str] | None = None
        self.count = 0
        root_fd = _root(root)
        try:
            with suppress(FileExistsError):
                os.mkdir(report_date, mode=0o700, dir_fd=root_fd)
            day_fd = _directory(root_fd, report_date)
            try:
                self.fd = _directory(day_fd, self.identity["attempt_id"], create=True)
            finally:
                os.close(day_fd)
        finally:
            os.close(root_fd)
        try:
            _json(self.fd, "attempt-start.json", self.identity)
            self.requests_fd = _directory(self.fd, "requests", create=True)
        except Exception:
            os.close(self.fd)
            raise

    def record(self, evidence: RequestEvidence) -> None:
        if self.count >= MAX_REQUESTS:
            raise ValueError("acquisition request limit")
        self.count += 1
        request_id = uuid4().hex
        descriptor = _directory(self.requests_fd, request_id, create=True)
        try:
            record = {
                **evidence.metadata,
                "schema_version": SCHEMA,
                "attempt_id": self.identity["attempt_id"],
                "request_id": request_id,
                "report_date": self.identity["report_date"],
                "completed_at": _now(),
            }
            if evidence.body is not None:
                _write(descriptor, "response.bin", evidence.body[:MAX_BODY_BYTES])
            _json(descriptor, "record.json", record)
        finally:
            os.close(descriptor)

    def finish(self, outcome: str) -> None:
        try:
            _json(
                self.fd,
                "attempt.json",
                {
                    **self.identity,
                    "completed_at": _now(),
                    "outcome": outcome,
                    "evidence_complete": self.complete,
                    **(
                        {"generated_report": self.generated_report}
                        if outcome == "succeeded" and self.generated_report is not None
                        else {}
                    ),
                },
            )
        finally:
            os.close(self.requests_fd)
            os.close(self.fd)


class RequestEvidence:
    """Sanitized request annotations, active only inside a report attempt."""

    def __init__(self, endpoint: str, series_id: str | None):
        self.body: bytes | None = None
        self.metadata: dict[str, Any] = {
            "source": ENDPOINTS[endpoint],
            "endpoint": endpoint,
            "series_id": series_id if series_id in SERIES else None,
            "started_at": _now(),
            "http_status": None,
            "failure_category": None,
            "latest_received_observation_date": None,
            "parsed_observation_count": None,
            "response_byte_count": None,
            "response_sha256": None,
            "body_retained": False,
            "body_truncated": False,
            "body_file": None,
        }

    def response(self, response: Any) -> None:
        attempt = _ACTIVE.get()
        if attempt is None:
            return
        try:
            self._response(response)
        except Exception:
            attempt.complete = False
            _warning()

    def _response(self, response: Any) -> None:
        status = getattr(response, "status_code", None)
        self.metadata["http_status"] = status if type(status) is int else None
        if self.metadata["endpoint"] == "fred_authenticated":
            return
        if status != 200 or not _approved_public_url(
            self.metadata["endpoint"], getattr(response, "url", "")
        ):
            return
        body = getattr(response, "content", None)
        if not isinstance(body, bytes):
            return
        columns = set(
            csv.DictReader(io.StringIO(body.decode("utf-8-sig", errors="replace"))).fieldnames or []
        )
        expected = (
            {"Date", "2 Yr", "5 Yr", "10 Yr", "30 Yr"}
            if self.metadata["endpoint"] == "treasury_csv"
            else {"observation_date", self.metadata["series_id"]}
        )
        if None in expected or not expected <= columns:
            self.metadata["failure_category"] = "invalid_response"
            return
        self.body = body
        self.metadata.update(
            {
                "response_byte_count": len(body),
                "response_sha256": hashlib.sha256(body).hexdigest(),
                "body_retained": True,
                "body_truncated": len(body) > MAX_BODY_BYTES,
                "body_file": "response.bin",
            }
        )

    def observations(self, days: Sequence[str]) -> None:
        self.metadata["parsed_observation_count"] = len(days)
        self.metadata["latest_received_observation_date"] = max(days, default=None)
        if not days and self.metadata["failure_category"] is None:
            self.metadata["failure_category"] = "no_observations"

    def failed(self, error: BaseException) -> None:
        category = "invalid_response"
        if isinstance(error, requests.Timeout):
            category = "timeout"
        elif isinstance(error, requests.HTTPError):
            category = "http_error"
        elif isinstance(error, requests.RequestException):
            category = "network_error"
        self.metadata["failure_category"] = category


def _generated_report_link(path: Path, expected: bytes, report_date: str) -> dict[str, str]:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as source:
        details = os.fstat(source.fileno())
        if (
            not stat.S_ISREG(details.st_mode)
            or details.st_nlink != 1
            or details.st_size > MAX_GENERATED_REPORT_BYTES
        ):
            raise ValueError("invalid generated report file")
        body = source.read(MAX_GENERATED_REPORT_BYTES + 1)
    if len(body) > MAX_GENERATED_REPORT_BYTES or body != expected:
        raise ValueError("generated report bytes differ")
    payload = json.loads(body)
    if not isinstance(payload, dict):
        raise ValueError("invalid generated report identity")
    run_id, content_hash = payload.get("run_id"), payload.get("content_hash")
    if (
        run_id != f"daily-{report_date}"
        or not isinstance(content_hash, str)
        or re.fullmatch(r"[0-9a-f]{64}", content_hash) is None
    ):
        raise ValueError("invalid generated report identity")
    return {
        "sha256": hashlib.sha256(body).hexdigest(),
        "content_hash": content_hash,
        "run_id": run_id,
    }


def record_generated_report(path: Path, *, expected_bytes: bytes | Callable[[], bytes]) -> None:
    """Bind only a successful invocation's exact output; evidence failure stays private."""
    attempt = _ACTIVE.get()
    if attempt is None:
        return
    try:
        expected = expected_bytes if isinstance(expected_bytes, bytes) else expected_bytes()
        attempt.generated_report = _generated_report_link(
            path, expected, attempt.identity["report_date"]
        )
    except Exception:
        attempt.generated_report = None
        attempt.complete = False
        _warning()


@contextmanager
def acquisition_request(endpoint: str, series_id: str | None = None) -> Generator[RequestEvidence]:
    evidence = RequestEvidence(endpoint, series_id)
    try:
        yield evidence
    except BaseException as error:
        if evidence.metadata["failure_category"] is None:
            evidence.failed(error)
        raise
    finally:
        attempt = _ACTIVE.get()
        if attempt is not None:
            try:
                attempt.record(evidence)
            except Exception:
                attempt.complete = False
                _warning()


@contextmanager
def acquisition_attempt(
    root: Path | None, report_date: str, *, output_dir: Path | None = None
) -> Generator[None]:
    attempt = None
    if root is not None:
        try:
            attempt = Attempt(root, report_date, output_dir)
        except Exception:
            _warning()
    token = _ACTIVE.set(attempt)
    outcome = "failed"
    try:
        yield
        outcome = "succeeded"
    finally:
        _ACTIVE.reset(token)
        if attempt is not None:
            try:
                attempt.finish(outcome)
            except Exception:
                _warning()
