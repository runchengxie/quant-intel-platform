# Report time contract

[Chinese version](report-time-contract.zh-CN.md)

The versioned contract separates news windows, official equity sessions,
generation and delivery. Default delivery metadata remains 07:00 and 19:00 Asia/Shanghai.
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

## Opt-in complete-first morning delivery

Legacy `report_time.v1` retains the 07:00 morning and 19:00 evening delivery
metadata above. A morning producer may explicitly select `report_time.v2` by
providing all three options to either `dm report-window` or `dm daily-report`:

```bash
dm report-window --edition-date 2026-12-09 --edition morning \
  --delivery-policy complete-first.v1 \
  --delivery-target-at 2026-12-09T07:45:00+08:00 \
  --delivery-deadline-at 2026-12-09T08:00:00+08:00
```

These times illustrate the interface; deployment chooses the target and deadline
after measuring its pipeline. The news window remains fixed at (18:00, 06:00].
V2 adds `delivery_policy`, `delivery_deadline_at`, and `data_ready_not_before`;
`scheduled_delivery_at` carries the explicit target. All serialized delivery
timestamps use whole seconds in Asia/Shanghai. Both target and deadline must be
on the edition date, with readiness ≤ target ≤ deadline. Missing options,
unsupported policies, unknown fields and inconsistent dates are rejected.

Readiness uses the latest provider-owned commodity completion boundary on the
New York date of the news cutoff: currently 18:15, corresponding to 07:15 Shanghai
in winter and 06:15 in summer. It does not use the last NYSE trading session date;
weekend and holiday equity references remain separate. This boundary is not a
guarantee of vendor availability or settlement prices. Source date, completed-bar
and quality checks remain unchanged. V2 is morning-only; evening and historical
v1 artifacts remain valid without rewriting their metadata.
