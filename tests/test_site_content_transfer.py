"""Exact content transfer contract and bounded hostile-input regressions."""

import importlib
import importlib.util

from tests._site_content_test_utils import REVISION, all_families, api, pack


def test_transfer_reconstructs_original_archive_and_receipt(tmp_path, monkeypatch):
    codec = api(monkeypatch)
    assert importlib.util.find_spec("market_intel_publication.site_content_transfer") is not None
    transfer = importlib.import_module("market_intel_publication.site_content_transfer")
    root = all_families(tmp_path)
    base, target = (tmp_path / "base.zip", tmp_path / "target.zip")
    original = pack(codec, root, base)
    pack(codec, root, target)
    delta = tmp_path / "delta.zip"
    packed = transfer.pack_site_transfer(
        (base, original.archive_sha256),
        (target, original.archive_sha256),
        delta,
        expected_producer_revision=REVISION,
    )
    result = transfer.materialize_site_transfer(
        (base, original.archive_sha256),
        (delta, packed["transfer_sha256"]),
        tmp_path / "materialized.zip",
        expected_producer_revision=REVISION,
    )
    assert result == original
    assert (tmp_path / "materialized.zip").read_bytes() == target.read_bytes()
    assert (
        transfer.inspect_site_transfer(
            delta, packed["transfer_sha256"], expected_producer_revision=REVISION
        )["payloads"]
        == []
    )


def test_transfer_cli_roundtrip(tmp_path, monkeypatch, capsys):
    import json
    from dataclasses import asdict

    codec = api(monkeypatch)
    assert (
        importlib.util.find_spec("market_intel_publication.site_content_transfer_cli") is not None
    )
    cli = importlib.import_module("market_intel_publication.site_content_transfer_cli")
    root = all_families(tmp_path)
    base = tmp_path / "base.zip"
    original = pack(codec, root, base)
    delta, transfer_receipt = (tmp_path / "delta.zip", tmp_path / "transfer.json")
    common = [
        "--base",
        str(base),
        "--base-sha256",
        original.archive_sha256,
        "--expected-producer-revision",
        REVISION,
    ]
    cli.pack_main(
        common
        + [
            "--target",
            str(base),
            "--target-sha256",
            original.archive_sha256,
            "--output",
            str(delta),
            "--receipt",
            str(transfer_receipt),
        ]
    )
    packed = json.loads(transfer_receipt.read_bytes())
    cli.inspect_main(
        [
            "--transfer",
            str(delta),
            "--transfer-sha256",
            packed["transfer_sha256"],
            "--expected-producer-revision",
            REVISION,
        ]
    )
    envelope = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert envelope["target_receipt"] == json.loads(codec.receipt_bytes(original))
    target, receipt = (tmp_path / "target.zip", tmp_path / "target.json")
    cli.materialize_main(
        common
        + [
            "--transfer",
            str(delta),
            "--transfer-sha256",
            packed["transfer_sha256"],
            "--output",
            str(target),
            "--receipt",
            str(receipt),
        ]
    )
    assert target.read_bytes() == base.read_bytes()
    assert json.loads(receipt.read_bytes()) == json.loads(json.dumps(asdict(original)))


def changed_pair(tmp_path, monkeypatch):
    import json

    from market_intel_publication import site_content_contract as contract
    from market_intel_publication import site_content_transfer as transfer

    codec = api(monkeypatch)
    root = all_families(tmp_path)
    base = tmp_path / "base.zip"
    original = pack(codec, root, base)
    public = root / "artifacts/public"
    history = json.loads((public / "data/market_daily_reports.json").read_bytes())
    history["reports"].pop()
    (public / "data/market_daily_reports.json").write_text(json.dumps(history))
    (public / "reports/2026-10-23-market-daily.md").write_text("Changed report bytes.\n")
    from market_intel_publication.weekly_recap_bundle import import_bundle
    from tests.test_weekly_recap_bundle import bundle

    weekly, _ = bundle(tmp_path / "new-weekly", "2026-10-30")
    import_bundle(weekly, root)
    target = tmp_path / "target.zip"
    receipt = pack(codec, root, target)
    delta = tmp_path / "delta.zip"
    packed = transfer.pack_site_transfer(
        (base, original.archive_sha256),
        (target, receipt.archive_sha256),
        delta,
        expected_producer_revision=REVISION,
    )
    return (codec, contract, transfer, base, original, target, receipt, delta, packed)


