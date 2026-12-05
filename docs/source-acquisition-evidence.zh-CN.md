# Treasury 与 FRED 采集证据

[English page](source-acquisition-evidence.md)

将 `DAILY_REPORT_ACQUISITION_ROOT` 设为绝对私有目录，可保留实时 `dm daily-report` 的采集证据。父目录必须已存在；证据根目录不存在时由记录器创建。这项诊断功能默认关闭，不增加网络请求，不改变超时、来源优先级、观测日期截止规则、报告 schema 或发布决策。本次源码变更本身不会启用生产记录。

应选择项目数据根目录下的稳定路径，放在报告 `--out` 和源码检出目录之外。根目录、日期目录及 attempt 目录须属于当前用户，且不允许组用户和其他用户访问。新目录权限为 `0700`，文件为 `0600`。记录器拒绝路径中的符号链接，通过目录描述符和独占、禁止跟随链接的方式创建文件，不打开已有文件写入，不替换已有文件或硬链接。这保障记录器的写入边界，不能阻止文件所有者事后修改文件。

## 目录契约

```text
ROOT/YYYY-MM-DD/ATTEMPT_UUID32HEX/
  attempt-start.json
  attempt.json
  requests/REQUEST_UUID32HEX/
    record.json
    response.bin           # 仅限公开、无需认证的端点
```

日期采用报告的纽约市场日期。每次运行和每次请求均使用新的 32 位小写十六进制 UUID。不可变的 `attempt-start.json` 包含 `schema_version: market_intel.source_acquisition_attempt.v1`、`attempt_id`、`report_date` 和 `started_at`。完成时另写不可变 `attempt.json`，在这些字段之外增加 `completed_at`、`outcome`（`succeeded` 或 `failed`）和布尔值 `evidence_complete`。时间均为带 `+00:00` 的 UTC ISO 8601 格式。缺少完成记录表示仍在运行或已中断，不能据此认定没有发生采集。成功只代表报告组装完成，不代表投递或发布完成。

报告组装成功时，完成记录可增加可选的 `generated_report` 对象，包含 `sha256`（已写入 `daily_report.json` 的精确字节 SHA-256，含序列化器末尾换行）、`content_hash`（64 位小写十六进制字符）和 `run_id`（`daily-YYYY-MM-DD`，日期须与 attempt 一致）。这是私有的采集与生成文件关联，不代表报告已通过校验、获准接纳、完成发布或投递。旧完成记录没有此对象时仍然有效，只是尚未建立文件关联。

生成器仅在报告写入成功之后记录关联，并验证文件为普通文件、只有一个硬链接、不为符号链接、大小不超过 2 MiB，且内容与本次运行序列化出的报告精确一致。文件缺失、被替换或残留旧内容、身份格式错误和检查失败时，不记录关联，标记 `evidence_complete: false`，输出原有固定提示，但不让报告生成失败。运行失败时始终不写关联，即使输出目录中还留有之前的报告。不会改写旧 attempt，也不单凭时间推断关联。

每个 attempt 最多记录 64 个请求；每份 JSON 最多 16 KiB；每份保留的响应正文最多 2 MiB。不创建 latest 指针，也不自动清理；保留策略由运维负责。读取方应只扫描指定日期，限制 attempt 数量，拒绝格式错误或不完整的记录，不能把证据缺失解释为未发生请求。

## 请求契约

`record.json` 的 `schema_version` 为 `market_intel.source_acquisition.v1`，字段如下：

| 字段 | 含义 |
| --- | --- |
| `attempt_id`、`request_id`、`report_date` | 与所在目录及 attempt 一致 |
| `source` | `treasury` 或 `fred` |
| `endpoint` | `treasury_csv`、`fred_authenticated` 或 `fred_public_csv` |
| `series_id` | 获准记录的报告 FRED 序列标识；Treasury 或其他序列为 null |
| `started_at`、`completed_at` | 请求证据记录范围的 UTC 时间 |
| `http_status` | 收到的整数 HTTP 状态码；无法获取时为 null |
| `failure_category` | null、`timeout`、`http_error`、`network_error`、`invalid_response` 或 `no_observations` |
| `latest_received_observation_date` | 在报告截止日期或条数筛选之前，响应中最新的已解析观测日期；无法获取时为 null |
| `parsed_observation_count` | 筛选前的已解析观测数；无法获取时为 null |
| `response_byte_count`、`response_sha256` | 公开响应完整字节数和 SHA-256；否则为 null |
| `body_retained`、`body_truncated`、`body_file` | 是否保留正文、是否超过 2 MiB，以及固定文件名 `response.bin` 或 null |

