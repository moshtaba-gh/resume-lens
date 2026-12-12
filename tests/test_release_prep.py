"""Unit tests for tools/release_prep.py. Everything runs in tmp_path; `freeze-lock` is never called
because it writes into the repository."""

from __future__ import annotations

import io
import tarfile
import zipfile
from pathlib import Path

import pytest

import tools.release_prep as rp
from resume_lens import __version__
from resume_lens.report import SCHEMA_VERSION

VERSION = "0.1.0"
REVISION = 1
DIGEST = "a" * 64

GOOD_METADATA = "\n".join(
    [
        "Metadata-Version: 2.4",
        "Name: resume-lens",
        f"Version: {VERSION}",
        "License-Expression: MIT",
        "Requires-Python: >=3.12",
        "Description-Content-Type: text/markdown",
        "Requires-Dist: pdfplumber==0.11.11",
        "Requires-Dist: pdfminer.six==20260107",
        "Requires-Dist: pypdfium2==5.15.2",
        "Requires-Dist: python-docx==1.2.0",
        "Requires-Dist: pydantic>=2.14,<3",
        "",
    ]
)


def _complete_wheel_names(version: str = VERSION, history: int = SCHEMA_VERSION) -> list[str]:
    dist_info = f"resume_lens-{version}.dist-info"
    return [
        "resume_lens/__init__.py",
        "resume_lens/py.typed",
        "resume_lens/data/NOTICE",
        "resume_lens/data/canonical_names.lock",
        "resume_lens/data/dictionary.json.gz",
        "resume_lens/data/rules.toml",
        "resume_lens/schemas/resume-report.schema.json",
        "resume_lens/schemas/job-report.schema.json",
        f"resume_lens/schemas/history/v{history}/resume-report.schema.json",
        f"resume_lens/schemas/history/v{history}/job-report.schema.json",
        f"{dist_info}/METADATA",
        f"{dist_info}/licenses/LICENSE",
        f"{dist_info}/licenses/NOTICE",
        f"{dist_info}/WHEEL",
    ]


def _complete_sdist_names(version: str = VERSION) -> list[str]:
    root = f"resume_lens-{version}"
    return [
        f"{root}/PKG-INFO",
        f"{root}/pyproject.toml",
        f"{root}/README.md",
        f"{root}/LICENSE",
        f"{root}/NOTICE",
        f"{root}/src/resume_lens/data/dictionary.json.gz",
        f"{root}/src/resume_lens/data/NOTICE",
        f"{root}/src/resume_lens/py.typed",
        f"{root}/src/resume_lens/schemas/history/v{SCHEMA_VERSION}/resume-report.schema.json",
    ]


# fixture_digest


def _expected(root: Path, relpath: str, content: bytes) -> None:
    path = root / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def test_fixture_digest_is_stable(tmp_path: Path) -> None:
    _expected(tmp_path, "a/one.expected.json", b'{"x": 1}\n')
    _expected(tmp_path, "two.expected.json", b'{"y": 2}\n')
    assert rp.fixture_digest(tmp_path) == rp.fixture_digest(tmp_path)
    assert len(rp.fixture_digest(tmp_path)) == 64


def test_fixture_digest_changes_when_a_byte_changes(tmp_path: Path) -> None:
    _expected(tmp_path, "one.expected.json", b'{"x": 1}\n')
    before = rp.fixture_digest(tmp_path)
    _expected(tmp_path, "one.expected.json", b'{"x": 2}\n')
    assert rp.fixture_digest(tmp_path) != before


def test_fixture_digest_ignores_crlf_versus_lf(tmp_path: Path) -> None:
    _expected(tmp_path, "one.expected.json", b'{\r\n"x": 1\r\n}\r\n')
    crlf = rp.fixture_digest(tmp_path)
    _expected(tmp_path, "one.expected.json", b'{\n"x": 1\n}\n')
    assert rp.fixture_digest(tmp_path) == crlf


