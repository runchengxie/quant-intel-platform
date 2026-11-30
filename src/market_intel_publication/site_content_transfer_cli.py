"""Installed incremental transport commands with exclusive archive/receipt output."""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from market_intel_publication import site_content_transfer as transfer
from market_intel_publication.site_content_codec import new_output, receipt_bytes
from market_intel_publication.site_content_contract import canonical


def _parser(
    description: str, *, packing: bool = False, inspecting: bool = False
) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--expected-producer-revision", required=True)
    if not inspecting:
        parser.add_argument("--base", type=Path, required=True)
        parser.add_argument("--base-sha256", required=True)
        parser.add_argument(
            "--output", type=Path, required=True, help="New archive path; never replaced"
        )
        parser.add_argument("--receipt", type=Path, required=True, help="New JSON receipt path")
    name = "target" if packing else "transfer"
    parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--" + name + "-sha256", required=True)
    return parser


def _run(args: argparse.Namespace, *, packing: bool) -> None:
    source = args.target if packing else args.transfer
    inputs = (args.base, source)
    output = new_output(args.output, (*inputs, args.receipt))
    receipt = new_output(args.receipt, (*inputs, output))
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt.parent.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(prefix=".site-transfer-cli-", dir=output.parent) as work,
        tempfile.TemporaryDirectory(
            prefix=".site-transfer-receipt-", dir=receipt.parent
        ) as receipts,
    ):
        staged = Path(work) / "output.zip"
        common = {"expected_producer_revision": args.expected_producer_revision}
        if packing:
            result = transfer.pack_site_transfer(
                (args.base, args.base_sha256), (source, args.target_sha256), staged, **common
            )
            raw_receipt = canonical(result) + b"\n"
        else:
            result = transfer.materialize_site_transfer(
                (args.base, args.base_sha256), (source, args.transfer_sha256), staged, **common
            )
            raw_receipt = receipt_bytes(result)
        staged_receipt = Path(receipts) / "receipt.json"
        staged_receipt.write_bytes(raw_receipt)
        new_output(output, (*inputs, receipt))
        receipt.hardlink_to(staged_receipt)
        try:
            output.hardlink_to(staged)
        except OSError:
            receipt.unlink()
            raise
    print(raw_receipt.decode().strip())


def pack_main(argv: list[str] | None = None) -> None:
    parser = _parser("Pack a verified exact target as hash-deduplicated transfer v1.", packing=True)
    try:
        _run(parser.parse_args(argv), packing=True)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


def materialize_main(argv: list[str] | None = None) -> None:
    parser = _parser("Materialize the exact original canonical target ZIP and receipt.")
    try:
        _run(parser.parse_args(argv), packing=False)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


def inspect_main(argv: list[str] | None = None) -> None:
    parser = _parser("Inspect a bounded verified transfer envelope as JSON.", inspecting=True)
    args = parser.parse_args(argv)
    try:
        result = transfer.inspect_site_transfer(
            args.transfer,
            args.transfer_sha256,
            expected_producer_revision=args.expected_producer_revision,
        )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(canonical(result).decode())
