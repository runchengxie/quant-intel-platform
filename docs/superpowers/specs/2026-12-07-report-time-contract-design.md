# Twice-daily report time contract

Status: proposed design; no runtime changes or production activation.

## Intent and scope

Keep the existing two scheduled delivery editions at 07:00 and 19:00
Asia/Shanghai. Make each edition's reporting window, evidence cutoff,
market session and actual generation/publication times explicit. The user's
request selects the twice-daily cadence described in the supplied discussion.
This design does not add a third delivery or change the current holiday policy.
It does not authorize an unscheduled real send.

## Current evidence

Inspected fetched main revisions: Platform `f921061`, Deploy `bee2ba3`, Pages
`2a6729d`. These identify inspected source, not the deployed runtime.

- Deploy `scripts/report_delivery_windows.py` opens US delivery at 07:00 and
  Asia delivery at 19:00, with 10:00/22:00 close times.
- US research starts at 06:00; `run_web_research_round.py` freezes its first
  invocation time in persisted progress. Retries already reuse that value.
- Platform's live pipeline sets `as_of` and `generated_at` to assembly time.
  Reviewed evidence is checked against the pipeline input time.
- Platform `asia_news_contract.py` fixes its existing news cutoff to 19:00
  and requires generation after that cutoff. Changing it needs a versioned
  producer/consumer migration, not relabeling existing reports.
- Deploy pins its publication framework to `d55cd1935a6f9d0f391cc636b28bdaf0cd7444ee`.
  It also supports a separately selected immutable generation runtime.
  Do not conflate these roles when updating dependencies.
- Equity sessions use a bounded versioned calendar. Cross-asset and crypto
  daily bars have distinct provider boundaries. No inspected implementation
  establishes complete extended-hours coverage.

Official trading-hours references checked on 2026-12-07:

