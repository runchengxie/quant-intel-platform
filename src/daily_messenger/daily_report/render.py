"""Markdown renderer for validated daily report artifacts."""

from __future__ import annotations

import re

from ops_common.locale import normalize_locale

from .display import format_decimal
from .models import DailyReport, MarketEvent, ReportSection
from .report_time import news_window_role

_SECTION_TITLES = {
    "en-US": {
        "market": "Market performance",
        "equities": "U.S. equities and key names",
        "cross_asset": "Cross-asset markets",
        "drivers": "Market drivers",
        "macro": "Macro data and Federal Reserve",
        "company_news": "Company news",
        "movers": "Top gainers and losers",
    },
    "zh-CN": {
        "market": "市场表现",
        "equities": "美股核心观察与重点个股行情",
        "cross_asset": "跨资产行情",
        "drivers": "市场驱动因素",
        "macro": "经济数据与美联储动态",
        "company_news": "公司新闻",
        "movers": "主要上涨与下跌个股",
    },
}

_COPY = {
    "en-US": {
        "title": "Market report",
        "status": "Data status",
        "cutoff": "Evidence cutoff",
        "observation_date": "observation date",
        "source": "source",
        "empty": "No validated content.",
        "gaps": "Data gaps",
        "market_cutoff": "Market facts cutoff",
        "news_revised": "News revised",
        "news_cutoff": "News evidence cutoff",
        "date_only": "Date only",
        "unknown_zone": "Timezone unknown",
        "published": "Source publication",
        "filing": "Filing acceptance",
        "news_window": "Primary news window (start excluded, end included)",
        "planned_delivery": "Planned delivery (Asia/Shanghai)",
        "delivery_deadline": "Delivery deadline",
        "data_ready": "Market-data readiness boundary (not an availability guarantee)",
        "generated": "Generated",
        "background": "Background / catch-up; not a new publication in this window",
        "session": "U.S. official session (official close)",
        "scope_note": (
            "Daily equity returns use official closes. Extended-hours coverage is unverified; "
            "cross-asset observations follow their own source boundaries."
        ),
    },
    "zh-CN": {
        "title": "市场日报",
        "status": "数据状态",
        "cutoff": "资料核实截至",
        "observation_date": "观测日",
        "source": "来源",
        "empty": "暂无已校验内容。",
        "gaps": "数据缺口",
        "market_cutoff": "行情截至",
        "news_revised": "新闻修订",
        "news_cutoff": "新闻资料截止",
        "date_only": "仅提供日期",
        "unknown_zone": "时区未知",
        "published": "来源发布日期",
        "filing": "申报受理时间",
        "news_window": "新闻主要统计窗口（不含起点，含截止）",
        "planned_delivery": "计划发送（北京时间）",
        "delivery_deadline": "投递截止时间",
        "data_ready": "行情数据最早就绪边界（不保证来源届时可用）",
        "generated": "实际生成",
        "background": "背景或补充资料，不计入本窗口新增新闻",
        "session": "美股正式交易时段（官方收盘口径）",
        "scope_note": "股票日涨跌使用官方收盘价。夜盘和盘后覆盖尚未核实；跨资产行情采用各自来源的统计边界。",
    },
}


def _evidence_time(event: MarketEvent, copy: dict[str, str], locale: str) -> str:
    role = copy["filing"] if event.time_role == "filing_acceptance" else copy["published"]
    if event.publication_precision == "date":
        zone = copy["unknown_zone"] if event.source_timezone == "unknown" else event.source_timezone
        return (
            f"{role}: {event.source_date} ({copy['date_only']}, {zone})"
            if locale == "en-US"
            else f"{role}：{event.source_date}（{copy['date_only']}，{zone}）"
        )
    return f"{role}: {event.source_time.isoformat()}" if event.source_time else ""


def _revision_times(report: DailyReport, copy: dict[str, str]) -> list[str]:
    revision = report.quality_summary.get("news_revision")
    if not revision:
        return []
    return [
        f"{copy['market_cutoff']}: {report.as_of.isoformat()}",
        f"{copy['news_revised']}: {revision['revised_at']}",
        f"{copy['news_cutoff']}: {revision['news_cutoff']}",
        "",
    ]


def _reference_note(fact, locale: str) -> str:
    if fact.quality != "lagged" or not fact.id.startswith(("index.", "equity.")):
        return ""
    return "; last-session reference" if locale == "en-US" else "；最近交易日参考值及该交易日变动"


def render_time_contract(window: dict[str, str], *, locale: str = "en-US") -> list[str]:
    """Shared presentation for market and Asia report metadata."""
    from .report_time import validate_time_contract

    window = validate_time_contract(window)
    copy = _COPY[normalize_locale(locale)]
    lines = [
        f"{copy['news_window']}: ({window['news_window_start_at']}, {window['news_cutoff_at']}]",
        f"{copy['planned_delivery']}: {window['scheduled_delivery_at']}",
    ]
    if window["schema_version"] == "report_time.v2":
        lines += [
            f"{copy['data_ready']}: {window['data_ready_not_before']}",
            f"{copy['delivery_deadline']}: {window['delivery_deadline_at']}",
        ]
    if "us_trade_date" in window:
        lines.append(
            f"{copy['session']}: {window['us_trade_date']} · "
            f"{window['us_regular_open_at']} — {window['us_regular_close_at']}"
        )
    return lines + [copy["scope_note"], ""]


