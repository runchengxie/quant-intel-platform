# Source acquisition evidence implementation plan

> Execute this bounded provider change in its task worktree; root coordinates independent review and deployment.

**Goal:** Retain private immutable Treasury/FRED request evidence without changing report selection.

**Architecture:** A context-local optional recorder writes date-partitioned immutable request records outside report outputs. Fetchers annotate existing requests; the pipeline records attempt completion even on assembly failure. Authenticated responses never enter retained byte/hash fields.

**Spec:** [Source acquisition contract](../../source-acquisition-evidence.md)

**Constraints:** No new requests, timeout changes, cutoff changes, fallback changes, report schema changes, latest pointers or deletion. Explicit `DAILY_REPORT_ACQUISITION_ROOT` enables recording. Records use private directories/files and refuse symlink traversal.

- [x] Write failing recorder/privacy/pipeline tests and verify failure.
- [x] Implement bounded private recorder and instrument existing request paths.
- [x] Preserve pipeline success/failure outcomes and test failure isolation.
- [x] Document exact scanner contract in English and Chinese.
- [x] Run focused regressions, full repository gates and dependency audit; record actual results.
- [x] Independent review and local commit only; root owns remote operations and production activation.

Independent review fixes: warning stream failures preserve the report exception; public byte retention requires an approved final origin/path, HTTP 200 and expected CSV header; supplementary header inspection runs only inside guarded recording. Offline regressions cover these boundaries.

Validation on 2026-12-05: 61 focused provider tests passed; final `project_tools/check_all.py --scope all` passed with 1,870 tests and 73.88% total coverage. Lint, formatting, CLI help, type checks, maintainability/PLR ratchets, package coverage and Bash syntax passed. ShellCheck and shfmt were unavailable and skipped by the owner gate. Strict locked development-dependency audit found no known vulnerabilities. No production generation, delivery or service mutation was performed.