def test_fixture_digest_ignores_other_files(tmp_path: Path) -> None:
    _expected(tmp_path, "one.expected.json", b"{}\n")
    before = rp.fixture_digest(tmp_path)
    _expected(tmp_path, "one.pdf", b"%PDF changed")
    _expected(tmp_path, "one.txt", b"other")
    assert rp.fixture_digest(tmp_path) == before


# guard_problems


def test_guard_changed_without_bump_is_refused() -> None:
    assert rp.guard_problems(1, "old", 1, "new") == [
        "expected fixture JSON changed: bump RULES_REVISION in src/resume_lens/rules/__init__.py, "
        "then run `uv run python tools/release_prep.py guard --update`"
    ]


def test_guard_changed_with_bump_but_stale_file() -> None:
    problems = rp.guard_problems(1, "old", 2, "new")
    assert problems == [
        "guard file is stale: run `uv run python tools/release_prep.py guard --update`"
    ]


def test_guard_equal_is_clean() -> None:
    assert rp.guard_problems(1, "same", 1, "same") == []


def test_guard_revision_going_down_is_refused() -> None:
    assert rp.guard_problems(2, "same", 1, "same") == ["RULES_REVISION went down"]


def test_guard_bump_without_fixture_change_is_stale() -> None:
    assert rp.guard_problems(1, "same", 2, "same") == [
        "guard file is stale: run `uv run python tools/release_prep.py guard --update`"
    ]


# lock_problems


def test_lock_removed_id_is_reported() -> None:
    assert rp.lock_problems({"supp:a": "A", "supp:b": "B"}, {"supp:a": "A"}) == ["removed: supp:b"]


def test_lock_renamed_id_is_reported() -> None:
    assert rp.lock_problems({"supp:a": "A"}, {"supp:a": "Alpha"}) == [
        "renamed: supp:a: 'A' -> 'Alpha'"
    ]


def test_lock_added_id_is_fine() -> None:
    assert rp.lock_problems({"supp:a": "A"}, {"supp:a": "A", "supp:z": "Z"}) == []


def test_lock_equal_is_fine() -> None:
    assert rp.lock_problems({"supp:a": "A"}, {"supp:a": "A"}) == []


# schema history


def _schema_dir(root: Path, first: bytes = b"{}\n", second: bytes = b"[]\n") -> Path:
    schema_dir = root / "schemas"
    schema_dir.mkdir()
    (schema_dir / "resume-report.schema.json").write_bytes(first)
    (schema_dir / "job-report.schema.json").write_bytes(second)
    return schema_dir


def test_schema_history_missing_is_reported(tmp_path: Path) -> None:
    schema_dir = _schema_dir(tmp_path)
    assert rp.schema_history_problems(schema_dir, 1) == [
        f"missing: {schema_dir / 'history' / 'v1' / 'resume-report.schema.json'}",
        f"missing: {schema_dir / 'history' / 'v1' / 'job-report.schema.json'}",
    ]


def test_schema_history_differs_is_reported(tmp_path: Path) -> None:
    schema_dir = _schema_dir(tmp_path)
    assert rp.copy_schema_history(schema_dir, 1) == []
    (schema_dir / "history" / "v1" / "job-report.schema.json").write_bytes(b"changed")
    assert rp.schema_history_problems(schema_dir, 1) == [
        f"differs: {schema_dir / 'history' / 'v1' / 'job-report.schema.json'}"
    ]


def test_schema_history_ok_after_copy(tmp_path: Path) -> None:
    schema_dir = _schema_dir(tmp_path)
    assert rp.copy_schema_history(schema_dir, 1) == []
    assert rp.schema_history_problems(schema_dir, 1) == []


