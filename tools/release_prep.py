"""Release checks and helpers (AD-3, AD-6, AD-8, AD-11).

Every pure function returns a list of problems; an empty list means fine. The commands print the
problems one per line on stderr and exit 1 when there are any. `freeze-lock` writes into the
repository and is run by the owner only, never by the test suite.

Run as `uv run python tools/release_prep.py <command>` from the repository root.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path
from typing import Any

from resume_lens import __version__
from resume_lens.report import SCHEMA_VERSION
from resume_lens.rules import RULES_REVISION

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = ROOT / "src" / "resume_lens" / "schemas"
SCHEMA_FILES = ("resume-report.schema.json", "job-report.schema.json")
LOCK = ROOT / "src" / "resume_lens" / "data" / "canonical_names.lock"
RELEASED_LOCK = ROOT / "release" / "canonical_names.released.lock"
GUARD = ROOT / "tests" / "rules_revision_guard.json"
FIXTURES = ROOT / "tests" / "fixtures"
PYPROJECT = ROOT / "pyproject.toml"
CHANGELOG = ROOT / "CHANGELOG.md"

_GUARD_REFUSAL = (
    "expected fixture JSON changed: bump RULES_REVISION in src/resume_lens/rules/__init__.py, "
    "then run `uv run python tools/release_prep.py guard --update`"
)
_GUARD_STALE = "guard file is stale: run `uv run python tools/release_prep.py guard --update`"
_READER_PIN_RE = re.compile(
    r"^Requires-Dist: (pdfplumber|pdfminer[.\-]six|pypdfium2|python-docx)==", re.M
)
_READER_PIN_COUNT = 4
_WHEEL_METADATA_LINES = (
    "Name: resume-lens",
    "License-Expression: MIT",
    "Requires-Python: >=3.12",
    "Description-Content-Type: text/markdown",
)
_FORBIDDEN_PARTS = ("test_resume", "data-raw")


def fixture_digest(fixtures: Path) -> str:
    """SHA-256 over every `*.expected.json` under `fixtures`, CRLF read as LF (AD-8)."""
    digest = hashlib.sha256()
    entries = sorted(
        (path.relative_to(fixtures).as_posix(), path)
        for path in fixtures.rglob("*.expected.json")
        if path.is_file()
    )
    for relpath, path in entries:
        content = path.read_bytes().replace(b"\r\n", b"\n")
        file_hash = hashlib.sha256(content).hexdigest()
        digest.update(f"{relpath}\0{file_hash}\n".encode())
    return digest.hexdigest()


def guard_problems(
    recorded_revision: int, recorded_digest: str, revision: int, digest: str
) -> list[str]:
    if digest != recorded_digest and revision <= recorded_revision:
        return [_GUARD_REFUSAL]
    if revision < recorded_revision:
        return ["RULES_REVISION went down"]
    if (revision, digest) != (recorded_revision, recorded_digest):
        return [_GUARD_STALE]
    return []


def lock_problems(released: dict[str, str], current: dict[str, str]) -> list[str]:
    """Released canonical names may not be removed or renamed; additions are fine (AD-6)."""
    problems: list[str] = []
    for entry_id in sorted(released):
        if entry_id not in current:
            problems.append(f"removed: {entry_id}")
        elif current[entry_id] != released[entry_id]:
            problems.append(f"renamed: {entry_id}: {released[entry_id]!r} -> {current[entry_id]!r}")
    return problems


def schema_history_problems(schema_dir: Path, version: int) -> list[str]:
    """Each released schema must exist under history/v{version} and match the current bytes."""
    problems: list[str] = []
    for name in SCHEMA_FILES:
        history = schema_dir / "history" / f"v{version}" / name
        if not history.is_file():
            problems.append(f"missing: {history}")
        elif history.read_bytes() != (schema_dir / name).read_bytes():
            problems.append(f"differs: {history}")
    return problems


def copy_schema_history(schema_dir: Path, version: int) -> list[str]:
    """Copy the current schemas into history/v{version}; idempotent, never overwrites (AD-3)."""
    problems: list[str] = []
    for name in SCHEMA_FILES:
        source = (schema_dir / name).read_bytes()
        destination = schema_dir / "history" / f"v{version}" / name
        if destination.exists():
            if destination.read_bytes() != source:
                problems.append(
                    f"differs: {destination} (a released schema is immutable; "
                    "bump schema_version instead)"
                )
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source)
    return problems


def version_problems(pyproject_text: str, package_version: str, changelog_text: str) -> list[str]:
    problems: list[str] = []
    version = str(tomllib.loads(pyproject_text)["project"]["version"])
    if version != package_version:
        problems.append(f"version mismatch: pyproject {version}, package {package_version}")
    heading = f"## [{version}]"
    if not any(line.startswith(heading) for line in changelog_text.splitlines()):
        problems.append(f"CHANGELOG has no entry for {version}")
    return problems


def wheel_problems(
    names: list[str], metadata: str, version: str, history_version: int
) -> list[str]:
    problems: list[str] = []
    dist_info = f"resume_lens-{version}.dist-info"
    required = [
        "resume_lens/py.typed",
        "resume_lens/data/NOTICE",
        "resume_lens/data/canonical_names.lock",
        "resume_lens/data/dictionary.json.gz",
        "resume_lens/data/rules.toml",
        "resume_lens/schemas/resume-report.schema.json",
        "resume_lens/schemas/job-report.schema.json",
        f"resume_lens/schemas/history/v{history_version}/resume-report.schema.json",
        f"resume_lens/schemas/history/v{history_version}/job-report.schema.json",
        f"{dist_info}/METADATA",
        f"{dist_info}/licenses/LICENSE",
        f"{dist_info}/licenses/NOTICE",
    ]
    present = set(names)
    for name in required:
        if name not in present:
            problems.append(f"missing: {name}")
    for name in names:
        if not (name.startswith("resume_lens/") or name.startswith(f"{dist_info}/")):
            problems.append(f"unexpected: {name}")
        if any(part in name for part in _FORBIDDEN_PARTS) or "/tests/" in f"/{name}":
            problems.append(f"forbidden: {name}")
    metadata_lines = metadata.splitlines()
    for line in (*_WHEEL_METADATA_LINES, f"Version: {version}"):
        if line not in metadata_lines:
            problems.append(f"metadata: missing {line}")
    if len(_READER_PIN_RE.findall(metadata)) != _READER_PIN_COUNT:
        problems.append("metadata: expected 4 exact reader pins")
    if any("pymupdf" in line.lower() or "fitz" in line.lower() for line in metadata_lines):
        problems.append("metadata: forbidden AGPL reader")
    return problems


def _sdist_forbidden(name: str) -> bool:
    """A path component that is `.env`, `.venv` or `tests`, or contains `test_resume` or
    `data-raw`. Matching is per component, so `.environment` is not `.env`."""
    for part in name.split("/"):
        if part in (".env", ".venv", "tests"):
            return True
        if any(token in part for token in _FORBIDDEN_PARTS):
            return True
    return False


def sdist_problems(names: list[str], version: str) -> list[str]:
    problems: list[str] = []
    prefix = f"resume_lens-{version}/"
    required = [
        "PKG-INFO",
        "pyproject.toml",
        "README.md",
        "LICENSE",
        "NOTICE",
        "src/resume_lens/data/dictionary.json.gz",
        "src/resume_lens/data/NOTICE",
        "src/resume_lens/py.typed",
        f"src/resume_lens/schemas/history/v{SCHEMA_VERSION}/resume-report.schema.json",
    ]
    present = set(names)
    for name in required:
        if f"{prefix}{name}" not in present:
            problems.append(f"missing: {prefix}{name}")
    for name in names:
        if _sdist_forbidden(name):
            problems.append(f"forbidden: {name}")
        if name != prefix.rstrip("/") and not name.startswith(prefix):
            problems.append(f"unexpected: {name}")
    return problems


def _project_version() -> str:
    return str(tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["version"])


def _load_guard() -> tuple[int, str] | None:
    if not GUARD.is_file():
        return None
    loaded: dict[str, Any] = json.loads(GUARD.read_text(encoding="utf-8"))
    return int(loaded["rules_revision"]), str(loaded["expected_digest"])


def _lock_check_problems() -> list[str]:
    if not RELEASED_LOCK.is_file():
        return ["release baseline missing: run freeze-lock"]
    released: dict[str, str] = json.loads(RELEASED_LOCK.read_text(encoding="utf-8"))
    current: dict[str, str] = json.loads(LOCK.read_text(encoding="utf-8"))
    return lock_problems(released, current)


def _guard_check_problems() -> list[str]:
    recorded = _load_guard()
    if recorded is None:
        return ["guard file missing: run `uv run python tools/release_prep.py guard --update`"]
    return guard_problems(recorded[0], recorded[1], RULES_REVISION, fixture_digest(FIXTURES))


def _cmd_version(_: argparse.Namespace) -> int:
    print(_project_version())
    return 0


def _cmd_schema_history(args: argparse.Namespace) -> int:
    if args.check:
        return _report(schema_history_problems(SCHEMA_DIR, SCHEMA_VERSION))
    problems = copy_schema_history(SCHEMA_DIR, SCHEMA_VERSION)
    if problems:
        return _report(problems)
    print(f"wrote {SCHEMA_DIR / 'history' / f'v{SCHEMA_VERSION}'}")
    return 0


def _cmd_freeze_lock(_: argparse.Namespace) -> int:
    if RELEASED_LOCK.exists():
        print(
            "already frozen: delete it by hand to refresh before the first release",
            file=sys.stderr,
        )
        return 1
    RELEASED_LOCK.parent.mkdir(parents=True, exist_ok=True)
    RELEASED_LOCK.write_bytes(LOCK.read_bytes())
    print(f"froze {RELEASED_LOCK}")
    return 0


def _cmd_lock_diff(_: argparse.Namespace) -> int:
    return _report(_lock_check_problems())


def _cmd_guard(args: argparse.Namespace) -> int:
    digest = fixture_digest(FIXTURES)
    recorded = _load_guard()
    if not args.update:
        if recorded is None:
            return _report(["guard file missing: run guard --update"])
        return _report(guard_problems(recorded[0], recorded[1], RULES_REVISION, digest))
    if recorded is not None:
        recorded_revision, recorded_digest = recorded
        if digest != recorded_digest and RULES_REVISION <= recorded_revision:
            return _report([_GUARD_REFUSAL])
        if RULES_REVISION < recorded_revision:
            return _report(["RULES_REVISION went down"])
    text = json.dumps(
        {"rules_revision": RULES_REVISION, "expected_digest": digest}, indent=1, sort_keys=True
    )
    GUARD.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {GUARD}")
    return 0


def _cmd_check(_: argparse.Namespace) -> int:
    problems = schema_history_problems(SCHEMA_DIR, SCHEMA_VERSION)
    problems += _lock_check_problems()
    problems += _guard_check_problems()
    changelog = CHANGELOG.read_text(encoding="utf-8")
    problems += version_problems(PYPROJECT.read_text(encoding="utf-8"), __version__, changelog)
    heading = f"## [{__version__}]"
    for line in changelog.splitlines():
        if line.startswith(heading) and "Unreleased" in line:
            problems.append("CHANGELOG still says Unreleased")
    return _report(problems)


def _single(directory: Path, pattern: str, problems: list[str]) -> Path | None:
    found = sorted(directory.glob(pattern))
    if len(found) != 1:
        problems.append(f"expected exactly one {pattern} in {directory}, found {len(found)}")
        return None
    return found[0]


def check_dist(directory: Path) -> list[str]:
    problems: list[str] = []
    wheel = _single(directory, "*.whl", problems)
    sdist = _single(directory, "*.tar.gz", problems)
    if wheel is not None:
        with zipfile.ZipFile(wheel) as archive:
            names = archive.namelist()
            metadata_names = [n for n in names if n.endswith(".dist-info/METADATA")]
            metadata = archive.read(metadata_names[0]).decode("utf-8") if metadata_names else ""
        problems += wheel_problems(names, metadata, __version__, SCHEMA_VERSION)
    if sdist is not None:
        with tarfile.open(sdist, "r:gz") as archive:
            problems += sdist_problems(archive.getnames(), __version__)
    return problems


def _cmd_check_dist(args: argparse.Namespace) -> int:
    return _report(check_dist(Path(args.dir)))


def _report(problems: list[str]) -> int:
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("version", help="print the pyproject version").set_defaults(
        run=_cmd_version
    )

    history = commands.add_parser("schema-history", help="copy or check schemas/history/v{n}")
    history.add_argument("--check", action="store_true", help="verify, write nothing")
    history.set_defaults(run=_cmd_schema_history)

    commands.add_parser(
        "freeze-lock", help="freeze canonical names (owner only, run once)"
    ).set_defaults(run=_cmd_freeze_lock)

    commands.add_parser(
        "lock-diff", help="compare the lock with the released baseline"
    ).set_defaults(run=_cmd_lock_diff)

    guard = commands.add_parser("guard", help="check or update the rules_revision guard")
    guard.add_argument("--update", action="store_true", help="write the guard file")
    guard.set_defaults(run=_cmd_guard)

    commands.add_parser("check", help="release gate (used by release.yml)").set_defaults(
        run=_cmd_check
    )

    dist = commands.add_parser("check-dist", help="check the built wheel and sdist in DIR")
    dist.add_argument("dir", help="directory holding one wheel and one sdist")
    dist.set_defaults(run=_cmd_check_dist)

    args = parser.parse_args(argv)
    run: Any = args.run
    exit_code: int = run(args)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
