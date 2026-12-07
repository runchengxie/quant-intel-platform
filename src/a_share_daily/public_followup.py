"""Followup context built from validated staged Asia observations and reviewed news."""

import hashlib
import json
from datetime import datetime
from pathlib import Path

from daily_messenger.daily_report.coverage import asia_coverage
from daily_messenger.daily_report.followup import build_followup
from daily_messenger.daily_report.followup_integration import optional_input


def asia_evidence(payload: dict, news: dict | None) -> list[dict]:
    evidence = [
        {
            "id": row["evidence_id"],
            "value": row["close"],
            "previous": row["previous_close"],
            "metric": "official_close",
            "unit": "points",
            "source_url": row["source_url"],
            "source_time": row["source_time"],
            "quality": "ok",
            "observation_date": row["observation_date"],
        }
        for row in payload.get("markets", {}).values()
        if row.get("status") == "open" and row.get("evidence_id")
    ]
    for items in (news or {}).get("markets", {}).values():
        for item in items:
            row = {
                "id": item["evidence_id"],
                "actual": item["claim"],
                "event_type": "reviewed_asia_news",
                "source_url": item["source_url"],
                "quality": "reviewed",
                "source_time": item["published_at"],
            }
            if item["time_precision"] == "date":
                row.update(
                    source_time=None,
                    publication_precision="date",
                    source_date=item["published_at"],
                    source_timezone="unknown",
                    time_role="publication",
                    usage="background",
                )
            evidence.append(row)
    return evidence


def prepare_asia_followup(
    request, stage: Path, news: dict | None, *, cutoff: datetime
) -> tuple[dict, list[dict]]:
    path = stage / "asia_evening.json"
    payload = json.loads(path.read_text()) if path.is_file() else {}
    evidence = asia_evidence(payload, news)
    news_count = sum(len(items) for items in (news or {}).get("markets", {}).values())
    context = build_followup(
        {
            "report_id": f"{request.date}-evening",
            "cutoff_at": cutoff.isoformat(),
            "evidence": evidence,
            "coverage": asia_coverage(
                payload,
                cn_observed=(stage / "evening_review.json").is_file(),
                news_count=news_count,
            ),
        },
        baseline=optional_input(request.followup_baseline),
        review=optional_input(request.followup_review),
    )
    return context, evidence


def validate_followup_request(request) -> None:
    if (request.followup_baseline or request.followup_review) and (
        request.generation_mode != "scheduled" or request.kind not in {"evening", "both"}
    ):
        raise ValueError("Reviewed followup requires a scheduled evening edition")


def attach_asia_followup(request, stage, texts, raw_texts, news) -> None:
    from daily_messenger.daily_report.asia_news_contract import digest
    from daily_messenger.daily_report.followup_markdown import append_followup
    from daily_messenger.daily_report.report_time import edition_window
    from market_intel_publication.asia_news_contract import validate_public_asia_news

    from .public_report_refresh import CHINA_TZ, PRIVATE_TEXT, public_markdown

    if request.generation_mode != "scheduled" or "evening" not in texts:
        return
    identity = f"{request.date}-evening"
    context, evidence = prepare_asia_followup(
        request,
        stage,
        news,
        cutoff=datetime.now(CHINA_TZ),
    )
    window = (
        edition_window(datetime.strptime(request.date, "%Y-%m-%d").date(), "evening")
        if request.fixed_news_windows
        else None
    )
    normalized = public_markdown(
        raw_texts["evening"],
        request.date,
        "evening",
        request.generation_mode,
        time_contract=window,
    )
    texts["evening"] = append_followup(normalized, context, evidence, report_id=identity)
    if PRIVATE_TEXT.search(texts["evening"]):
        raise ValueError("Public report contains private followup text")
    if news is not None:
        news["report_sha256"] = hashlib.sha256(texts["evening"].encode()).hexdigest()
        news["content_sha256"] = digest(
            {key: value for key, value in news.items() if key != "content_sha256"}
        )
        validate_public_asia_news(news, report_id=identity, report_sha256=news["report_sha256"])
