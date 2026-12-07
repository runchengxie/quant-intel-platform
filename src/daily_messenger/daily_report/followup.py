"""Offline, explicit edition watchpoints; no event matching or publication authority."""

import copy
import hashlib
import ipaddress
import json
import math
import re
import struct
from datetime import datetime
from urllib.parse import urlsplit

from .followup_locale import LABELS, SCOPES
from .publication_time import publication_interval, publication_time_from_candidate

VERSION = "report_followup.v1"
_FIELDS = (
    "id",
    "value",
    "actual",
    "source_url",
    "quality",
    "observation_date",
    "source_time",
    "publication_precision",
    "source_date",
    "source_timezone",
    "time_role",
    "usage",
    "unit",
    "metric",
    "previous",
    "change",
    "event_type",
    "forecast",
    "revised",
)


def _fail():
    raise ValueError("Invalid report followup")


def _keys(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys.split()):
        _fail()


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value):
        _fail()
    return value


def _time(value):
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            _fail()
        return result
    except (TypeError, AttributeError, ValueError):
        _fail()


def _text(value):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 500
        or any(ord(c) < 32 for c in value)
        or any(c in value for c in "<>\\")
        or re.search(
            r"(?:/home/|/tmp/|/Users/|file:|https?://|[A-Za-z]:/|[\w.+-]+@[\w.-]+|"
            r"(?:token|password|secret|audience|chat_id|open_id)\s*[:=])",
            value,
        )
    ):
        _fail()


def _url(value):
    if not isinstance(value, str) or len(value) > 2048 or any(ord(c) < 33 for c in value):
        _fail()
    parsed = urlsplit(value)
    host = parsed.hostname
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        _fail()
    if host == "localhost" or host.endswith((".local", ".internal")) or "." not in host:
        _fail()
    try:
        if not ipaddress.ip_address(host).is_global:
            _fail()
    except ValueError as exc:
        if str(exc) == "Invalid report followup":
            raise
    return value


def _digest(value):
    try:
        encoded = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
    except (ValueError, TypeError):
        _fail()
    return hashlib.sha256(encoded.encode()).hexdigest()


def _rows(evidence):
    if not isinstance(evidence, list) or len(evidence) > 2000:
        _fail()
    result = {}
    for row in evidence:
        if not isinstance(row, dict):
            _fail()
        identifier = _id(row.get("id"))
        if identifier in result:
            _fail()
        result[identifier] = row
    return result


def _scalar(value):
    if value is None or isinstance(value, str):
        return value
    if type(value) not in (int, float) or not math.isfinite(value):
        _fail()
    if isinstance(value, int) and abs(value) > 9007199254740991:
        _fail()
    return {"number": struct.pack(">d", float(value)).hex()}


def _identifiers(values, limit):
    if not isinstance(values, list) or len(values) > limit:
        _fail()
    for value in values:
        _id(value)
    if len(set(values)) != len(values):
        _fail()
    return values


def evidence_digest(evidence, ids):
    """Bind referenced facts, excluding retrieval timestamps and headline text."""
    rows = _rows(evidence)
    _identifiers(ids, 200)
    normalized = []
    for identifier in sorted(ids):
        _id(identifier)
        if identifier not in rows:
            _fail()
        normalized.append({key: _scalar(rows[identifier].get(key)) for key in _FIELDS})
    return _digest(normalized)


def _watch(value, cutoff):
    _keys(value, "watch_id text status due_at evidence_ids origin_report_id known_at source_urls")
    _id(value["watch_id"])
    _id(value["origin_report_id"])
    if _time(value["known_at"]) > cutoff:
        _fail()
    if value["due_at"] is not None:
        _time(value["due_at"])
    if value["status"] not in ("open", "unverified", "resolved", "cancelled"):
        _fail()
    text = value["text"]
    if not isinstance(text, dict) or not text or set(text) - {"en-US", "zh-CN"}:
        _fail()
    for label in text.values():
        _text(label)
    ids = value["evidence_ids"]
    _identifiers(ids, 20)
    urls = value["source_urls"]
    if not isinstance(urls, list) or len(urls) > 20:
        _fail()
    for url in urls:
        _url(url)
    if len(set(urls)) != len(urls):
        _fail()
    if not ids or not urls:
        _fail()


