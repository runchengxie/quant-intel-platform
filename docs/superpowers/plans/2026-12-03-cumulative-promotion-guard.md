# Cumulative Promotion Guard Implementation Plan

> **For agentic workers:** Use systematic debugging, TDD and verification before completion. Root owns Git and validation.

**Goal:** Stop the reporting legacy promoter from replacing cumulative owner metadata with a short staged manifest, including negative refreshes over retained data.

**Architecture:** Detect a cumulative destination before any replacement. Fail closed with an explicit owner-publication-required receipt. Owner candidate materialization is separate and does not authorize implicit publication or a fallback writer.

**Spec:** Workspace retained research-admission exploration DESIGN.md, section 1.

- [ ] Reproduce one staged day over two prior dates and an empty target over retained data; assert destination bytes unchanged.
- [ ] Add a bounded boundary check before positive or negative promotion; no cumulative totals or owner logic duplicated.
- [ ] Preserve complete-window replacement and empty-destination compatibility.
- [ ] Run focused regressions, full repository gate and required public CI; commit/PR normally.

Current aliases, production data and unrelated consumers are outside test writes. No source import from the market-data owner and no automatic production activation.

Independent review repair: inspect every destination entry using bounded scandir, reject linked directories/special entries and linked destination ancestors before resolution. Both review regressions observed failing before the fix. Seven guard tests, touched Ruff/ty and diff checks pass in the locked task environment. No Git operations.
