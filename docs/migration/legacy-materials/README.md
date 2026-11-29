# Historical link resolution

The November 2026 structural audit reported 5 missing local link occurrences in this repository, resolving to 3 distinct repository-relative targets. Repeated references are counted separately. This guide supplies source-aware navigation while retaining the legacy snapshot bytes.

Use the immutable source links below when reading an old snapshot. Access to private source repositories requires permission. A source path verified in a Git tree establishes file identity and availability at that revision. It does not establish that a current API or data contract has the same behavior.

## Evidence classes

- `exact-source` links to the original target at the recorded migration source commit.
- `exact-gitlink-source` follows a historical workspace gitlink at its recorded commit, without initializing submodules.
- `historical-root-document` corrects a document-relative reference that was already broken in the archived execution tree. The destination is the matching root document at the same source commit.
- `related-archive-only` offers the same path in a different retained historical snapshot. The original local-only commit is unavailable, so byte or semantic identity is unknown.
- `verified-local-relocation` repairs an editable HK note to its preserved configuration or historical documentation.
- `unresolved` retains an original reference because an exact destination has not been established.

## Target inventory

Paths in the first column are relative to the listed legacy family root. For HK reading copies, they retain the original link spelling. Counts cover the audit baseline, including links repaired since then.

| Family | Original target | Occurrences | Historical destination | Evidence |
| --- | --- | ---: | --- | --- |
| `quant-intel-platform-private` | `docs/web-dashboard.md` | 2 | [source](https://github.com/runchengxie/quant-intel-platform-private/blob/c75b4b83094a61376deb252127e0b706ca06fffa/docs/web-dashboard.md) | `exact-source` |
| `quant-intel-platform-private` | `docs/scoring.md` | 2 | [source](https://github.com/runchengxie/quant-intel-platform-private/blob/c75b4b83094a61376deb252127e0b706ca06fffa/docs/scoring.md) | `exact-source` |
| `quant-intel-platform-private` | `docs/ta-methodology.md` | 1 | [source](https://github.com/runchengxie/quant-intel-platform-private/blob/c75b4b83094a61376deb252127e0b706ca06fffa/docs/ta-methodology.md) | `exact-source` |

## Provenance and limits

Source revisions follow the historical-materials manifest and repository inventory. Each source target was checked against the complete Git tree at the recorded immutable revision. Historical workspace destinations additionally use the gitlink recorded in the workspace tree. The original local-only data snapshot remains unavailable. Unresolved rows need source history or retained artifact evidence before further correction.