def _validate_baseline(baseline, report_id, cutoff):
    _keys(baseline, "status report_id cutoff_at sha256")
    if baseline["status"] == "unavailable":
        if any(baseline[key] is not None for key in ("report_id", "cutoff_at", "sha256")):
            _fail()
    elif baseline["status"] == "provided":
        _id(baseline["report_id"])
        if baseline["report_id"] == report_id or _time(baseline["cutoff_at"]) >= cutoff:
            _fail()
        if not isinstance(baseline["sha256"], str) or not re.fullmatch(
            "[0-9a-f]{64}", baseline["sha256"]
        ):
            _fail()
    else:
        _fail()


def _validate_coverage(coverage):
    if not isinstance(coverage, list) or len(coverage) > 30:
        _fail()
    scopes = set()
    for item in coverage:
        _keys(item, "scope status evidence_count")
        _id(item["scope"])
        if item["scope"] in scopes:
            _fail()
        scopes.add(item["scope"])
        if item["status"] not in (
            "available",
            "partial",
            "unavailable",
            "reference",
            "not_provided",
            "unknown",
            "pending",
            "closed",
        ):
            _fail()
        if type(item["evidence_count"]) is not int or not 0 <= item["evidence_count"] <= 2000:
            _fail()


def _validate_carried(point, value):
    if point["origin_report_id"] != value["report_id"]:
        baseline = value["baseline"]
        if (
            baseline["status"] != "provided"
            or point["status"] not in ("open", "unverified")
            or _time(point["known_at"]) > _time(baseline["cutoff_at"])
        ):
            _fail()


def validate_followup(value, *, report_id=None, cutoff_at=None, evidence=None):
    """Reject malformed present metadata; absence is handled by the caller."""
    _keys(value, "schema_version report_id cutoff_at baseline coverage watchpoints evidence_sha256")
    if value["schema_version"] != VERSION:
        _fail()
    _id(value["report_id"])
    cutoff = _time(value["cutoff_at"])
    if report_id is not None and value["report_id"] != report_id:
        _fail()
    if cutoff_at is not None and cutoff != _time(cutoff_at):
        _fail()
    _validate_baseline(value["baseline"], value["report_id"], cutoff)
    _validate_coverage(value["coverage"])
    points = value["watchpoints"]
    if not isinstance(points, list) or len(points) > 50:
        _fail()
    seen = set()
    current_ids = set()
    rows = _rows(evidence) if evidence is not None else None
    for point in points:
        _watch(point, cutoff)
        if point["watch_id"] in seen:
            _fail()
        seen.add(point["watch_id"])
        _validate_carried(point, value)
        if point["origin_report_id"] == value["report_id"]:
            current_ids.update(point["evidence_ids"])
            if rows is not None:
                urls = _admitted_urls(rows, point["evidence_ids"], _time(point["known_at"]))
                if sorted(point["source_urls"]) != urls:
                    _fail()
    if not isinstance(value["evidence_sha256"], str) or not re.fullmatch(
        "[0-9a-f]{64}", value["evidence_sha256"]
    ):
        _fail()
    if (
        evidence is not None
        and evidence_digest(evidence, sorted(current_ids)) != value["evidence_sha256"]
    ):
        _fail()
    return copy.deepcopy(value)


def _admitted_urls(rows, ids, cutoff):
    _identifiers(ids, 20)
    urls = set()
    for identifier in ids:
        if identifier not in rows:
            _fail()
        row = rows[identifier]
        urls.add(_url(row.get("source_url")))
        source_time = row.get("source_time")
        if row.get("publication_precision") == "date":
            _, available_at = publication_interval(publication_time_from_candidate(row))
        else:
            available_at = _time(source_time)
        if available_at > cutoff:
            _fail()
    return sorted(urls)


