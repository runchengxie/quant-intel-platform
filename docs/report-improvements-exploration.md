# Twice-daily report improvements: exploration

[Chinese version](report-improvements-exploration.zh-CN.md)

**Recommendation:** improve time labels and event identity first, then add a small evidence-backed summary and upcoming events. Develop overnight coverage separately as an optional enhancement. Keep the 07:00 U.S. morning and 19:00 Asia evening cadence in `Asia/Shanghai`.

**Stage:** source inspection, primary-source research and synthetic examples, checked on 2026-12-07. This is an exploration, not an implementation specification or release announcement. No authenticated market-data requests, historical feed completeness checks, public-display rights verification or production changes were performed. Examples below are fictional.

## What exists, and what is worth adding

The inspected Platform revision is `b92f04994f5ed5933671da73016cef63bf022732`; the Pages consumer is `4e832a8d3fea1acdb0c4ce2906457912400c100f`. Source links below bind findings to these revisions.

| Topic | Existing evidence | Proposed next step | Important open question |
| --- | --- | --- | --- |
| Time and freshness | Fixed news windows, official U.S. close metadata and last-session references | Per-fact observation semantics, session and coverage labels | Which providers supply an actual quote/release timestamp? |
| News increment | Within-batch document/revision controls and cutoff classification | Compare stable events against an admitted report baseline | How should ambiguous event matches be reviewed? |
| Key conclusions | Claims already reference evidence; Pages selects up to three **per section** | Zero to three conclusions across the entire report | Does the evidence support a conclusion, rather than only a headline? |
| Upcoming events | Reviewed historical events and a separate legacy calendar fetcher | Versioned scheduled events with edition-specific horizons | Which feeds preserve revisions, source timezone and confirmation? |
| Overnight review | Official daily-close adapters, no independent overnight adapter | Feed-scoped history for the overnight preceding the reviewed trade date | Actual account coverage, feed semantics and display rights remain untested |
| Overnight quality | No implemented overnight liquidity assessment | Explain volume, freshness, spread and corroboration separately | What thresholds are meaningful after observing representative samples? |

The deterministic evening renderer already skips standalone U.S. news. The public reviewed Asia-news contract currently groups CN/HK material; it does not establish comprehensive Japan/Korea coverage. An Asia-focused title must not imply unsupported geographic coverage. A U.S.-origin event may be useful to the evening report, but needs a new explicit record of its Asian relevance and evidence, rather than removing the existing exclusion indiscriminately.

## 1. Make each number's meaning visible

Preserve `source_time`, `retrieved_at`, `observation_date` and existing compatibility semantics. Propose an additive, versioned fact-time extension with:

- `source_time_type`: `quote`, `official_close`, `settlement`, `bar_end`, `publication`, `retrieval_proxy` or `unknown`;
- actual observation time when supplied, market/session, trading date and calendar version;
- freshness/coverage status with a reason, separately from transport success.

Several current adapters assign retrieval time to `source_time`. Initially classify those as `retrieval_proxy`; do not relabel them as a tick or publication time. A known official-close boundary is also different from a provider-supplied observation timestamp. Retain the reason when displaying a previous-session reference on a holiday. Settlement, spot and rolling 24-hour changes must retain their own definitions.

**Example:** “Official close for trade date D; fetched at 06:12 Shanghai; vendor quote timestamp unavailable.” A successful 06:12 fetch alone must never become “price as of 06:12.”

Distinguish the news publication cutoff from the actual evidence snapshot freeze. A source published before 06:00 but discovered at 06:20 can be eligible under a publication-cutoff policy, but does not prove the system knew it at 06:00. Preserve `first_seen_at`, `retrieved_at`, review time and snapshot freeze. Historical point-in-time replay may use only evidence available at its chosen knowledge boundary. Do not silently change the existing cutoff policy during this extension.

## 2. Compare events, not rewritten headlines

Keep immutable evidence IDs and source hashes. Add a separate stable `event_id`, event version and a versioned matching rule. Retrieval time, translated wording and summary prose must not define event identity.

