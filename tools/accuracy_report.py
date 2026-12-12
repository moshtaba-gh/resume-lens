"""Render the accuracy record (docs/accuracy.md) from tests/accuracy/measure.py.

Run from the repository root as `uv run python -m tools.accuracy_report [--write|--check]`
(module form, so that `tests` is importable). With no option the rendered text is printed.
`--check` exits 1 and names the file on stderr when docs/accuracy.md differs or is missing.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from tests.accuracy.measure import measure_all, render_markdown

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "accuracy.md"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true", help="write docs/accuracy.md")
    group.add_argument("--check", action="store_true", help="fail if docs/accuracy.md is stale")
    args = parser.parse_args(argv)

    text = render_markdown(measure_all())
    if args.write:
        DOC.parent.mkdir(parents=True, exist_ok=True)
        DOC.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {DOC}")
        return 0
    if args.check:
        committed = DOC.read_bytes().decode("utf-8") if DOC.is_file() else None
        if committed != text:
            print("out of date: docs/accuracy.md", file=sys.stderr)
            return 1
        return 0
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