def build_followup(current, baseline=None, review=None):
    """Build from caller-selected inputs, without discovering or admitting a baseline."""
    _keys(current, "report_id cutoff_at evidence coverage")
    report_id, cutoff_at = current["report_id"], current["cutoff_at"]
    evidence, coverage = current["evidence"], current["coverage"]
    cutoff = _time(cutoff_at)
    rows = _rows(evidence)
    binding = {"status": "unavailable", "report_id": None, "cutoff_at": None, "sha256": None}
    points = {}
    if baseline is not None:
        validate_followup(baseline)
        if _time(baseline["cutoff_at"]) >= cutoff or baseline["report_id"] == report_id:
            _fail()
        binding = {
            "status": "provided",
            "report_id": baseline["report_id"],
            "cutoff_at": baseline["cutoff_at"],
            "sha256": _digest(baseline),
        }
        points = {
            p["watch_id"]: copy.deepcopy(p)
            for p in baseline["watchpoints"]
            if p["status"] in ("open", "unverified")
        }
    ids = set()
    if review is not None:
        _keys(review, "baseline_sha256 evidence_sha256 updates")
        if review["baseline_sha256"] != binding["sha256"]:
            _fail()
        if not isinstance(review["updates"], list) or len(review["updates"]) > 50:
            _fail()
        seen = set()
        for update in review["updates"]:
            _keys(update, "watch_id text status due_at evidence_ids known_at")
            identifier = _id(update["watch_id"])
            if identifier in seen:
                _fail()
            seen.add(identifier)
            if update["status"] in ("resolved", "cancelled") and identifier not in points:
                _fail()
            urls = _admitted_urls(rows, update["evidence_ids"], _time(update["known_at"]))
            point = dict(copy.deepcopy(update), origin_report_id=report_id, source_urls=urls)
            _watch(point, cutoff)
            points[identifier] = point
            ids.update(point["evidence_ids"])
        if review["evidence_sha256"] != evidence_digest(evidence, sorted(ids)):
            _fail()
    result = {
        "schema_version": VERSION,
        "report_id": report_id,
        "cutoff_at": cutoff_at,
        "baseline": binding,
        "coverage": copy.deepcopy(coverage),
        "watchpoints": list(points.values()),
        "evidence_sha256": evidence_digest(evidence, sorted(ids)),
    }
    return validate_followup(result, report_id=report_id, cutoff_at=cutoff_at, evidence=evidence)


def render_followup(value, locale="en-US", *, markdown=False):
    value = validate_followup(value)
    labels = LABELS.get(locale, LABELS["en-US"])
    baseline = value["baseline"]
    lines = [
        labels["title"],
        labels["comparison_unavailable"]
        if baseline["status"] == "unavailable"
        else labels["provided"],
    ]
    lines.append(f"{labels['snapshot']}: {value['cutoff_at']}")
    if baseline["status"] == "provided":
        lines.append(f"{baseline['report_id']} · {baseline['cutoff_at']}")
    for item in value["coverage"]:
        scope = SCOPES.get(locale, SCOPES["en-US"]).get(item["scope"], labels["other_scope"])
        lines.append(f"{scope}: {labels[item['status']]} ({item['evidence_count']})")
    if any("news" in item["scope"] or item["scope"] == "research" for item in value["coverage"]):
        lines.append(labels["news_limit"])
    for point in value["watchpoints"]:
        text = (
            point["text"].get(locale)
            or point["text"].get("en-US")
            or next(iter(point["text"].values()))
        )
        if markdown:
            text = re.sub(r"([\\`*_{}\[\]()#+.!|>~-])", r"\\\1", text)
        lines.append(f"{point['watch_id']}: {text} — {labels[point['status']]}")
        lines.append(f"{labels['known_at']}: {point['known_at']} · {point['origin_report_id']}")
        lines.extend(point["source_urls"])
    return lines