Bind each comparison to `baseline_report_id` and `baseline_content_sha256` from the last relevant admitted report, with its edition and cutoff. Use an admitted snapshot, never whichever generation happens to be latest on disk. Cross-market references may consult the shared event history, while each edition retains its own published baseline.

Start with exact source-document matches, then entities, event type and effective date. A model can propose ambiguous matches for review; it cannot silently suppress them. Compare factual propositions, not merely URL equality. Return `new`, `material_update`, `unchanged`, `correction`, `background` or `unverified`, plus changed facts and evidence IDs. A missing baseline means “comparison unavailable,” not “nothing changed.” Preserve exclusions and reasons in private audit records; do not delete original evidence.

**Example:** a translated headline with the same confirmed guidance is unchanged; the same URL announcing guidance raised from 100 to 110 is a material update. A later correction to 105 remains visible as a correction. Those figures are fictional.

## 3. Lead with at most three supported conclusions

Propose one report-level ordered list, not three items from every section. Each item links admitted fact/event evidence, distinguishes observation from interpretation, and preserves confidence and a material limitation. Select eligible new, updated or corrected information after deduplication; use deterministic tie-breaking. Allow fewer than three and disclose missing coverage instead of filling a quota.

For an evening U.S.-origin event, record the affected Asian market/sector, proposed transmission mechanism and supporting evidence. A plausible mechanism must remain an interpretation until observed support exists. Do not turn a possible supply-chain effect into an asserted market cause.

Markdown, web, downloaded reports, images and both locales must consume the same selection. Existing independently reviewed long-form briefings remain separate artifacts; do not rewrite their approved text to manufacture a three-item summary.

## 4. Show what to watch next

Introduce a distinct proposed `scheduled_events.v1` collection. Keep the current rejection of future **published news**; future appointments are a different type of evidence.

Preserve stable occurrence ID, reference period, jurisdiction, affected markets/assets, source URL and source event ID. Store immutable schedule versions with `known_at`, `retrieved_at`, source update time when trustworthy, payload hash and supersession reason. Use nullable `scheduled_at` with the original IANA timezone, local date/session and precision (`minute`, `date`, `session`, `range`, `unknown`). Date-only and before/after-market estimates must not acquire invented minute precision.

Use `scheduled`, `tentative`, `postponed`, `cancelled`, `released` or `overdue_unconfirmed`. Confirm `actual_release_at` and released values independently; reaching the scheduled time proves neither publication nor an actual value. Store forecasts and revisions with their own availability times. A schedule first observed after a historical cutoff cannot leak into that earlier report.

| Edition | Proposed horizon | Presentation |
| --- | --- | --- |
| 07:00 U.S. morning | After 06:00 through the next 18:00 cutoff for the immediate Asia/Europe phase | Separate “next U.S. session” and explicitly bounded after-close lanes prevent U.S. macro/earnings from disappearing outside the immediate horizon |
| 19:00 Asia evening | After 18:00 through each relevant Asian market's next cash open | Label each market's next session; include pre-open releases and show holiday divergence |

Compute endpoints using the relevant calendars, not “tomorrow 09:00” or a fixed UTC offset. Select versions known at the edition cutoff. Show three to five priority events with remaining eligible count and coverage status. Cancellation and rescheduling must survive deduplication. An unavailable calendar must not turn into “no events.”