def test_copy_schema_history_creates_files(tmp_path: Path) -> None:
    schema_dir = _schema_dir(tmp_path, first=b"resume\n")
    assert rp.copy_schema_history(schema_dir, 1) == []
    copied = schema_dir / "history" / "v1" / "resume-report.schema.json"
    assert copied.read_bytes() == b"resume\n"


def test_copy_schema_history_is_idempotent(tmp_path: Path) -> None:
    schema_dir = _schema_dir(tmp_path)
    assert rp.copy_schema_history(schema_dir, 1) == []
    assert rp.copy_schema_history(schema_dir, 1) == []
    assert rp.schema_history_problems(schema_dir, 1) == []


def test_copy_schema_history_refuses_a_differing_existing_file(tmp_path: Path) -> None:
    schema_dir = _schema_dir(tmp_path)
    released = schema_dir / "history" / "v1" / "resume-report.schema.json"
    released.parent.mkdir(parents=True)
    released.write_bytes(b"released bytes")
    problems = rp.copy_schema_history(schema_dir, 1)
    assert problems == [
        f"differs: {released} (a released schema is immutable; bump schema_version instead)"
    ]
    assert released.read_bytes() == b"released bytes"


# version_problems


PYPROJECT = '[project]\nname = "resume-lens"\nversion = "0.1.0"\n'
CHANGELOG_OK = "# Changelog\n\n## [0.1.0] - Unreleased\n\nFirst release.\n"


def test_version_mismatch_is_reported() -> None:
    assert rp.version_problems(PYPROJECT, "0.2.0", CHANGELOG_OK) == [
        "version mismatch: pyproject 0.1.0, package 0.2.0"
    ]


def test_missing_changelog_entry_is_reported() -> None:
    assert rp.version_problems(PYPROJECT, "0.1.0", "# Changelog\n\n## [0.0.9]\n") == [
        "CHANGELOG has no entry for 0.1.0"
    ]


def test_version_ok() -> None:
    assert rp.version_problems(PYPROJECT, "0.1.0", CHANGELOG_OK) == []


# wheel_problems


def test_complete_wheel_is_clean() -> None:
    assert rp.wheel_problems(_complete_wheel_names(), GOOD_METADATA, VERSION, SCHEMA_VERSION) == []


def test_wheel_missing_file_is_reported() -> None:
    names = [n for n in _complete_wheel_names() if not n.endswith("licenses/NOTICE")]
    problems = rp.wheel_problems(names, GOOD_METADATA, VERSION, SCHEMA_VERSION)
    assert problems == [f"missing: resume_lens-{VERSION}.dist-info/licenses/NOTICE"]


def test_wheel_unexpected_top_level_is_reported() -> None:
    names = [*_complete_wheel_names(), "stray/file.py"]
    problems = rp.wheel_problems(names, GOOD_METADATA, VERSION, SCHEMA_VERSION)
    assert problems == ["unexpected: stray/file.py"]


def test_wheel_tests_path_is_forbidden() -> None:
    names = [*_complete_wheel_names(), "resume_lens/tests/test_x.py"]
    problems = rp.wheel_problems(names, GOOD_METADATA, VERSION, SCHEMA_VERSION)
    assert problems == ["forbidden: resume_lens/tests/test_x.py"]


def test_wheel_resume_directory_is_forbidden() -> None:
    names = [*_complete_wheel_names(), "resume_lens/test_resume/cv.pdf"]
    problems = rp.wheel_problems(names, GOOD_METADATA, VERSION, SCHEMA_VERSION)
    assert problems == ["forbidden: resume_lens/test_resume/cv.pdf"]


def test_wheel_missing_pin_is_reported() -> None:
    metadata = GOOD_METADATA.replace("Requires-Dist: python-docx==1.2.0\n", "")
    problems = rp.wheel_problems(_complete_wheel_names(), metadata, VERSION, SCHEMA_VERSION)
    assert problems == ["metadata: expected 4 exact reader pins"]


