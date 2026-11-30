# Incremental site content transfer v1

[Chinese version](site-content-transfers.zh-CN.md)

Transfer v1 sends unique target content hashes absent from one exact complete
base. Materialization reproduces the original canonical v1 target ZIP and receipt
byte for byte. Existing [complete bundles](site-content-bundles.md) remain the
publication and rollback artifacts. This provider performs no network writes.

Install the immutable target producer revision, then use external paths:

```bash
market-pack-site-transfer \
  --base "$BASE_ZIP" --base-sha256 "$BASE_SHA256" \
  --target "$TARGET_ZIP" --target-sha256 "$TARGET_SHA256" \
  --expected-producer-revision "$PRODUCER_REVISION" \
  --output "$TRANSFER_ZIP" --receipt "$TRANSFER_RECEIPT"
market-inspect-site-transfer \
  --transfer "$TRANSFER_ZIP" --transfer-sha256 "$TRANSFER_SHA256" \
  --expected-producer-revision "$PRODUCER_REVISION"
market-materialize-site-transfer \
  --base "$BASE_ZIP" --base-sha256 "$BASE_SHA256" \
  --transfer "$TRANSFER_ZIP" --transfer-sha256 "$TRANSFER_SHA256" \
  --expected-producer-revision "$PRODUCER_REVISION" \
  --output "$MATERIALIZED_ZIP" --receipt "$TARGET_RECEIPT"
```

Output and receipt paths must be new and must not overlap inputs or each other.
Inspection prints one canonical JSON envelope. Pack/materialize print their JSON
receipt. Receipts are canonical UTF-8 JSON followed by one newline.

The envelope contains exactly:

- `schema_version`: `market_intel.site_content_transfer.v1`.
- `base_archive_sha256` and `target_archive_sha256`: exact complete ZIP hashes.
- `target_manifest`: the complete original v1 manifest, including installed
  producer identity, creation time and every target path/length/hash.
- `target_receipt`: the original complete v1 receipt object.
- `payloads`: sorted unique `{sha256, bytes}` records for hashes absent from base.

ZIP entries are `manifest.json`, then sorted `blobs/<sha256>`. Bytes shared by
multiple paths are sent once. A rename reuses bytes by hash; deletion is absence
from the complete target inventory. Same-name changed bytes require a new hash.
A zero-change transfer has no blobs. Payloads redundant with base or absent from
target are rejected. There is no unbounded delta chain or global historical cache.

The transfer receipt contains `schema_version`
`market_intel.site_content_transfer_receipt.v1`, `transfer_sha256`,
`base_archive_sha256`, `target_archive_sha256`, `bundle_id`, `producer_revision`.
It is separate from the unchanged target receipt. Public schema:
[site_content_transfer.v1.schema.json](https://github.com/runchengxie/quant-intel-platform/blob/main/schemas/public/site_content_transfer.v1.schema.json).

The base hash comes from trusted publication context. Its original embedded
producer is data used for structural verification, never an instruction to install
or execute another producer. The target must match the measured installed VCS
producer. Both complete inputs undergo canonical ZIP, hash and public semantic
validation. Materialization runs these gates and compares the exact target ZIP
hash before promoting any output. Inspection validates the envelope and blobs but
cannot establish base availability or target semantic eligibility on its own.

Transfer ZIP metadata is the same stored-only deterministic format as complete
bundles. Limits are 70 MiB wire archive, 6 MiB envelope, 4096 blobs, 16 MiB per
blob and 256 MiB expanded blobs. Complete archive limits still apply. Duplicate
JSON keys/members, traversal, unsafe metadata, compressed bombs, unindexed bytes,
trailing bytes, wrong/missing bases and mismatched target hashes fail closed.

Pages/Deploy own immutable remote base references, expected-parent binding,
Release persistence and admission. Persist and remotely verify the original
complete ZIP and receipt before deployment; a failed deployment does not admit a
new parent. Full-upload fallback is explicit. This contract does not activate
production or authorize replacing retained historical receipts.
