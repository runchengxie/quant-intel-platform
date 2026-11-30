#!/usr/bin/env python3
from __future__ import annotations

# Refresh (or validate) the generated CLI help reference.
import argparse
import re
import subprocess
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

MARKER_START = "<!-- cli-help:start -->"
MARKER_END = "<!-- cli-help:end -->"
CLI_SUBCOMMANDS: tuple[str, ...] = (
    "run",
    "fetch",
    "score",
    "digest",
    "dashboard",
    "state-panel",
    "btc",
    "style-replica",
)


def _collect_help(argv: Sequence[str]) -> str:
    """Return help text for the provided argv fragment."""
    result = subprocess.run(
        [sys.executable, "-m", "daily_messenger.cli", *argv, "--help"],
        check=True,
        capture_output=True,
        text=True,
    )
    output = result.stdout.strip()
    # argparse can wrap the usage synopsis differently across Python versions.
    # Keep the generated reference stable by joining only continuation lines
    # within each usage block.
    return re.sub(
        r"(?m)^(usage: [^\n]*(?:\n[ \t]+[^\n]*)*)",
        lambda match: " ".join(match.group(0).split()),
        output,
    )


def _render_sections(sections: Iterable[tuple[str, str]]) -> str:
    rows: list[str] = []
    for heading, body in sections:
        rows.append(f"$ {heading}\n{body}")
    return "\n\n".join(rows)


def _build_help_block() -> str:
    sections: list[tuple[str, str]] = []
    sections.append(("dm --help", _collect_help([])))
    for command in CLI_SUBCOMMANDS:
        sections.append((f"dm {command} --help", _collect_help([command])))
    for command, module, function in (
        ("market-pack-site-content", "site_content_cli", "pack_main"),
        ("market-verify-site-content", "site_content_cli", "verify_main"),
        ("market-pack-site-transfer", "site_content_transfer_cli", "pack_main"),
        ("market-materialize-site-transfer", "site_content_transfer_cli", "materialize_main"),
        ("market-inspect-site-transfer", "site_content_transfer_cli", "inspect_main"),
    ):
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                f"import sys; from market_intel_publication.{module} import {function}; sys.argv=[{command!r}, '--help']; {function}()",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        body = re.sub(
            r"(?m)^(usage: [^\n]*(?:\n[ \t]+[^\n]*)*)",
            lambda match: " ".join(match.group(0).split()),
            result.stdout.strip(),
        )
        sections.append((f"{command} --help", body))
    return "```text\n" + _render_sections(sections) + "\n```"


def _replace_block(content: str, block: str) -> str:
    pattern = re.compile(
        rf"{re.escape(MARKER_START)}.*?{re.escape(MARKER_END)}",
        flags=re.DOTALL,
    )
    return pattern.sub(f"{MARKER_START}\n{block}\n{MARKER_END}", content)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Update generated CLI help reference")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Do not write changes; exit with non-zero status if the reference differs.",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    target_path = repo_root / "docs" / "cli-reference.md"
    content = target_path.read_text(encoding="utf-8")

    if MARKER_START not in content or MARKER_END not in content:
        raise SystemExit("docs/cli-reference.md 缺少 CLI help 标记块")

    block = _build_help_block()
    updated = _replace_block(content, block)

    if args.check:
        if updated != content:
            sys.stderr.write("docs/cli-reference.md CLI help snippet is out of date.\n")
            raise SystemExit(1)
        return

    target_path.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