Candidate sources are [BLS iCal](https://www.bls.gov/help/hlpiCAL.htm), [BEA releases](https://www.bea.gov/news/schedule/full), [FOMC meetings](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) and the [Fed event calendar](https://www.federalreserve.gov/newsevents/calendar.htm). Meeting dates alone do not prove the time of a statement or press conference. Asian extensions can use [Japan e-Stat](https://www.e-stat.go.jp/en/release-calendar), [BOJ schedules](https://www.boj.or.jp/en/about/calendar) and the [NBS release calendar](https://www.stats.gov.cn/english/PressRelease/ReleaseCalendar/). Each requires parser, freshness and revision fixtures before operational adoption.

A direct unauthenticated research request to the official BLS `.ics` endpoint returned HTTP 403 on 2026-12-07. An independent request to the BEA schedule returned HTTP 200 and schedule content, but neither a production parser nor historical schedule vintages were validated. No credentials were changed, denied request repeated or simulated fallback used; source documentation or HTML availability is not operational feed acceptance.

Earnings can start with issuer-confirmed tracked companies, with [Finnhub](https://finnhub.io/docs/api) treated as a candidate aggregator. Audit its structured session field before reuse. Existing legacy fetchers discard important schedule metadata, can mix simulated fallback entries into their flow, and are not the current daily report's event input. Do not reuse that path as an authoritative calendar without separating simulations and independent provider failures.

## 5. Add the correct preceding overnight session

For a morning reviewing U.S. trade date D, select the overnight preceding D's regular session. The overnight beginning after D's close belongs to the following eligible trade date. Preserve venue-specific session attribution, holidays, early closes and DST; generate boundaries in `America/New_York` and persist aware UTC timestamps.

[Alpaca's overnight guide](https://docs.alpaca.markets/us/docs/245-trading-for-trading-api) documents historical BOATS bars, quotes and trades with `feed=boats`, including delayed access. This makes preceding-session research plausible, but does not verify this account's entitlement, historical depth, symbol coverage or API success. BOATS covers one ATS during 20:00–04:00 ET; it is not the entire overnight market.

[Alpaca's NMS FAQ](https://docs.alpaca.markets/us/docs/nms-exchanges-235-overnight-dec-6-2026-faq) describes a separate 21:00–04:00 ET exchange/SIP window and no delivery date for a combined historical product. Do not infer the new overnight meaning of `sip/1Day` or merge SIP/ATS prices and volumes without operational evidence. The current daily-bar adapters do not prove independent overnight coverage.

Propose an owner-produced versioned artifact carrying symbol, trade date, venue/feed scope, session bounds, calendar version, adjustment policy, request/observation/retrieval times, pagination completion, first/last trade times, bars, volume, reference-close definition and coverage reason. The market-data owner supplies authoritative assets; Platform consumes artifacts or installed CLI output; Pages renders approved public projections; Deploy owns scheduling/publication. No sibling-source imports.

Keep `not_scheduled`, `no_eligible_trades`, `unsupported`, `halted`, `permission_denied`, `provider_error`, `partial` and `complete` distinct. Empty or incomplete responses do not prove zero activity.

**Return definitions:** last overnight price versus the previous official regular close is a reference-close change; last versus first eligible overnight trade is a within-session change. Show first/last timestamps and consistent split treatment. The main daily return remains official close to previous official close. BOATS overnight volume divided by SIP regular volume is a cross-scope ratio, not an all-market overnight share. Do not add overlapping feeds or percentage returns naively.

[Alpaca's redistribution support page](https://alpaca.markets/support/redistribute-alpaca-api) states a general redistribution restriction. Existing account-specific agreements were not inspected. Private research, group delivery, public display, downloads, retention and derived metrics need explicit permitted-use evidence for the selected product before exporting new data. This exploration does not authorize contacting a vendor, purchasing access or changing existing data products.

## 6. Explain overnight quality before inventing a score

Start with transparent components: trade count/notional, active-minute coverage, last-trade age, valid two-sided quote coverage, regularly sampled or time-weighted spread distribution, last price versus final-window VWAP, and independent corroboration. Quote sampling must exclude stale, crossed and invalid quotes. Bars alone cannot establish a bid/ask spread. Two APIs exposing the same venue are not independent corroboration; an issuer announcement supports an event explanation, not an execution price.

Do not define a universal “trust score” or calibrate thresholds from fictional examples. Missing spread data should say “liquidity assessment incomplete.” Until representative liquid and thin symbols have been observed, prefer component explanations to high-confidence market-wide claims. Overnight remains optional and outside the existing required official-close fact gate.

## Synthetic reading examples

These are proposed reading structures, not actual market reports or new public schemas.

**07:00 U.S. morning:** trade date D; news publication cutoff 06:00; actual generation and evidence-freeze times shown separately. Lead with zero to three supported conclusions, then official close facts, preceding overnight/regular-session comparison, a partial after-hours snapshot, news changes and upcoming events. An absent overnight artifact reads “not provided,” never an inferred flat move. Cross-asset context retains individual observation semantics.

**19:00 Asia evening:** news publication cutoff 18:00; covered markets and holidays explicit. Lead with supported Asia conclusions, then regional closes, sector/funding evidence, changed news and next-open events. A U.S.-origin story appears only through an evidenced Asia-impact explanation, without a standalone U.S. quote board. No eligible new evidence yields a short report with an honest coverage note.

## Work packages and acceptance

These are candidate implementation packages, not commitments that they are deployed.

| Order | Deliverable and owner | Acceptance before release |
| --- | --- | --- |
| A | Platform fact-time semantics; Pages consistent labels | Retrieval proxy never becomes a tick time; regular close/settlement/bar end/holiday reference remain distinct in both locales and every report format |
| B | Platform event identity, pinned baseline and editorial selection | Rewording/retrieval changes deduplicate; new facts/corrections survive; missing baseline stays explicit; zero to three global conclusions resolve to evidence; Asia-impact eligibility is audited |
| C | Platform scheduled-event history and calendar adapters; Pages event lanes | UTC/DST and market-calendar horizons, tentative times, post-cutoff revisions, cancellations, late releases and independent source failures behave correctly; simulations never enter real reports |
| D | Market-data owner overnight adapter and permitted-use evidence; Platform optional consumption | All pages fetched; trade-date/venue/corporate-action fixtures pass; authorized liquid/thin-symbol samples establish actual coverage; public exports respect documented product permissions |
| E | Platform overnight quality explanation and Pages presentation | Partial/missing trades and quotes remain visible; scope/denominators preserved; no unsupported score or all-market volume claim; no effect on required official-close completeness |

Package B's normalization fixtures and C's source-parser research can proceed alongside A; overnight source/rights verification can proceed independently. Deploy changes only after the provider and consumer contracts are accepted. No extra message, production shadow run or new scheduler is needed to complete this exploration.

<details markdown="1">
<summary>Source inspection and verification record</summary>

- [Fixed windows and official-close scope](https://github.com/runchengxie/quant-intel-platform/blob/b92f04994f5ed5933671da73016cef63bf022732/src/daily_messenger/daily_report/report_time.py): existing cutoff classification is not cross-edition novelty detection.
- [Fact/event/claim models](https://github.com/runchengxie/quant-intel-platform/blob/b92f04994f5ed5933671da73016cef63bf022732/src/daily_messenger/daily_report/models.py), [equity adapter](https://github.com/runchengxie/quant-intel-platform/blob/b92f04994f5ed5933671da73016cef63bf022732/src/daily_messenger/daily_report/equity_quotes.py): completed daily bars and retrieval timestamps, not an overnight adapter.
- [Evening renderer](https://github.com/runchengxie/quant-intel-platform/blob/b92f04994f5ed5933671da73016cef63bf022732/src/a_share_daily/delivery/_render.py), [public Asia news](https://github.com/runchengxie/quant-intel-platform/blob/b92f04994f5ed5933671da73016cef63bf022732/src/market_intel_publication/asia_news_contract.py): U.S. exclusion and within-batch review/dedup semantics.
- [Pages claim selection](https://github.com/runchengxie/quant-intel-pages/blob/4e832a8d3fea1acdb0c4ce2906457912400c100f/src/lib/market-daily-utils.ts): per-section primary claims are not a global summary.
- [Current event normalization](https://github.com/runchengxie/quant-intel-platform/blob/b92f04994f5ed5933671da73016cef63bf022732/src/daily_messenger/daily_report/events.py), [daily pipeline](https://github.com/runchengxie/quant-intel-platform/blob/b92f04994f5ed5933671da73016cef63bf022732/src/daily_messenger/daily_report/pipeline.py), [legacy fetchers](https://github.com/runchengxie/quant-intel-platform/blob/b92f04994f5ed5933671da73016cef63bf022732/src/daily_messenger/etl/fetchers/events.py): appointments require a separate collection and explicit wiring into the current report.
- Primary-source statements were read on 2026-12-07. They establish documentation availability, not account access or live provider performance. Synthetic examples establish intended semantics only; implementation fixtures and live acceptance listed above remain future work.

</details>