def test_wheel_extra_fitz_line_is_reported() -> None:
    metadata = GOOD_METADATA + "Requires-Dist: fitz==1.0\n"
    problems = rp.wheel_problems(_complete_wheel_names(), metadata, VERSION, SCHEMA_VERSION)
    assert problems == ["metadata: forbidden AGPL reader"]


def test_wheel_missing_license_line_is_reported() -> None:
    metadata = GOOD_METADATA.replace("License-Expression: MIT\n", "License: MIT\n")
    problems = rp.wheel_problems(_complete_wheel_names(), metadata, VERSION, SCHEMA_VERSION)
    assert problems == ["metadata: missing License-Expression: MIT"]


# sdist_problems


def test_complete_sdist_is_clean() -> None:
    assert rp.sdist_problems(_complete_sdist_names(), VERSION) == []


def test_sdist_resume_directory_is_forbidden() -> None:
    names = [*_complete_sdist_names(), f"resume_lens-{VERSION}/test_resume/cv.pdf"]
    problems = rp.sdist_problems(names, VERSION)
    assert problems == [f"forbidden: resume_lens-{VERSION}/test_resume/cv.pdf"]


def test_sdist_root_directory_entry_is_fine() -> None:
    names = [f"resume_lens-{VERSION}", *_complete_sdist_names()]
    assert rp.sdist_problems(names, VERSION) == []


def test_sdist_environment_directory_name_is_allowed() -> None:
    names = [*_complete_sdist_names(), f"resume_lens-{VERSION}/.environment"]
    assert rp.sdist_problems(names, VERSION) == []


def test_sdist_tests_component_is_forbidden() -> None:
    names = [*_complete_sdist_names(), f"resume_lens-{VERSION}/tests/x.py"]
    assert rp.sdist_problems(names, VERSION) == [f"forbidden: resume_lens-{VERSION}/tests/x.py"]


def test_sdist_dotenv_file_is_forbidden() -> None:
    names = [*_complete_sdist_names(), f"resume_lens-{VERSION}/.env"]
    assert rp.sdist_problems(names, VERSION) == [f"forbidden: resume_lens-{VERSION}/.env"]


def test_sdist_name_outside_root_is_unexpected() -> None:
    problems = rp.sdist_problems([*_complete_sdist_names(), "other/x.py"], VERSION)
    assert problems == ["unexpected: other/x.py"]


# check-dist through main


def _write_wheel(directory: Path, names: list[str], metadata: str) -> None:
    with zipfile.ZipFile(directory / f"resume_lens-{__version__}-py3-none-any.whl", "w") as zf:
        for name in names:
            if not name.endswith("/METADATA"):
                zf.writestr(name, b"")
        zf.writestr(f"resume_lens-{__version__}.dist-info/METADATA", metadata)


def _write_sdist(directory: Path, names: list[str]) -> None:
    with tarfile.open(directory / f"resume_lens-{__version__}.tar.gz", "w:gz") as tar:
        for name in names:
            data = b""
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def test_check_dist_passes_on_a_synthetic_dist(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_wheel(tmp_path, _complete_wheel_names(__version__), GOOD_METADATA)
    _write_sdist(tmp_path, _complete_sdist_names(__version__))
    assert rp.main(["check-dist", str(tmp_path)]) == 0
    assert capsys.readouterr().err == ""


def test_check_dist_fails_without_a_wheel(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_sdist(tmp_path, _complete_sdist_names(__version__))
    assert rp.main(["check-dist", str(tmp_path)]) == 1
    assert "expected exactly one *.whl" in capsys.readouterr().err


def test_check_dist_fails_with_a_bad_wheel(tmp_path: Path) -> None:
    names = [*_complete_wheel_names(__version__), "stray/file.py"]
    _write_wheel(tmp_path, names, GOOD_METADATA)
    _write_sdist(tmp_path, _complete_sdist_names(__version__))
    assert rp.main(["check-dist", str(tmp_path)]) == 1