def _contract_times(report: DailyReport, copy: dict[str, str], locale: str) -> list[str]:
    if report.time_contract is None:
        return []
    return [f"{copy['generated']}: {report.generated_at.isoformat()}"] + render_time_contract(
        report.time_contract, locale=locale
    )


def _claim_evidence_lines(
    report: DailyReport, event: MarketEvent | None, copy: dict[str, str], locale: str
) -> list[str]:
    if event is None or not (event.publication_precision or report.time_contract):
        return []
    lines = [_evidence_time(event, copy, locale)]
    if (
        report.time_contract
        and news_window_role(
            report.time_contract, event.source_time.isoformat() if event.source_time else None
        )
        == "background"
    ):
        lines.append(copy["background"])
    return lines


def render_markdown(report: DailyReport, *, locale: str | None = None) -> str:
    normalized_locale = normalize_locale(locale)
    copy = _COPY[normalized_locale]
    section_titles = _SECTION_TITLES[normalized_locale]
    report_date = (
        report.run_id.removeprefix("daily-")
        if re.fullmatch(r"daily-\d{4}-\d{2}-\d{2}", report.run_id)
        else report.as_of.date().isoformat()
    )
    lines = [
        f"# {copy['title']} ({report_date})"
        if normalized_locale == "en-US"
        else f"# {copy['title']}（{report_date}）",
        "",
        f"{copy['status']}: {report.quality_summary.get('status', 'unknown')}",
        f"{copy['cutoff']}: {report.as_of.isoformat()}",
        "",
    ]
    claims_by_evidence = {
        evidence_id: claim for claim in report.claims for evidence_id in claim.evidence_ids
    }
    lines.extend(_contract_times(report, copy, normalized_locale))
    if report.report_followup is not None:
        from .followup import render_followup

        context_lines = render_followup(
            report.report_followup, locale=normalized_locale, markdown=True
        )
        lines.extend([f"## {context_lines[0]}", "", *context_lines[1:], ""])
    events_by_id = {event.id: event for event in report.events}
    lines.extend(_revision_times(report, copy))
    facts_by_id = {fact.id: fact for fact in report.facts}
    sections = report.sections or tuple(
        ReportSection(key=key, title=title)
        for key, title in (("market", "市场表现"), ("drivers", "市场驱动因素"))
    )
    for section in sections:
        section_title = section_titles.get(section.key, section.title)
        lines.extend([f"## {section_title}", ""])
        if section.facts:
            for fact_id in section.facts:
                fact = facts_by_id.get(fact_id)
                if fact is None:
                    continue
                observation = (
                    f"; {copy['observation_date']} {fact.observation_date}"
                    if normalized_locale == "en-US" and fact.observation_date
                    else f"；{copy['observation_date']} {fact.observation_date}"
                    if fact.observation_date
                    else ""
                )
                source = (
                    f"; [{copy['source']}]({fact.source_url})"
                    if normalized_locale == "en-US"
                    and fact.source_url
                    and fact.source_url.startswith("https://")
                    else f"；[{copy['source']}]({fact.source_url})"
                    if fact.source_url and fact.source_url.startswith("https://")
                    else ""
                )
                value = (
                    format_decimal(fact.value)
                    if isinstance(fact.value, (int, float))
                    else fact.value
                )
                observation += _reference_note(fact, normalized_locale)
                if normalized_locale == "en-US":
                    lines.append(
                        f"- {fact.instrument or fact.metric}: {value} {fact.unit or ''} "
                        f"({fact.source}{observation}{source})"
                    )
                else:
                    lines.append(
                        f"- {fact.instrument or fact.metric}：{value} {fact.unit or ''}"
                        f"（{fact.source}{observation}{source}）"
                    )
        if section.claims:
            for claim_id in section.claims:
                claim = claims_by_evidence.get(claim_id)
                if claim:
                    source = (
                        f" ([{copy['source']}]({claim.sources[0]}))"
                        if normalized_locale == "en-US"
                        and claim.sources
                        and claim.sources[0].startswith("https://")
                        else f"（[{copy['source']}]({claim.sources[0]})）"
                        if claim.sources and claim.sources[0].startswith("https://")
                        else ""
                    )
                    lines.append(f"- {claim.claim}{source}")
                    event = events_by_id.get(claim_id)
                    lines.extend(_claim_evidence_lines(report, event, copy, normalized_locale))
        if not section.facts and not section.claims:
            lines.append(copy["empty"])
        lines.append("")
    if report.missing_sources:
        lines.extend(
            [f"## {copy['gaps']}", "", *[f"- {source}" for source in report.missing_sources], ""]
        )
    return "\n".join(lines)
