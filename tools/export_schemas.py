"""Write, or with --check verify, the two public JSON Schemas under src/resume_lens/schemas/.

`--check` writes nothing and exits 1 when a committed file differs from the generated text.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from resume_lens.report.schema import job_report_schema, resume_report_schema, schema_text

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = ROOT / "src" / "resume_lens" / "schemas"
TARGETS: dict[str, Callable[[], dict[str, Any]]] = {
    "resume-report.schema.json": resume_report_schema,
    "job-report.schema.json": job_report_schema,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if a file differs")
    args = parser.parse_args(argv)
    exit_code = 0
    for filename, build in TARGETS.items():
        path = SCHEMA_DIR / filename
        text = schema_text(build())
        if args.check:
            committed = path.read_text(encoding="utf-8") if path.exists() else None
            if committed != text:
                print(f"out of date: {path}", file=sys.stderr)
                exit_code = 1
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {path}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
