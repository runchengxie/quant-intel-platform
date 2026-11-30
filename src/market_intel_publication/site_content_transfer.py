"""Versioned, hash-deduplicated transport of exact canonical v1 content archives."""

from __future__ import annotations

import io
import tempfile
import zipfile
from dataclasses import asdict
from pathlib import Path

from market_intel_publication import site_content_codec as codec
from market_intel_publication import site_content_contract as contract
from market_intel_publication.site_content_validation import validate_public_snapshot

SCHEMA = "market_intel.site_content_transfer.v1"
RECEIPT_SCHEMA = "market_intel.site_content_transfer_receipt.v1"
MAX_MANIFEST_BYTES = 3 * contract.MAX_MANIFEST_BYTES
MAX_TRANSFER_BYTES = contract.MAX_ARCHIVE_BYTES + MAX_MANIFEST_BYTES


def _read_bytes(path: Path, sha256: str, limit: int) -> bytes:
    contract.hex_digest(sha256)
    raw = contract.source_file(path, path.parent, limit)
    if contract.digest(raw) != sha256:
        raise ValueError("archive digest mismatch")
    return raw


def _semantic(manifest: dict, payload: dict[str, bytes]) -> None:
    with tempfile.TemporaryDirectory(prefix="site-transfer-verify-") as work:
        public = Path(work) / "artifacts/public"
        for name, raw in payload.items():
            path = public / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        validate_public_snapshot(public, created_at_utc=manifest["created_at_utc"])


def _complete(path: Path, sha256: str, producer: dict | None) -> tuple[dict, dict[str, bytes]]:
    raw = _read_bytes(path, sha256, contract.MAX_ARCHIVE_BYTES)
    try:
        if producer is None:
            # The caller pins the complete base bytes. Its producer is data only;
            # never install or execute anything selected by this embedded identity.
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                info = archive.getinfo("manifest.json")
                codec._member(info)
                if info.file_size > contract.MAX_MANIFEST_BYTES:
                    raise ValueError("manifest size limit exceeded")
                producer = contract.read_json(archive.read(info))["producer"]
        manifest, payload = codec._read_archive(raw, producer)
    except (
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        RuntimeError,
        NotImplementedError,
        KeyError,
    ) as exc:
        raise ValueError("invalid complete archive") from exc
    _semantic(manifest, payload)
    return manifest, payload


def _wire(manifest: dict, blobs: dict[str, bytes]) -> bytes:
    encoded = contract.canonical(manifest)
    if len(encoded) > MAX_MANIFEST_BYTES:
        raise ValueError("transfer manifest size limit exceeded")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED, allowZip64=False) as archive:
        for name, raw in [
            ("manifest.json", encoded),
            *[(f"blobs/{key}", blobs[key]) for key in sorted(blobs)],
        ]:
            info = zipfile.ZipInfo(name, date_time=contract.ZIP_TIME)
            info.create_system = 3
            info.external_attr = contract.ZIP_MODE
            archive.writestr(info, raw)
    raw = stream.getvalue()
    if len(raw) > MAX_TRANSFER_BYTES:
        raise ValueError("transfer size limit exceeded")
    return raw


def _envelope(value: dict, producer: dict) -> tuple:
    contract.exact(
        value,
        "schema_version base_archive_sha256 target_archive_sha256 target_manifest target_receipt payloads",
    )
    if value["schema_version"] != SCHEMA:
        raise ValueError("unsupported transfer schema")
    contract.hex_digest(value["base_archive_sha256"])
    contract.hex_digest(value["target_archive_sha256"])
    records = contract.manifest_files(value["target_manifest"], producer)
    expected = asdict(codec._receipt(value["target_manifest"], b"", producer))
    expected["archive_sha256"] = value["target_archive_sha256"]
    if contract.canonical(value["target_receipt"]) != contract.canonical(expected):
        raise ValueError("target receipt mismatch")
    rows = value["payloads"]
    if not isinstance(rows, list) or len(rows) > contract.MAX_FILES:
        raise ValueError("transfer payload count limit exceeded")
    inventory = {row.sha256: row.bytes for row in records}
    hashes = []
    for row in rows:
        contract.exact(row, "sha256 bytes")
        key = contract.hex_digest(row["sha256"])
        if type(row["bytes"]) is not int or inventory.get(key) != row["bytes"]:
            raise ValueError("payload absent from target inventory or size mismatch")
        hashes.append(key)
    if hashes != sorted(set(hashes)):
        raise ValueError("duplicate or unsorted payload hashes")
    return records


