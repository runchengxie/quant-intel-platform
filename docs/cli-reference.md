# CLI 参考

[English page](cli-reference.en.md)

本文件由 `project_tools/update_cli_help.py` 自动生成，覆盖 `dm` 命令和公开内容包传输命令。完整 CI 门禁会校验本文件是否与 `dm --help` 的输出保持一致。`marketops` 与 `a-share-daily` 的子命令结构请以各自 `--help` 为准（例如 `marketops tushare --help`、`a-share-daily --help`）。

<!-- cli-help:start -->
```text
$ dm --help
usage: dm [-h] {run,fetch,score,digest,dashboard,state-panel,btc,style-replica,report-window,market-facts,market-events,daily-report,research,metal-sample,us-briefing-preview} ...

Daily Messenger CLI

positional arguments:
  {run,fetch,score,digest,dashboard,state-panel,btc,style-replica,report-window,market-facts,market-events,daily-report,research,metal-sample,us-briefing-preview}
    run                 Run ETL, scoring, and digest sequentially
    fetch               Run ETL only
    score               Run scoring only
    digest              Render digest only
    dashboard           Build static market intelligence dashboard
    state-panel         Build dashboard market-state panel from public sources
    btc                 BTC monitoring helpers
    style-replica       Generate the internal-only legacy StyleReplica report
    report-window       Calculate a fixed report news window offline
    market-facts        Build normalized market facts
    market-events       Build normalized market events
    daily-report        Build validated market daily report
    research            Create a private web research draft
    metal-sample        Save private timestamped metal references
    us-briefing-preview
                        Validate and preview a reviewed U.S. market briefing
                        bundle without sending

options:
  -h, --help            show this help message and exit

$ dm run --help
usage: dm run [-h] [--date DATE] [--force-fetch] [--force-score] [--degraded] [--strict] [--disable-throttle]

options:
  -h, --help          show this help message and exit
  --date DATE         Override trading day (YYYY-MM-DD)
  --force-fetch       Force refresh ETL step
  --force-score       Force recompute scoring step
  --degraded          Render digest in degraded mode
  --strict            Enable STRICT mode during scoring
  --disable-throttle  Disable network throttling helpers

$ dm fetch --help
usage: dm fetch [-h] [--date DATE] [--force] [--disable-throttle]

options:
  -h, --help          show this help message and exit
  --date DATE         Override trading day (YYYY-MM-DD)
  --force             Force refresh ETL step
  --disable-throttle  Disable network throttling helpers

$ dm score --help
usage: dm score [-h] [--date DATE] [--force] [--strict]

options:
  -h, --help   show this help message and exit
  --date DATE  Override trading day (YYYY-MM-DD)
  --force      Force recompute scoring
  --strict     Enable STRICT mode

$ dm digest --help
usage: dm digest [-h] [--date DATE] [--degraded]

options:
  -h, --help   show this help message and exit
  --date DATE  Override trading day (YYYY-MM-DD)
  --degraded   Render in degraded mode

$ dm dashboard --help
usage: dm dashboard [-h] [--out OUT] [--state-panel STATE_PANEL] [--snapshot-dir SNAPSHOT_DIR] [--no-payload-json]

options:
  -h, --help            show this help message and exit
  --out OUT             Output HTML path (default: out/web_dashboard.html)
  --state-panel STATE_PANEL
                        Optional CSV with market-state proxy columns
  --snapshot-dir SNAPSHOT_DIR
                        Directory containing latest snapshot JSON files
  --no-payload-json     Do not write web_dashboard_payload.json next to the
                        HTML file

$ dm state-panel --help
usage: dm state-panel [-h] [--out OUT] [--period PERIOD] [--start START] [--include-breadth] [--breadth-mode {sample,full}] [--timeout TIMEOUT] [--min-rows MIN_ROWS]

options:
  -h, --help            show this help message and exit
  --out OUT             Output CSV path (default: out/market_state_panel.csv)
  --period PERIOD       yfinance lookback period when --start is not set
                        (default: 10y)
  --start START         Start date for historical sources (YYYY-MM-DD)
  --include-breadth     Also fit SPX/NDX 20/50/200D breadth
  --breadth-mode {sample,full}
                        Use core sample constituents or full current public
                        constituents (default: sample)
  --timeout TIMEOUT     HTTP timeout in seconds (default: 20)
  --min-rows MIN_ROWS   Fail when fewer effective rows are produced (default:
                        30)

$ dm btc --help
usage: dm btc [-h] {init-history,fetch,report} ...

positional arguments:
  {init-history,fetch,report}
    init-history        一次性下载 Binance 日度压缩包并合并为 Parquet
    fetch               增量刷新 Binance/Kraken/Bitstamp K 线并写入 Parquet
    report              生成 BTC Markdown 日报

options:
  -h, --help            show this help message and exit

$ dm style-replica --help
usage: dm style-replica [-h] [--positions POSITIONS] [--date DATE] [--user-id USER_ID] [--dry-run] [--internal-only]

options:
  -h, --help            show this help message and exit
  --positions POSITIONS
                        Path to positions CSV
  --date DATE           Signal date YYYYMMDD (default: today)
  --user-id USER_ID     Internal Feishu open_id; must match
                        STYLE_REPLICA_INTERNAL_FEISHU_USER_ID
  --dry-run             Print instead of sending
  --internal-only       Acknowledge that this legacy report may only go to the
                        internal allowlist

$ market-pack-site-content --help
usage: market-pack-site-content [-h] --root ROOT --created-at CREATED_AT --producer-revision PRODUCER_REVISION --output OUTPUT --receipt RECEIPT

Pack indexed public reports with measured installed VCS provenance.

options:
  -h, --help            show this help message and exit
  --root ROOT           Input root containing artifacts/public
  --created-at CREATED_AT
                        Fixed UTC timestamp reused for retries
  --producer-revision PRODUCER_REVISION
                        Installed immutable 40-character Git revision
  --output OUTPUT       New external destination; never replaced
  --receipt RECEIPT     New external JSON receipt path

$ market-verify-site-content --help
usage: market-verify-site-content [-h] --bundle BUNDLE --sha256 SHA256 --expected-producer-revision EXPECTED_PRODUCER_REVISION --output OUTPUT --receipt RECEIPT

Verify exact public bundle bytes and materialize a new artifacts/public root.

options:
  -h, --help            show this help message and exit
  --bundle BUNDLE
  --sha256 SHA256       Expected exact archive byte digest
  --expected-producer-revision EXPECTED_PRODUCER_REVISION
                        Expected and installed immutable Git revision
  --output OUTPUT       New external destination; never replaced
  --receipt RECEIPT     New external JSON receipt path

$ market-pack-site-transfer --help
usage: market-pack-site-transfer [-h] --expected-producer-revision EXPECTED_PRODUCER_REVISION --base BASE --base-sha256 BASE_SHA256 --output OUTPUT --receipt RECEIPT --target TARGET --target-sha256 TARGET_SHA256

Pack a verified exact target as hash-deduplicated transfer v1.

options:
  -h, --help            show this help message and exit
  --expected-producer-revision EXPECTED_PRODUCER_REVISION
  --base BASE
  --base-sha256 BASE_SHA256
  --output OUTPUT       New archive path; never replaced
  --receipt RECEIPT     New JSON receipt path
  --target TARGET
  --target-sha256 TARGET_SHA256

$ market-materialize-site-transfer --help
usage: market-materialize-site-transfer [-h] --expected-producer-revision EXPECTED_PRODUCER_REVISION --base BASE --base-sha256 BASE_SHA256 --output OUTPUT --receipt RECEIPT --transfer TRANSFER --transfer-sha256 TRANSFER_SHA256

Materialize the exact original canonical target ZIP and receipt.

options:
  -h, --help            show this help message and exit
  --expected-producer-revision EXPECTED_PRODUCER_REVISION
  --base BASE
  --base-sha256 BASE_SHA256
  --output OUTPUT       New archive path; never replaced
  --receipt RECEIPT     New JSON receipt path
  --transfer TRANSFER
  --transfer-sha256 TRANSFER_SHA256

$ market-inspect-site-transfer --help
usage: market-inspect-site-transfer [-h] --expected-producer-revision EXPECTED_PRODUCER_REVISION --transfer TRANSFER --transfer-sha256 TRANSFER_SHA256

Inspect a bounded verified transfer envelope as JSON.

options:
  -h, --help            show this help message and exit
  --expected-producer-revision EXPECTED_PRODUCER_REVISION
  --transfer TRANSFER
  --transfer-sha256 TRANSFER_SHA256
```
<!-- cli-help:end -->

## Agent 只读日报入口

`quant-market-brief --input <daily_report.json> --manifest <publication.json>
--expected-date <YYYY-MM-DD>` 校验现有公开日报并输出 JSON。新闻修订还需
`--previous-report <immutable-parent.json>`。详见 [使用说明](agent-market-brief.md)。

`quant-research-review --help` 提供两份日报的只读比较入口。
详见[比较规则](agent-research-review.md)。

公开快照传输：market-pack-site-content --help 与 market-verify-site-content --help。参阅[内容包文档](publication/site-content-bundles.zh-CN.md)。

增量传输：`market-pack-site-transfer --help`、`market-inspect-site-transfer --help` 和 `market-materialize-site-transfer --help`。参阅[完整字节还原契约](publication/site-content-transfers.zh-CN.md)。