def test_changed_bytes_deletions_and_hash_reuse(tmp_path, monkeypatch):
    import json
    import zipfile

    _codec, contract, transfer, base, original, target, receipt, delta, packed = changed_pair(
        tmp_path, monkeypatch
    )
    envelope = transfer.inspect_site_transfer(
        delta, packed["transfer_sha256"], expected_producer_revision=REVISION
    )
    with zipfile.ZipFile(base) as archive:
        old = json.loads(archive.read("manifest.json"))
    with zipfile.ZipFile(target) as archive:
        new = json.loads(archive.read("manifest.json"))
    expected = {row["sha256"] for row in new["files"]} - {row["sha256"] for row in old["files"]}
    assert {row["sha256"] for row in envelope["payloads"]} == expected
    assert contract.digest(b"Changed report bytes.\n") in expected
    assert not any("2026-10-19-market-daily" in row["path"] for row in new["files"])
    png_hashes = {row["sha256"] for row in old["files"] if row["path"].endswith(".png")}
    assert png_hashes
    assert png_hashes.isdisjoint(expected)
    old_paths = {row["path"] for row in old["files"]}
    renamed_images = [
        row for row in new["files"] if row["path"].endswith(".png") and row["path"] not in old_paths
    ]
    assert renamed_images
    assert all(row["sha256"] in png_hashes for row in renamed_images)
    assert len(delta.read_bytes()) < len(target.read_bytes())
    assert (
        transfer.materialize_site_transfer(
            (base, original.archive_sha256),
            (delta, packed["transfer_sha256"]),
            tmp_path / "result.zip",
            expected_producer_revision=REVISION,
        )
        == receipt
    )
    assert (tmp_path / "result.zip").read_bytes() == target.read_bytes()


def test_base_producer_is_data_and_target_producer_is_installed(tmp_path, monkeypatch):
    from market_intel_publication import site_content_transfer as transfer

    codec = api(monkeypatch)
    root = all_families(tmp_path)
    base, target = (tmp_path / "old.zip", tmp_path / "target.zip")
    old = codec.pack_site_content(
        root, base, created_at_utc="2026-11-01T00:00:00Z", producer_revision="c" * 40
    )
    new = pack(codec, root, target)
    packed = transfer.pack_site_transfer(
        (base, old.archive_sha256),
        (target, new.archive_sha256),
        tmp_path / "delta.zip",
        expected_producer_revision=REVISION,
    )
    assert (
        transfer.materialize_site_transfer(
            (base, old.archive_sha256),
            (tmp_path / "delta.zip", packed["transfer_sha256"]),
            tmp_path / "result.zip",
            expected_producer_revision=REVISION,
        )
        == new
    )
    import pytest

    with pytest.raises(ValueError, match="producer"):
        transfer.pack_site_transfer(
            (base, old.archive_sha256),
            (base, old.archive_sha256),
            tmp_path / "rejected.zip",
            expected_producer_revision=REVISION,
        )


def test_transfer_rejects_wrong_missing_base_and_target_hash(tmp_path, monkeypatch):
    import pytest

    _codec, _contract, transfer, base, original, target, _receipt, delta, packed = changed_pair(
        tmp_path, monkeypatch
    )
    output = tmp_path / "rejected.zip"
    with pytest.raises(ValueError, match="base digest"):
        transfer.materialize_site_transfer(
            (base, "0" * 64),
            (delta, packed["transfer_sha256"]),
            output,
            expected_producer_revision=REVISION,
        )
    with pytest.raises(ValueError, match="regular file"):
        transfer.materialize_site_transfer(
            (tmp_path / "missing.zip", original.archive_sha256),
            (delta, packed["transfer_sha256"]),
            output,
            expected_producer_revision=REVISION,
        )
    with pytest.raises(ValueError, match="digest"):
        transfer.pack_site_transfer(
            (base, original.archive_sha256),
            (target, "0" * 64),
            output,
            expected_producer_revision=REVISION,
        )
    assert not output.exists()


