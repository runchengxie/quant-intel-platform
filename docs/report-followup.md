# Coverage and edition-to-edition followup

[Chinese version](report-followup.zh-CN.md)

Reports can explain their input coverage and carry explicitly reviewed watchpoints into the next edition. This does not add a message, fetch overnight data, or score a forecast. Production use requires the matching installed producer, consumer and deployment configuration; merging framework code is not a production rollout.

## Read the coverage block

Coverage is derived from structured source/session records. `available`, `partial`, `unavailable`, `reference`, `not_provided`, `unknown`, `pending` and `closed` remain distinct. An open exchange calendar does not establish an observed close. A previous-session reference is not a current-session quote. Fixture inputs never become healthy live coverage.

Counts describe recorded evidence entries, not a percentage of the market. Reviewed news is a limited selection: zero admitted stories, an unavailable news source and a quiet market are different statements. The report does not infer quietness from either missing or empty inputs. Extended-hours data remains explicitly not provided until a separate verified adapter exists.

The followup `cutoff_at` is the actual context/evidence snapshot boundary. It is separate from the fixed 06:00/18:00 news publication cutoffs. A newly fetched source does not acquire a fabricated historical knowledge time, nor does a retrieval timestamp become a trade timestamp.

## Follow a watchpoint

A stable `watch_id` identifies an authored observation question, independently of snapshot-scoped news IDs. Explicit reviewed directives can open, update, resolve or cancel it. Each point records its evidence IDs, public source URLs, origin report, authored locale text, explicit `known_at` and optional `due_at`.

- Every point requires source evidence; a resolved/cancelled update must reference an active point in the supplied baseline and current evidence. Referenced material must already be available by the point’s `known_at`, which cannot exceed the snapshot boundary; date-only publication times use the conservative end of their possible interval.
- Passing a due time or observing a similarly worded headline does not resolve it.
- Unanswered open/unverified points carry forward with their original provenance. Closed points remain in the resolution snapshot/archive but do not accumulate in the next active list.
- A missing baseline means comparison unavailable. A supplied baseline includes its exact report ID, snapshot time and canonical hash; it is not by itself proof of delivery/admission.
- Review directives bind that baseline hash and the current referenced evidence fingerprint. Changed evidence requires a new review; do not rewrite hashes to make a stale verdict pass.

“Resolved” is an explicit report disposition supported by cited material. It is not a backtest result, a causal estimate or proof that an investment prediction was correct. The existing commentary metric checks remain separate; the new followup section is excluded from their fact extraction so a question containing a number cannot become an observed market metric.

New questions/outcomes require reviewed input. The system does not manufacture them from model prose. Without such input it still reports coverage and retains eligible supplied active points; it never invents an event history.

## Artifact and CLI

The optional `report_followup.v1` object contains:

| Field | Meaning |
| --- | --- |
| `report_id`, `cutoff_at` | Current report identity and actual snapshot boundary |
| `baseline` | `unavailable` with null identity, or `provided` with ID/time/SHA-256 |
| `coverage` | Bounded scope/status/evidence-count records |
| `watchpoints` | Bounded active and explicitly updated points, with origin and source references |
| `evidence_sha256` | Fingerprint of current-origin referenced evidence; carried points retain prior provenance |

Evidence fingerprints exclude retrieval timestamps and headlines, preserve relevant values, units and publication precision, and normalize numeric scalars as IEEE754 tags to agree across Python and JavaScript. Raw evidence/source records remain preserved. Source time, where included, is bound as supplied; this is not a reinterpretation of its timestamp semantics. A newly acquired snapshot can require renewed directives even when its displayed value is unchanged.

The offline CLI reads only explicit files and creates a new output with private permissions. It never discovers a latest report, admits a baseline, fetches news, sends or publishes:

```bash
market-report-followup --extract-report admitted/daily_report.json \
  --report-id daily-2026-12-07 --out previous-followup.json

market-report-followup --current current-envelope.json \
  --baseline previous-followup.json --review reviewed-watchpoints.json \
  --out current-followup.json
```

The current envelope has `report_id`, `cutoff_at`, `evidence` and `coverage`. Review input has `baseline_sha256`, `evidence_sha256` and `updates`; each update provides `watch_id`, locale text, status, due time, evidence IDs and explicit knowledge time. The validator rejects unknown fields, unsupported references, future knowledge, changed bindings and unverified closure. Extraction supports an explicitly selected U.S. report JSON or Asia report Markdown: return code 3 means a legacy report has no followup; invalid input returns 2. Existing outputs are never replaced.

Generators accept optional `--followup-baseline` and `--followup-review`. U.S. generation uses `dm daily-report`; scheduled Asia evening generation uses `market-public-refresh`. The Asia morning/backfill routes do not silently consume evening directives. Historical regeneration does not establish original point-in-time knowledge.

U.S. serialization and public projection retain the optional object and validate its current evidence references. Asia Markdown uses a paired `report-followup` / `report-followup-evidence` comment transport, bound by the admitted Markdown bytes. Only referenced public fields are exported; unused/unknown evidence, orphan or malformed markers and ambiguous metadata reject. HTML-sensitive characters are escaped in the transport. Legacy absence remains valid and displays unavailable context rather than invented history.

## Scheduled integration and display

Deploy's optional scheduled integration selects only from the existing admitted publication authority. It verifies the snapshot under its lock, then releases it before installed owner-CLI extraction. The newest eligible context must precede the new actual snapshot and differ from the current report ID. Weekends do not impose an invented 48-hour expiry. Exact review inputs are selected by report ID; retries reuse a retained, hash-bound selection instead of switching to a newer baseline mid-run.

Configuration is opt-in through `REPORT_FOLLOWUP_ENABLED=1` and an optional `REPORT_FOLLOWUP_REVIEW_DIR`. A configured authority/extractor failure rejects the preparation; it does not fall back to unadmitted files. Existing cadence, official-close completeness, corrections and delivery idempotency remain unchanged. Enabling this path needs coordinated installed runtimes and production configuration, not a development worktree.

Pages independently validates the optional metadata, evidence fingerprints and identity. Shared report panels serve the website and images in both locales, including holiday paths. The compact view shows up to three points and explicitly counts remaining entries; all state stays in the complete report/JSON. Missing translations show the authored source locale rather than fabricated English text. Source text is rendered as text, and Markdown output escapes authored formatting.

## Validation and limitations

Tests cover carryover, closure without evidence, baseline/hash/identity mismatch, explicit time boundaries, holiday/pending/missing states, altered source values, numeric cross-language fingerprints, private/unknown transport fields, comment injection, output permissions, legacy absence and bounded image presentation. Source and deployment tests use synthetic or copied fixtures; no real send is a test.

This feature does not make news coverage comprehensive, provide an official events calendar, ingest overnight prices, or automate admission/review of a new watchpoint. A production rollout must separately record installed provider/consumer revisions, rollback bindings and ordinary scheduled acceptance.
