# Report time contract

[Chinese version](report-time-contract.zh-CN.md)

The versioned contract separates news windows, official equity sessions,
generation and delivery. Daily delivery remains 07:00 and 19:00 Asia/Shanghai.
This implementation does not establish full extended-hours vendor coverage.

| Edition | Main news publication window | Planned delivery |
| --- | --- | --- |
| Morning | (previous date 18:00, edition date 06:00] | 07:00 |
| Evening | (edition date 06:00, edition date 18:00] | 19:00 |

The start is excluded and cutoff included. Older or uncertain publications
are labeled background/catch-up. Publication, retrieval and independent
review are different times: review can finish after the publication cutoff.
Late discovery does not change the original source timestamp. Stable evidence
identities remain available for deduplication; this is not an exhaustive-news guarantee.

Calculate windows offline without reading runtime environment files:

```bash
dm report-window --edition-date 2026-12-08 --edition morning
```

Scheduled morning generation accepts `dm daily-report --date 2026-12-07
--edition-date 2026-12-08 --out OUTPUT`. The explicit edition freezes news
at 06:00 even on a later retry. Historical/backfill generation retains its
existing interface and does not infer a historical fixed-window contract.

The optional `time_contract` object uses `report_time.v1`. Required fields
are edition date/kind, timezone, news window start/cutoff and scheduled delivery.
US morning reports also provide the latest completed official session,
its opening/closing timestamps and pinned calendar version. Holidays and
early closes come from the existing calendar. Stock/index daily returns
continue to use official closes; other assets retain their source boundaries.
Unknown extended-session observations and complete-session bounds are not invented.

`as_of` retains its legacy meaning. It is not the observation timestamp of
every fact. `generated_at` records actual assembly; actual publication and
delivery remain separately hash-bound downstream receipts. Planned time is
never evidence of a successful send.

Asia news public v1 retains its 19:00 cutoff. Public v2 requires a validated,
non-null evening contract and 18:00 cutoff. The corresponding private review
bundle is `market_intel.asia_news_review_bundle.v2`, with `items` and the same
`time_contract`. Existing reviews made against 19:00 cannot be silently reused
as reviews against 18:00.

`market-public-refresh --fixed-news-windows --generation-mode scheduled`
embeds validated metadata and human-readable times into new Asia Markdown.
The machine annotation is `<!-- report-time-contract: JSON -->`. Consumers
validate its version and edition before using it in website/image documents.
Historical Markdown without the annotation remains readable with unknown
window semantics. No historical payload or receipt is rewritten.

Activation requires compatible merged Platform, Pages and Deploy revisions.
Keep the existing 32-required-fact gate, delivery windows, correction policy
and publication trust controls. Extended-hours enrichment is optional and
requires separate coverage, delay, aggregation and redistribution verification.
Source changes alone do not activate a production runtime or send any message.
