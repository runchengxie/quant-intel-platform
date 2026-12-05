# Treasury and FRED acquisition evidence

[Chinese version](source-acquisition-evidence.zh-CN.md)

Set `DAILY_REPORT_ACQUISITION_ROOT` to an absolute private directory to retain evidence from live `dm daily-report` runs. Its parent must exist; the recorder creates the root when absent. This is an opt-in diagnostic facility. It adds no network requests and does not change request timeouts, source preference, observation cutoffs, report schemas or publication decisions. It is not enabled by this source change alone.

Use a stable directory under the owning project's data root, outside report `--out` directories and source checkouts. The root, date and attempt directories must belong to the current user and deny group/other access. New directories use `0700`, files `0600`. The recorder refuses symlink ancestors and uses directory descriptors plus exclusive, no-follow file creation. Existing files, including hardlinks, are never opened for writing or replaced. This protects recorder writes; it does not make files tamper-proof against their owner.

## Directory contract

```text
ROOT/YYYY-MM-DD/ATTEMPT_UUID32HEX/
  attempt-start.json
  attempt.json
  requests/REQUEST_UUID32HEX/
    record.json
    response.bin           # public endpoints only
```

The date is the report's New York market date. Both UUIDs are fresh lower-case hexadecimal identifiers for every attempt/request. `attempt-start.json` is immutable and contains `schema_version: market_intel.source_acquisition_attempt.v1`, `attempt_id`, `report_date`, and `started_at`. Completion writes a separate immutable `attempt.json` containing those fields plus `completed_at`, `outcome` (`succeeded` or `failed`), and `evidence_complete` (boolean). Times are UTC ISO 8601 with `+00:00`. A missing completion record means interrupted or still running, not a successful empty acquisition. Success describes report assembly, not delivery or publication.

Successful report assembly may add an optional `generated_report` object to completion with `sha256` (SHA-256 of the exact written `daily_report.json` bytes, including the serializer's trailing newline), `content_hash` (64 lower-case hexadecimal characters), and `run_id` (`daily-YYYY-MM-DD`, matching the attempt's report date). This is a private acquisition-to-generated-artifact link, not evidence of validation, promotion, publication or delivery. Older completion records without this object remain valid and have no established artifact linkage.

The generator records the link only after its report write succeeds, and verifies that a regular, singly linked, non-symlink file of at most 2 MiB contains exactly this invocation's serialized report. Missing files, substituted/stale bytes, malformed identities and inspection failures omit the link, set `evidence_complete: false` and emit the existing fixed warning without failing generation. Failed attempts always omit the link, including when an earlier report remains in the output directory. No old attempts are rewritten and no linkage is inferred from timestamps alone.

A maximum of 64 request directories is admitted per attempt. Each JSON record is at most 16 KiB; each retained body is at most 2 MiB. No latest pointer or cleanup is maintained. Operators own retention. Readers should scan only the requested date, bound their attempt count, reject malformed/partial records, and never treat incomplete evidence as proof that no requests occurred.

## Request contract

`record.json` uses `schema_version: market_intel.source_acquisition.v1` and these keys:

| Key | Meaning |
| --- | --- |
| `attempt_id`, `request_id`, `report_date` | Match the containing directory and attempt |
| `source` | `treasury` or `fred` |
| `endpoint` | `treasury_csv`, `fred_authenticated`, or `fred_public_csv` |
| `series_id` | Approved report FRED series identifier, or null for Treasury/other series |
| `started_at`, `completed_at` | Request evidence scope timestamps in UTC |
| `http_status` | Received integer status, or null when no status is available |
| `failure_category` | null, `timeout`, `http_error`, `network_error`, `invalid_response`, or `no_observations` |
| `latest_received_observation_date` | Latest parsed observation in the received response before report cutoff/limit filtering, or null |
| `parsed_observation_count` | Parsed observation count before filtering, or null when unavailable |
| `response_byte_count`, `response_sha256` | Full public response byte count and SHA-256, or null |
| `body_retained`, `body_truncated`, `body_file` | Body availability, whether it exceeds 2 MiB, and fixed `response.bin` basename or null |

`latest_received_observation_date` is **not** the business-selected observation date. For example, a response may contain tomorrow's observation while report filtering still selects today's. Missing target/prior Treasury observations can therefore return no usable curve despite a successful HTTP/parse record. Business availability remains in the report's existing `source_status` and fact observation dates.

Authenticated FRED evidence records only fixed endpoint/series identities, timings, HTTP/failure status and sanitized parsed observation date/count. Its raw response body, byte count and hash are never retained. Request URLs, query parameters, headers, exception text and credentials are never serialized. Public body retention requires HTTP 200, the approved final HTTPS origin/path (Treasury's monthly CSV or FRED's graph CSV), no URL user information, default/443 port and the expected CSV header. Redirects to other destinations, error responses and malformed CSV retain no body, byte count or hash. This eligibility check affects recording only; original source selection and parsing stay unchanged. Bodies are retained only in this private evidence tree, never in report/publication payloads. The full public response hash covers all received bytes even when only its first 2 MiB is retained.

Recording errors emit only `source acquisition evidence unavailable` on stderr. A request-recording error marks completion `evidence_complete: false` when completion remains writable. Recorder errors preserve the original report/fetch outcome; evidence loss must be investigated separately. A full disk or abrupt termination can leave partial directories/files, which readers must reject. There is no automatic retry or repair.

Offline regression coverage is in `tests/daily_report/test_source_acquisition.py`, with existing Treasury, macro cutoff and shared FRED tests. Production activation requires selecting a release containing this provider change and explicitly configuring its private root; Deploy remains owner of service selection, historical scanning and operations summaries.

## First scheduled-run acceptance (pending)

Offline regressions establish the recorder's behavior under controlled inputs. They do not establish that a real scheduled run has produced or retained matching evidence. After the next normal scheduled run, inspect existing private records without triggering an additional generation, publication, delivery or acquisition:

- Verify the selected installed provider revision and the attempt's report date, identifier, UTC start/completion times and outcome. Interrupted attempts remain distinguishable from completed attempts.
- For a successful generation, compare `generated_report.sha256` with the exact retained generated report bytes, and check its `run_id` and `content_hash` against that report. Keep generation separate from later validation, promotion, website publication and message delivery.
- Inspect actual request results: endpoint/series identities, HTTP status or fixed failure category, parsed observation count and latest received observation date. Compare the business-selected date in the report separately; an old received observation does not become fresh because a request succeeded.
- Check the private directory/file permissions and bounded record/body sizes. Authenticated FRED requests must contain no body, response hash, byte count, URL, headers, parameters or exception text. Public body retention must satisfy the approved final destination, status and CSV-header checks.
- Confirm no extra request, retry, business job, publication or message was introduced by observation, and that the existing source preference, cutoff and fallback behavior is unchanged.
- If a real failure occurs, verify that evidence failure is visible through the fixed warning/incomplete marker while the original report outcome remains intact. Failed generation must not bind a stale report; absent or malformed linkage stays unestablished. Do not induce a production failure merely to complete this check; use the offline regressions for failure injection.
- Archive the observed source revision, exact hashes, UTC times, outcomes and any unverified items in private operational evidence. Keep this acceptance pending until those real observations are available; do not rewrite older records to fill gaps.