def _read_transfer(raw: bytes, producer: dict) -> tuple[dict, dict[str, bytes]]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            if not 1 <= len(infos) <= contract.MAX_FILES + 1:
                raise ValueError("transfer ZIP member count limit exceeded")
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                raise ValueError("duplicate transfer ZIP member")
            for index, info in enumerate(infos):
                codec._member(info)
                limit = MAX_MANIFEST_BYTES if index == 0 else contract.MAX_FILE_BYTES
                if info.file_size > limit:
                    raise ValueError("transfer ZIP member size limit exceeded")
            if sum(info.file_size for info in infos[1:]) > contract.MAX_EXPANDED_BYTES:
                raise ValueError("transfer expanded size limit exceeded")
            if infos[0].filename != "manifest.json":
                raise ValueError("missing transfer manifest")
            manifest = contract.read_json(archive.read(infos[0]))
            _envelope(manifest, producer)
            if [info.filename for info in infos] != [
                "manifest.json",
                *["blobs/" + row["sha256"] for row in manifest["payloads"]],
            ]:
                raise ValueError("duplicate, unindexed or reordered transfer members")
            blobs = {}
            for row in manifest["payloads"]:
                blob = archive.read("blobs/" + row["sha256"])
                if len(blob) != row["bytes"] or contract.digest(blob) != row["sha256"]:
                    raise ValueError("transfer payload digest or size mismatch")
                blobs[row["sha256"]] = blob
    except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, NotImplementedError) as exc:
        raise ValueError("invalid transfer ZIP") from exc
    if _wire(manifest, blobs) != raw:
        raise ValueError("noncanonical transfer ZIP")
    return manifest, blobs


def _write(output: Path, raw: bytes) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".site-transfer-", dir=output.parent) as work:
        staged = Path(work) / "output"
        staged.write_bytes(raw)
        output.hardlink_to(staged)


def pack_site_transfer(
    base: tuple[Path, str],
    target: tuple[Path, str],
    output: Path,
    *,
    expected_producer_revision: str,
) -> dict:
    """Verify complete inputs and send only unique content hashes absent from base."""
    base_path, base_sha256 = base
    target_path, target_sha256 = target
    output = codec.new_output(output, (base_path, target_path))
    producer = codec.installed_producer(expected_producer_revision)
    _, old = _complete(base_path, base_sha256, None)
    manifest, payload = _complete(target_path, target_sha256, producer)
    old_hashes = {contract.digest(raw) for raw in old.values()}
    blobs = {
        contract.digest(raw): raw
        for raw in payload.values()
        if contract.digest(raw) not in old_hashes
    }
    envelope = {
        "schema_version": SCHEMA,
        "base_archive_sha256": base_sha256,
        "target_archive_sha256": target_sha256,
        "target_manifest": manifest,
        "target_receipt": asdict(
            codec._receipt(
                manifest,
                _read_bytes(target_path, target_sha256, contract.MAX_ARCHIVE_BYTES),
                producer,
            )
        ),
        "payloads": [{"sha256": key, "bytes": len(blobs[key])} for key in sorted(blobs)],
    }
    raw = _wire(envelope, blobs)
    _write(output, raw)
    return {
        "schema_version": RECEIPT_SCHEMA,
        "transfer_sha256": contract.digest(raw),
        "base_archive_sha256": base_sha256,
        "target_archive_sha256": target_sha256,
        "bundle_id": manifest["bundle_id"],
        "producer_revision": expected_producer_revision,
    }


def inspect_site_transfer(
    transfer: Path, transfer_sha256: str, *, expected_producer_revision: str
) -> dict:
    """Return a bounded validated envelope without extracting or executing content."""
    producer = codec.installed_producer(expected_producer_revision)
    manifest, _ = _read_transfer(
        _read_bytes(transfer, transfer_sha256, MAX_TRANSFER_BYTES), producer
    )
    return manifest


def materialize_site_transfer(
    base: tuple[Path, str],
    transfer: tuple[Path, str],
    output: Path,
    *,
    expected_producer_revision: str,
) -> contract.ContentBundleReceipt:
    """Reconstruct and verify the original target ZIP before exclusive promotion."""
    base_path, base_sha256 = base
    transfer_path, transfer_sha256 = transfer
    output = codec.new_output(output, (base_path, transfer_path))
    producer = codec.installed_producer(expected_producer_revision)
    envelope, blobs = _read_transfer(
        _read_bytes(transfer_path, transfer_sha256, MAX_TRANSFER_BYTES), producer
    )
    if envelope["base_archive_sha256"] != base_sha256:
        raise ValueError("transfer base digest mismatch")
    _, old = _complete(base_path, base_sha256, None)
    available = {contract.digest(raw): raw for raw in old.values()}
    records = contract.manifest_files(envelope["target_manifest"], producer)
    needed = {row.sha256 for row in records} - set(available)
    if set(blobs) != needed:
        raise ValueError("missing or redundant transfer payload")
    available.update(blobs)
    payload = {}
    for row in records:
        content = available[row.sha256]
        if len(content) != row.bytes or contract.digest(content) != row.sha256:
            raise ValueError("payload size or digest mismatch")
        payload[row.path] = content
    raw = codec._archive(envelope["target_manifest"], payload)
    if contract.digest(raw) != envelope["target_archive_sha256"]:
        raise ValueError("reconstructed target digest mismatch")
    _semantic(envelope["target_manifest"], payload)
    receipt = codec._receipt(envelope["target_manifest"], raw, producer)
    _write(output, raw)
    return receipt