`latest_received_observation_date` **不等于**业务最终选用的观测日期。例如响应含有明日数据，报告仍按原规则选用今日数据。Treasury 请求即使 HTTP 和解析成功，也可能因缺少目标日或前一交易日而没有可用收益率曲线。业务可用性仍以报告原有的 `source_status` 和事实观测日期为准。

FRED 认证端点只记录固定来源和序列标识、时间、HTTP/失败状态，以及清洗后的观测日期和数量；不保留原始正文、字节数或哈希。不序列化请求 URL、查询参数、请求头、异常文本或凭据。公开正文只有在 HTTP 200、最终 HTTPS 来源及路径属于 Treasury 月度 CSV 或 FRED graph CSV、URL 无用户信息、端口为默认或 443、且 CSV 表头符合预期时才保留。跳转到其他地址、错误响应或 CSV 格式不符时，均不保留正文、字节数或哈希。这项资格判断只影响记录，不改变原有来源选择和解析。正文只保留在私有证据目录，不进入报告或公开发布载荷。即使正文只保留前 2 MiB，其哈希仍覆盖收到的完整公开响应。

记录失败只向 stderr 输出固定提示 `source acquisition evidence unavailable`。请求记录失败时，若完成记录仍可写入，则标记 `evidence_complete: false`。记录器错误不改变原有报告或采集结果；证据丢失需要另行排查。磁盘写满或运行突然中断可能留下不完整目录或文件，读取方必须拒绝。不自动重试或修复。

离线回归位于 `tests/daily_report/test_source_acquisition.py`，并同时保留现有 Treasury、宏观截止日期和共享 FRED 测试。生产启用需要选用包含此变更的 provider release 并显式配置私有根目录；服务版本选择、历史扫描和运维摘要仍由 Deploy 负责。

## 首次定时运行验收（待完成）

离线回归只能证明受控输入下的记录行为，不能证明真实定时运行已生成并保留匹配证据。下一次正常定时运行结束后，只读检查已有私有记录，不为验收另行触发报告生成、发布、投递或数据采集：

- 核对实际选用的已安装 provider 版本，以及 attempt 的报告日期、标识、UTC 开始和完成时间、结果。已中断运行须与已完成运行区分。
- 生成成功时，将 `generated_report.sha256` 与保留的生成报告精确字节比较，再核对报告中的 `run_id` 和 `content_hash`。报告生成与后续校验、接纳、网站发布、消息投递仍分别判断。
- 检查真实请求结果：端点和序列标识、HTTP 状态码或固定失败分类、已解析观测数量、最新收到的观测日期。另行比较报告最终选用的日期；请求成功不会让旧观测变成新数据。
- 检查私有目录和文件权限、记录及正文大小上限。FRED 认证请求不得保留正文、响应哈希、字节数、URL、请求头、参数或异常文本。公开正文保留须符合最终地址、状态码及 CSV 表头限制。
- 确认观察过程没有新增请求、重试、业务任务、发布或消息，既有来源优先级、截止日期和回退行为未变。
- 若真实运行发生失败，检查固定提示或不完整标记是否揭示证据丢失，同时原报告结果保持不变。生成失败不得关联旧报告；关联缺失或格式错误时仍视为尚未建立。不要为了验收在生产制造故障，故障注入由离线回归完成。
- 在私有运维证据中归档观测到的源码版本、精确哈希、UTC 时间、结果和尚未核实的项目。真实观测尚未到齐时，验收保持待完成；不得改写旧记录来填补空缺。