- [Nasdaq launch alert](https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2026-77).
- [NYSE Arca extended-hours memorandum](https://www.nyse.com/publicdocs/nyse/markets/nyse-arca/rule-interpretations/2026/Extended_Hours_Trading_%28Arca_Equities%29_%2811.10.2026%29.pdf).

The venue rules describe session availability; they do not establish our
vendor coverage. Session exceptions must be transcribed and tested against
the source before an extended-session calendar is enabled.

## Approaches

1. Presentation-only labels: small change, but leaves movable cutoffs and
   the evening producer's 19:00 semantics inconsistent. Rejected.
2. Versioned time contract, then optional extended-hours observations:
   recommended implementation choice. Keeps two deliveries and existing
   official-close facts while making temporal meaning independently testable.
3. Move the morning delivery after extended-hours close: loses pre-A-share
   reading/recovery time and conflicts with the selected 07:00/19:00 cadence.

The cadence is the user's choice. The versioning and staged integration
described below are implementation proposals, pending design approval.

## Edition identity and news windows

All business boundaries use Asia/Shanghai. Store instants as aware ISO 8601;
normalize comparisons to UTC. Use America/New_York for US session dates.

| Edition on local date B | Primary news window | Planned delivery |
| --- | --- | --- |
| Morning | (B-1 at 18:00, B at 06:00] | B at 07:00 |
| Evening | (B at 06:00, B at 18:00] | B at 19:00 |

Use `(start, end]` consistently so boundary stories belong to exactly one
window. Edition identity is local date plus morning/evening, separate from
US trade date and compatible with existing report IDs. Weekend/holiday
edition eligibility stays with existing per-market scheduling. A skipped
edition does not turn intervening news into silently lost data: the next
eligible edition may carry older evidence explicitly as catch-up/background.

The cutoff limits source publication, not retrieval or review completion.
Retried research and generation reuse the original edition/window; they do
not advance the cutoff to wall-clock time or select the next US session.
Evidence published after the cutoff is deferred to the next eligible edition.
Evidence first discovered after delivery but originally published earlier is
marked as late-discovered catch-up, retaining its original source time.
Stable evidence/document IDs support deduplication; corrections retain their
version relationship. This does not promise exactly-once discovery of all news.

Date-only publications remain conservatively bounded using the existing
publication interval rules. They cannot be claimed as timed window increments
unless the whole possible interval fits; otherwise show accepted background
with honest precision. Do not invent midnight timestamps.

## Versioned contract

Platform owns one common policy/calculation module and versioned schemas.
Public payloads expose only allowlisted fields. Add an optional time-contract
object for new reports; historical reports without it remain valid and show
unknown time semantics rather than inferred values.

Required new-edition metadata:

- Contract version, edition identity and display timezone.
- `news_window_start_at`, `news_cutoff_at`, `scheduled_delivery_at`.
- Actual `generated_at`; keep legacy `as_of` semantics for compatibility and
  stop presenting it as a universal market observation timestamp.
- Market-specific session objects: market/calendar identity, `trade_date`,
  `regular_open_at`, `regular_close_at`, `market_data_scope`.
- Where verified: `session_start_at`, `session_end_at`, extended-session rule
  version and explicit coverage status. Unknown boundaries/coverage stay
  absent/unknown, never fabricated as a universal 23-hour session.

`published_at` and `delivered_at` belong to immutable downstream receipts,
bound to report identity/hash. Planned delivery is never substituted for either.
Consumer validation rejects naive timestamps, reversed windows, inconsistent
edition dates, unsupported versions and future evidence. Hashing covers new
metadata; do not modify an already signed report in place.

Morning US trade date is the latest completed official equity session at its
news cutoff, selected using the calendar. Preserve a separate report-date
identity for existing holiday-reference paths. Early closes and previous
actual sessions determine close-to-close returns, never calendar-day arithmetic.
Evening separates the prior completed session from the upcoming/current US
session; it must never attach both sets of observations to one ambiguous date.

## Market values and extended hours

Official stock/index daily returns remain official-close to previous official
close. Each asset retains its provider/venue, observation date, observation
timestamp when known, retrieval timestamp and scope. Retrieval time must not
be silently promoted to an observation timestamp. Leave unresolved crypto
daily-bar boundaries explicit; do not claim FMP equals 16:00 ET sampling.

Morning is the official-close edition. Any verified after-hours value is a
cutoff snapshot. Evening can include prior-session final after-hours and
current-session overnight/premarket observations only after source validation.
Absent data is labeled unavailable, never zero or complete. New extended-hours
facts remain optional and do not alter the existing 32-required-fact gate.

Before enabling extended-session statistics, validate vendor coverage, delay,
session aggregation, volume denominator, trade-date attribution and public
redistribution rights. Use venue-specific holiday/early-close exceptions.
Do not assume previous calendar day 21:00 through trade date 20:00 works for
all historical dates or holiday transitions.

## Responsibilities and rollout

1. Platform: common edition policy, model/schema round trip, news filtering,
   market session metadata, rendering and public projections. Version the
   evening news contract; continue validating historical 19:00-cutoff payloads
   according to their original version. Apply 18:00 only to the new version.
2. Pages: version-aware validation and English/Chinese labels for window,
   planned delivery, generation and observed session scope. Use source metadata
   rather than independent calendar arithmetic. Preserve historical downloads.
3. Deploy: pass a fixed edition and cutoff through installed owner interfaces;
   persist them in progress state; reject mismatched resumed state while
   preserving old artifacts. Keep delivery windows, retry limits and receipt
   deduplication. Data refreshes and webpage admissions never imply a send.
4. Merge Platform before consumers; validate Pages compatibility before enabling
   new public payloads. Update each affected runtime pin to a merged immutable
   provider revision, preserving separate generator/publication identities.
5. Shadow new contracts without send or public admission. Compare existing
   official closes and required completeness results. Once gates pass, deploy
   through the documented release flow with rollback and immediate health checks.
   Production activation requires explicit production authorization under the
   repository instructions; source merge alone is not deployment.

No new periodic job or additional website update is needed in phase one.
Extended-hours enrichment is a later capability gated by actual source evidence,
not a reason to delay honest time semantics or change delivery frequency.

## Acceptance and rollback

Tests must cover winter/summer offsets, DST transition weekends, US/Asian
holidays, early close, skipped editions, cutoff equality, late-discovered news,
date-only sources, frozen retries across local/NY midnight, malformed metadata,
legacy 19:00 news, corrected versions and report/receipt hash binding.

Verify JSON, Markdown, delivered image/card and website agree on the same
metadata. Show representative English/Chinese outputs. Prove no new sender
invocation and unchanged 07:00/19:00 windows and 32-fact gate. Run each owning
repository's required local checks and applicable remote required checks for
the exact revisions merged; record provider/consumer revisions tested together.

Rollback disables new-contract generation and restores the prior immutable
runtime. Keep backward-compatible consumers and all historical artifacts and
receipts. Never rewrite a delivered report to make it appear compliant.

## Builder discretion

Module names, additive schema layout/version identifiers and test organization
are builder decisions. Keep owner boundaries and existing trust gates. Do not
add dependencies or a second calendar implementation without demonstrating need.
No arbitrary vendor fetch, historical re-publication or real test message is
part of design validation.