def test_transfer_rejects_tampered_manifest_and_members(tmp_path, monkeypatch):
    import copy
    import io
    import zipfile

    import pytest

    _codec, contract, transfer, base, original, _target, _receipt, delta, _packed = changed_pair(
        tmp_path, monkeypatch
    )
    raw = delta.read_bytes()
    with zipfile.ZipFile(delta) as archive:
        envelope = contract.read_json(archive.read("manifest.json"))
        blobs = {
            row["sha256"]: archive.read("blobs/" + row["sha256"]) for row in envelope["payloads"]
        }
    candidates = []
    for field in ("base_archive_sha256", "target_archive_sha256"):
        bad = copy.deepcopy(envelope)
        bad[field] = "0" * 64
        candidates.append(transfer._wire(bad, blobs))
    bad = copy.deepcopy(envelope)
    bad["target_receipt"]["bundle_id"] = "0" * 64
    candidates.append(transfer._wire(bad, blobs))
    bad = copy.deepcopy(envelope)
    bad["target_manifest"]["files"][0]["path"] = "../secret"
    candidates.append(transfer._wire(bad, blobs))
    for mutation in (
        "duplicate",
        "traversal",
        "unindexed",
        "compressed",
        "bomb",
        "trailing",
        "blob",
    ):
        stream = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(stream, "w") as out:
            for index, info in enumerate(source.infolist()):
                content = source.read(info)
                if mutation == "compressed":
                    info.compress_type = zipfile.ZIP_DEFLATED
                if mutation == "traversal" and index == 1:
                    info.filename = "../escape"
                if mutation == "blob" and index == 1:
                    content = b"tampered"
                out.writestr(info, content)
            if mutation in ("duplicate", "unindexed"):
                if mutation == "duplicate":
                    with pytest.warns(UserWarning, match="Duplicate name"):
                        out.writestr(source.infolist()[0], b"{}")
                else:
                    out.writestr("extra", b"{}")
            if mutation == "bomb":
                out.writestr(
                    "bomb", b"0" * (contract.MAX_FILE_BYTES + 1), compress_type=zipfile.ZIP_DEFLATED
                )
        candidates.append(stream.getvalue() + (b"extra" if mutation == "trailing" else b""))
    for index, candidate in enumerate(candidates):
        path = tmp_path / f"hostile-{index}.zip"
        path.write_bytes(candidate)
        output = tmp_path / f"rejected-{index}.zip"
        with pytest.raises(ValueError):
            transfer.materialize_site_transfer(
                (base, original.archive_sha256),
                (path, contract.digest(candidate)),
                output,
                expected_producer_revision=REVISION,
            )
        assert not output.exists()


def test_transfer_size_bounds_and_output_exclusivity(tmp_path, monkeypatch):
    import pytest

    _codec, _contract, transfer, base, original, target, receipt, delta, packed = changed_pair(
        tmp_path, monkeypatch
    )
    output = tmp_path / "existing.zip"
    output.write_bytes(b"keep")
    with pytest.raises(ValueError, match="new"):
        transfer.materialize_site_transfer(
            (base, original.archive_sha256),
            (delta, packed["transfer_sha256"]),
            output,
            expected_producer_revision=REVISION,
        )
    assert output.read_bytes() == b"keep"
    monkeypatch.setattr(transfer, "MAX_TRANSFER_BYTES", 1)
    with pytest.raises(ValueError, match="size limit"):
        transfer.inspect_site_transfer(
            delta, packed["transfer_sha256"], expected_producer_revision=REVISION
        )
    with pytest.raises(ValueError, match="size limit"):
        transfer.pack_site_transfer(
            (base, original.archive_sha256),
            (target, receipt.archive_sha256),
            tmp_path / "too-big.zip",
            expected_producer_revision=REVISION,
        )


