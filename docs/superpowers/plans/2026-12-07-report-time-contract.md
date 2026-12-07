# Twice-daily Report Time Contract Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Preserve 07:00/19:00 delivery while freezing news windows and exposing honest session times.

**Architecture:** Platform owns calculation and validation. Deploy selects a fixed edition through the installed CLI. Pages validates and renders allowlisted metadata. Historical payloads retain their original interpretation.

**Tech Stack:** Python dataclasses/zoneinfo, existing equity calendar, JSON, Astro/TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-07-report-time-contract-design.md`

## Global constraints

- No third delivery, unscheduled send or production activation.
- News windows are (previous 18:00, 06:00] and (06:00, 18:00] in Asia/Shanghai.
- Keep official close returns and the 32-required-fact gate.
- Never infer extended-hours data coverage or actual publication from planned time.
- Merge provider before consumers; retain versioned historical compatibility.

## Review focus

- Retries after midnight must preserve edition identity and cutoff.
- Date-only evidence must not appear as precisely timed incremental news.
- Holiday/early-close reports must identify their actual observed equity session.
- Hash-bound metadata must survive public projection and reject tampering.
- Existing evening 19:00 news contracts must stay valid.

## Task 1: Platform temporal contract

Files: new `daily_report/report_time.py`, `tests/daily_report/test_report_time.py`;
modify `models.py`, `pipeline.py`, `render.py`, public projection and validation.

Interfaces: `edition_window(report_date: date, edition: str) -> dict[str, str]`,
`validate_time_contract(value: object) -> dict[str, str]`; optional `DailyReport.time_contract`.
US session metadata uses existing `session_close` and calendar identity, without a new calendar.

- [ ] Write and run failing tests for exact windows, naive timestamps, calendar exceptions,
      model round-trip, public hash/projection and historical absence.
- [ ] Implement strict versioned window metadata and official-session metadata; preserve as_of.
- [ ] Connect explicit CLI edition date to fixed research cutoff and deterministic run date.
- [ ] Render localized contract times; label individual asset observation times honestly.
- [ ] Run focused tests and full Platform gate; commit implementation.

## Task 2: Evening producer and consumer migration

Files: `market_intel_publication/asia_news_contract.py`, Asia news builder callers,
`src/lib/asia-news.ts` (Pages), corresponding Python/Node tests.

Interface: new evening public news version carrying time_contract, 18:00 cutoff;
old v1 continues to require 19:00. Builders choose the new version explicitly.

- [ ] Write/run failing tests for new 18:00 payloads, old 19:00 payloads,
      rejected after-cutoff evidence and unknown metadata.
- [ ] Implement version-aware production, projection and Pages validation.
- [ ] Add localized window display and preserve prior report rendering.
- [ ] Run focused and repository-required checks; commit in each owning repository.

## Task 3: Deploy fixed scheduling inputs

Files: `scripts/run_web_research_round.py`, `scripts/daily_market_report.sh`,
research launcher, delivery policy docs and smoke/unit tests.

Interfaces: use installed `dm` explicit edition arguments; state stores exact cutoff
selected from edition date rather than first invocation time. Legacy progress is
preserved and must not silently change identity.

- [ ] Write/run failing tests for frozen cutoff, resume mismatch, summer midnight
      retries and early invocation rejection.
- [ ] Pass fixed edition date/cutoff to generation and research without moving timers.
- [ ] Validate dependency capability/pins before consumer activation; document no-send rollout.
- [ ] Run Deploy local gate; commit changes.

## Task 4: Integration and closeout

- [ ] Fresh whole-change review, address material findings with regression tests.
- [ ] Verify actual push destinations and authentication; open PRs in user's repositories.
- [ ] Merge only validated current-target versions through required checks, provider first.
- [ ] Record exact validation/merge revisions and any deferred source verification.
- [ ] Clean only safely merged task resources. Source merge does not activate production.

## Execution ledger

- Design approved by user's 2026-12-07 request to proceed. Native execution follows
  standing authorization; routine plan choices do not require another permission round.
- Ruling: complete time semantics first; vendor-dependent extended-hours enrichment
  remains unavailable until verified, as required by the approved design.
- Initial resumed fetches hit sandbox transport restrictions; escalated Platform fetch succeeded.
