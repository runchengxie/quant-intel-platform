"""Strict transport of public followup metadata inside an admitted Markdown file."""

import json
import re

from .followup import _FIELDS, validate_followup

MARKERS = ("report-followup", "report-followup-evidence")


def read_followup_markdown(text: str, report_id: str) -> dict | None:
    records = {}
    for marker in MARKERS:
        matches = re.findall(rf"^<!-- {marker}: (.+) -->$", text, re.MULTILINE)
        count = sum(line.startswith(f"<!-- {marker}:") for line in text.splitlines())
        if count != len(matches) or len(matches) > 1:
            raise ValueError("Malformed or duplicate report followup metadata")
        if matches:
            if len(matches[0]) > 2_000_000:
                raise ValueError("Report followup metadata exceeds size limit")
            records[marker] = json.loads(matches[0])
    if not records:
        return None
    if set(records) != set(MARKERS):
        raise ValueError("Report followup evidence binding missing")
    value = validate_followup(
        records[MARKERS[0]], report_id=report_id, evidence=records[MARKERS[1]]
    )
    _validate_transport_evidence(value, records[MARKERS[1]])
    return value


def _current_ids(value: dict) -> set[str]:
    return {
        identifier
        for point in value["watchpoints"]
        if point["origin_report_id"] == value["report_id"]
        for identifier in point["evidence_ids"]
    }


def _validate_transport_evidence(value: dict, evidence: list[dict]) -> None:
    if any(set(row) - set(_FIELDS) for row in evidence):
        raise ValueError("Unknown public followup evidence field")
    if {row["id"] for row in evidence} != _current_ids(value):
        raise ValueError("Unbound public followup evidence")


def followup_comments(value: dict, evidence: list[dict]) -> str:
    validate_followup(value, evidence=evidence)
    ids = _current_ids(value)
    public = [
        {key: row[key] for key in _FIELDS if key in row} for row in evidence if row["id"] in ids
    ]
    _validate_transport_evidence(value, public)
    return "\n".join(
        f"<!-- {marker}: {_comment_json(data)} -->"
        for marker, data in zip(MARKERS, (value, public), strict=True)
    )


def _comment_json(data: object) -> str:
    return (
        json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def append_followup(text: str, context: dict, evidence: list[dict], *, report_id: str) -> str:
    """Append validated public context to the already normalized report."""
    from .followup import render_followup

    validate_followup(context, report_id=report_id, evidence=evidence)
    comments = followup_comments(context, evidence)
    lines = render_followup(context, locale="zh-CN", markdown=True)
    rendered = f"### {lines[0]}\n\n" + "\n".join(f"- {line}" for line in lines[1:])
    return text.rstrip() + f"\n\n{comments}\n\n{rendered}\n"
