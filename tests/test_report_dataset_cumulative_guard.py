from __future__ import annotations

import hashlib
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from a_share_daily.report_dataset_refresh import promote_staged_dataset


def _dataset(root: Path, days: list[str], *, empty: list[str] | None = None):
    empty = empty or []
    for day in days:
        file = root / "data" / f"trade_date={day}" / "part.parquet"
        file.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.table({"trade_date": [day], "ts_code": ["000001.SZ"]}), file)
    root.mkdir(parents=True, exist_ok=True)
    query_days = sorted(days + empty)
    payload = {
        "schema_version": "tushare.limit_step.v1",
        "dataset": "limit_step",
        "status": "completed",
        "provider": "tushare",
        "market": "a_share",
        "query": {"api": "limit_step", "start_date": query_days[0], "end_date": query_days[-1]},
        "totals": {"files": len(days), "rows": len(days), "trade_dates_requested": len(query_days)},
        "written_trade_dates": days,
        "empty_trade_dates": empty,
        "skipped_trade_dates": [],
    }
    (root / "manifest.yml").write_text(yaml.safe_dump(payload))


def _hashes(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file()
    }


def test_short_window_cannot_replace_cumulative_owner_manifest(tmp_path):
    destination, stage = tmp_path / "current", tmp_path / "stage"
    _dataset(destination, ["20260622", "20260623"])
    _dataset(stage, ["20260624"])
    before = _hashes(destination)
    result = promote_staged_dataset(
        dataset="limit_step",
        stage_dir=stage,
        destination_dir=destination,
        target_date="20260624",
        expected_dates=("20260624",),
        receipt_path=tmp_path / "receipt.json",
    )
    assert result["validation_error_code"] == "owner_cumulative_publication_required"
    assert result["target_receipt_valid"] is False
    assert result["manifest_promoted"] is False
    assert _hashes(destination) == before


def test_negative_refresh_does_not_replace_last_known_good_manifest(tmp_path):
    destination, stage = tmp_path / "current", tmp_path / "stage"
    _dataset(destination, ["20260622"])
    _dataset(stage, [], empty=["20260624"])
    before = _hashes(destination)
    result = promote_staged_dataset(
        dataset="limit_step",
        stage_dir=stage,
        destination_dir=destination,
        target_date="20260624",
        expected_dates=("20260624",),
        receipt_path=tmp_path / "receipt.json",
    )
    assert result["validation_error_code"] == "owner_cumulative_publication_required"
    assert result["negative_receipt_promoted"] is False
    assert _hashes(destination) == before


def test_complete_destination_window_retains_legacy_compatibility(tmp_path):
    destination, stage = tmp_path / "current", tmp_path / "stage"
    _dataset(destination, ["20260622"])
    _dataset(stage, ["20260622", "20260623"])
    result = promote_staged_dataset(
        dataset="limit_step",
        stage_dir=stage,
        destination_dir=destination,
        target_date="20260623",
        expected_dates=("20260622", "20260623"),
        receipt_path=tmp_path / "receipt.json",
    )
    assert result["target_receipt_valid"] is True
    assert result["manifest_promoted"] is True
    assert len(list((destination / "data").rglob("*.parquet"))) == 2
    assert yaml.safe_load((destination / "manifest.yml").read_text())["totals"]["files"] == 2


def test_linked_old_partition_cannot_hide_retained_data(tmp_path):
    destination, stage = tmp_path / "current", tmp_path / "stage"
    _dataset(destination, ["20260624"])
    _dataset(stage, ["20260624"])
    linked = tmp_path / "linked"
    linked.mkdir()
    (destination / "data" / "trade_date=20260621").symlink_to(linked, target_is_directory=True)
    before = _hashes(destination)
    result = promote_staged_dataset(
        dataset="limit_step",
        stage_dir=stage,
        destination_dir=destination,
        target_date="20260624",
        expected_dates=("20260624",),
        receipt_path=tmp_path / "receipt.json",
    )
    assert result["validation_error_code"] == "owner_cumulative_publication_required"
    assert _hashes(destination) == before


def test_empty_directory_traversal_is_bounded(tmp_path, monkeypatch):
    from a_share_daily import report_dataset_refresh as api

    destination, stage = tmp_path / "current", tmp_path / "stage"
    _dataset(destination, ["20260624"])
    _dataset(stage, ["20260624"])
    for index in range(20):
        (destination / "data" / f"unexpected-{index}").mkdir()
    monkeypatch.setattr(api, "_DESTINATION_ENTRY_LIMIT", 10, raising=False)
    result = promote_staged_dataset(
        dataset="limit_step",
        stage_dir=stage,
        destination_dir=destination,
        target_date="20260624",
        expected_dates=("20260624",),
        receipt_path=tmp_path / "receipt.json",
    )
    assert result["validation_error_code"] == "owner_cumulative_publication_required"


def test_special_destination_entry_preserves_manifest(tmp_path):
    import os

    destination, stage = tmp_path / "current", tmp_path / "stage"
    _dataset(destination, ["20260624"])
    _dataset(stage, ["20260624"])
    before = (destination / "manifest.yml").read_bytes()
    os.mkfifo(destination / "data" / "unexpected")
    result = promote_staged_dataset(
        dataset="limit_step",
        stage_dir=stage,
        destination_dir=destination,
        target_date="20260624",
        expected_dates=("20260624",),
        receipt_path=tmp_path / "receipt.json",
    )
    assert result["validation_error_code"] == "owner_cumulative_publication_required"
    assert (destination / "manifest.yml").read_bytes() == before


def test_destination_link_is_rejected_before_resolving(tmp_path):
    destination, stage = tmp_path / "current", tmp_path / "stage"
    _dataset(destination, ["20260624"])
    _dataset(stage, ["20260624"])
    link = tmp_path / "current-link"
    link.symlink_to(destination, target_is_directory=True)
    before = _hashes(destination)
    result = promote_staged_dataset(
        dataset="limit_step",
        stage_dir=stage,
        destination_dir=link,
        target_date="20260624",
        expected_dates=("20260624",),
        receipt_path=tmp_path / "receipt.json",
    )
    assert result["validation_error_code"] == "owner_cumulative_publication_required"
    assert _hashes(destination) == before
