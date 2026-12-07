# Coverage and report followup implementation plan

> **For agentic workers:** Use test-driven development, isolated task worktrees and coordinated file ownership. The user authorized implementation after selecting coverage explanation and edition-to-edition event followup; no additional design questionnaire is needed.

**Goal:** Distinguish incomplete inputs from quiet markets and carry explicit evidence-linked watchpoints between the U.S. morning and Asia evening reports without extra messages.

**Architecture:** Existing structured source/session metadata supplies coverage. A small optional versioned followup artifact preserves stable watch IDs, a pinned previous artifact hash, current evidence references and explicit reviewed outcomes. Existing legacy reports remain valid; absent followup means unavailable, not a successful comparison. Provider owns semantics, Pages owns shared web/image presentation, Deploy owns eventual activation.

**Tech Stack:** Python dataclasses/JSON and existing report CLI; TypeScript/Astro and shared ReportDocument. No new dependencies.

**Spec:** The user's confirmed 07:00 U.S./19:00 Asia split and the recommendation to prioritize coverage status and event followup; see [the preceding exploration](../../report-improvements-exploration.md).

See [exploration](../../report-improvements-exploration.md). This implementation deliberately does not acquire overnight data, add event-calendar feeds, invent automatic causal verdicts or change delivery gates.

## Constraints and decisions

- Preserve the 06:00/18:00 news cutoff, 07:00/19:00 cadence and official-close completeness/correction/idempotency gates.
- Normal price movement or reaching a due time does not resolve a watchpoint.
- Explicit outcome updates must refer to a watch ID in the pinned baseline and admitted current evidence. Never match snapshot-scoped news IDs or headlines as global events.
- Preserve active unanswered watchpoints; do not silently drop them on the next edition.
- An absent/stale baseline stays unavailable. A supplied baseline is not automatically a delivery receipt; production selection must use existing admitted-publication authority.
- Source retrieval success, actual market coverage and completeness of news coverage are distinct. Empty reviewed material alone does not establish a quiet market.
- Machine identifiers stay language neutral; reader-facing labels are localized. Reviewed text preserves explicit locale content; do not fabricate translations.
- Existing public projection/privacy validation and content hashes remain authoritative. Optional data must survive producer/consumer validation and cannot be silently stripped.
- No production probes, manual sends, receipt rewrites or authoritative data mutations during validation. New runtime activation requires the repository's separate production authorization.

## Work packages

### 1. Provider followup core

- [x] Write failing tests for missing baseline, evidence/hash mismatch, unknown watch IDs, explicit resolutions/cancellations, pending carryover, time boundaries and legacy absence.
- [x] Implement bounded versioned JSON validation, baseline digest binding, evidence normalization and explicit watch updates in a focused provider module.
- [x] Add an offline CLI that consumes caller-selected report/evidence and reviewed directives; it must not discover latest files, fetch news, send or publish.
- [x] Verify targeted tests and provide canonical synthetic fixtures for the consumer.

### 2. Coverage and producer integration

- [x] Derive U.S. coverage from existing source_status/facts; explicitly distinguish reviewed material from comprehensive news retrieval.
- [x] Derive Asia coverage from validated staged session facts, preserving open/closed/pending/missing and observation dates.
- [x] Integrate optional followup into report serialization/public projection and supported Markdown transport, with identity/evidence validation and privacy-safe projections.
- [x] Show a concise coverage/followup block in report text. Historical absence remains explicit and nonblocking.
- [x] Test CLI/generation/import/export round trips and news revision compatibility.

### 3. Consumer integration

- [x] Implement an independently validating consumer matching canonical fixtures and rejecting malformed/present optional metadata.
- [x] Add shared localized coverage/followup ReportDocument panels for browser and image output, including holiday paths.
- [x] Keep old reports valid; no invented historical status. Render all model/source text as plain text.
- [x] Exercise both locales, bad bindings, carryover, no evidence, and HTML/image consistency. Attach synthetic previews.

### 4. Verification and delivery

- [ ] Run provider daily tests and full repository gate, plus consumer required checks for any public contract changes.
- [x] Obtain an independent whole-change review and fix important issues with regression tests.
- [ ] Merge provider before dependent consumers; pin exact merged provider where required. Never leave production using a development branch.
- [ ] Record PRs, revisions, checks, actual implementation limits and production activation state. Preserve unmerged or uniquely modified work and all old production generations.

## Review focus

Unknown vs empty news; incomplete or holiday observations; stale or wrong-edition baseline; outcome assertion without admitted evidence; retry/revision changes; malicious/private text; partial public projection; active watchpoints lost between editions; asymmetric locale/image output; no automatic scheduled-send side effect.
