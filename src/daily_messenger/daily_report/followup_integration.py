"""Report-specific bindings for explicit, optional followup inputs."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .coverage import us_coverage
from .followup import build_followup, validate_followup


def evidence_rows(report: Any) -> list[dict[str, Any]]:
    rows = [item.to_dict() for item in (*report.facts, *report.events)]
    return json.loads(json.dumps(rows, default=lambda value: value.isoformat()))


def optional_input(path: str | Path | None) -> dict | None:
    if path is None:
        return None
    raw = Path(path).read_bytes()
    if len(raw) > 2_000_000:
        raise ValueError("Report followup input exceeds size limit")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Report followup input must be an object")
    return value


def prepare_followup(report: Any, config: dict[str, Any]) -> dict:
    if config.get("backfill") and (
        config.get("followup_baseline") or config.get("followup_review")
    ):
        raise ValueError("Watchpoint directives cannot establish historical availability")
    evidence = evidence_rows(report)
    return build_followup(
        {
            "report_id": report.run_id,
            "cutoff_at": report.generated_at.isoformat(),
            "evidence": evidence,
            "coverage": us_coverage(report.source_status, evidence),
        },
        baseline=optional_input(config.get("followup_baseline")),
        review=optional_input(config.get("followup_review")),
    )


def validate_us_followup(payload: dict[str, Any]) -> dict | None:
    if "report_followup" not in payload:
        return None
    context = validate_followup(
        payload["report_followup"],
        report_id=payload["run_id"],
        evidence=[*payload.get("facts", []), *payload.get("events", [])],
    )
    if datetime.fromisoformat(context["cutoff_at"]) > datetime.fromisoformat(
        payload["generated_at"]
    ):
        raise ValueError("Followup snapshot exceeds report generation")
    return context


def refresh_followup_metadata(payload: dict[str, Any]) -> None:
    """Refresh coverage only; never rebind an outcome to changed market evidence."""
    context = validate_us_followup(payload)
    if context is None:
        return
    evidence = [*payload.get("facts", []), *payload.get("events", [])]
    context["cutoff_at"] = payload["generated_at"]
    context["coverage"] = us_coverage(payload.get("source_status", {}), evidence)
    validate_followup(context, report_id=payload["run_id"], evidence=evidence)
    payload["report_followup"] = context
