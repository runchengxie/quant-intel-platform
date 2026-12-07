"""Offline explicit followup construction or extraction; never selects latest."""

import argparse
import json
import os
from pathlib import Path

from .followup import build_followup
from .followup_integration import validate_us_followup
from .followup_markdown import read_followup_markdown


def _read(path):
    raw = Path(path).read_bytes()
    if len(raw) > 2_000_000:
        raise ValueError("Followup input exceeds size limit")
    return raw.decode("utf-8")


def _load(path):
    return json.loads(_read(path))


def _current(path):
    value = _load(path)
    if not isinstance(value, dict) or set(value) != {
        "report_id",
        "cutoff_at",
        "evidence",
        "coverage",
    }:
        raise ValueError("Invalid current report envelope")
    return value


def _extract(path, report_id):
    text = _read(path)
    if text.lstrip().startswith("{"):
        value = json.loads(text)
        if not isinstance(value, dict) or value.get("run_id") != report_id:
            raise ValueError("Report identity mismatch")
        return validate_us_followup(value)
    return read_followup_markdown(text, report_id)


def _result(args):
    if args.extract_report:
        if not args.report_id or args.baseline or args.review:
            raise ValueError("Invalid extraction arguments")
        return _extract(args.extract_report, args.report_id)
    if args.report_id:
        raise ValueError("Report ID requires extraction mode")
    return build_followup(
        _current(args.current),
        baseline=_load(args.baseline) if args.baseline else None,
        review=_load(args.review) if args.review else None,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--current")
    inputs.add_argument("--extract-report")
    parser.add_argument("--report-id")
    parser.add_argument("--baseline")
    parser.add_argument("--review")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        result = _result(args)
        if result is None:
            return 3
        payload = (
            json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
        )
        descriptor = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(payload)
    except (OSError, ValueError, TypeError, KeyError):
        parser.exit(2, "Followup input or output rejected\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