def test_missing_redundant_payload_and_reconstructed_hash_are_rejected(tmp_path, monkeypatch):
    import copy
    import zipfile

    import pytest

    _, contract, transfer, base, original, _, _, delta, packed = changed_pair(tmp_path, monkeypatch)
    envelope = transfer.inspect_site_transfer(
        delta, packed["transfer_sha256"], expected_producer_revision=REVISION
    )
    with zipfile.ZipFile(delta) as archive:
        blobs = {
            row["sha256"]: archive.read("blobs/" + row["sha256"]) for row in envelope["payloads"]
        }
    missing = copy.deepcopy(envelope)
    missing["payloads"] = []
    redundant = copy.deepcopy(envelope)
    with zipfile.ZipFile(base) as archive:
        old = contract.read_json(archive.read("manifest.json"))
        reused = next(
            row
            for row in old["files"]
            if row["sha256"] in {item["sha256"] for item in envelope["target_manifest"]["files"]}
            and row["sha256"] not in blobs
        )
        reused_bytes = archive.read("payload/" + reused["path"])
    redundant["payloads"].append({"sha256": reused["sha256"], "bytes": reused["bytes"]})
    redundant["payloads"].sort(key=lambda row: row["sha256"])
    wrong_hash = copy.deepcopy(envelope)
    wrong_hash["target_archive_sha256"] = "0" * 64
    wrong_hash["target_receipt"]["archive_sha256"] = "0" * 64
    for index, (manifest, content, error) in enumerate(
        [
            (missing, {}, "missing or redundant"),
            (redundant, {**blobs, reused["sha256"]: reused_bytes}, "missing or redundant"),
            (wrong_hash, blobs, "reconstructed target digest"),
        ]
    ):
        candidate = tmp_path / f"bad-payload-{index}.zip"
        candidate.write_bytes(transfer._wire(manifest, content))
        output = tmp_path / f"bad-payload-output-{index}.zip"
        with pytest.raises(ValueError, match=error):
            transfer.materialize_site_transfer(
                (base, original.archive_sha256),
                (candidate, contract.digest(candidate.read_bytes())),
                output,
                expected_producer_revision=REVISION,
            )
        assert not output.exists()


def test_reused_content_length_must_match_target_manifest(tmp_path, monkeypatch):
    import zipfile
    from dataclasses import asdict

    import pytest

    codec, contract, transfer, base, original, target, _, delta, packed = changed_pair(
        tmp_path, monkeypatch
    )
    envelope = transfer.inspect_site_transfer(
        delta, packed["transfer_sha256"], expected_producer_revision=REVISION
    )
    with zipfile.ZipFile(target) as archive:
        manifest = contract.read_json(archive.read("manifest.json"))
        payload = {row["path"]: archive.read("payload/" + row["path"]) for row in manifest["files"]}
    blob_hashes = {row["sha256"] for row in envelope["payloads"]}
    reused = next(row for row in manifest["files"] if row["sha256"] not in blob_hashes)
    reused["bytes"] += 1
    manifest["bundle_id"] = contract.digest(
        contract.canonical({key: value for key, value in manifest.items() if key != "bundle_id"})
    )
    inconsistent = codec._archive(manifest, payload)
    envelope["target_manifest"] = manifest
    envelope["target_archive_sha256"] = contract.digest(inconsistent)
    envelope["target_receipt"] = asdict(
        codec._receipt(manifest, inconsistent, manifest["producer"])
    )
    with zipfile.ZipFile(delta) as archive:
        blobs = {
            row["sha256"]: archive.read("blobs/" + row["sha256"]) for row in envelope["payloads"]
        }
    malformed = tmp_path / "inconsistent.zip"
    malformed.write_bytes(transfer._wire(envelope, blobs))
    output = tmp_path / "inconsistent-output.zip"
    with pytest.raises(ValueError, match="payload size or digest"):
        transfer.materialize_site_transfer(
            (base, original.archive_sha256),
            (malformed, contract.digest(malformed.read_bytes())),
            output,
            expected_producer_revision=REVISION,
        )
    assert not output.exists()
