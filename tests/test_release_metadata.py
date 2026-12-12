"""Package metadata and release invariants (AC 11, AD-3, AD-6, AD-11)."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

import tools.release_prep as rp
from resume_lens import __version__
from resume_lens.report import SCHEMA_VERSION
from resume_lens.rules import RULES_REVISION

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT: dict[str, Any] = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
PROJECT: dict[str, Any] = PYPROJECT["project"]
READER_DEP = re.compile(r"^(pdfplumber|pdfminer\.six|pypdfium2|python-docx)==\d")
FORBIDDEN_READERS = ("pymupdf", "mupdf")


def test_version_is_consistent_across_pyproject_package_and_changelog() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert rp.version_problems(text, __version__, changelog) == []


def test_licence_and_python_requirement() -> None:
    assert PROJECT["license"] == "MIT"
    assert PROJECT["requires-python"] == ">=3.12"


def test_project_urls_and_typing_classifier() -> None:
    assert {"Homepage", "Source", "Changelog"} <= set(PROJECT["urls"])
    assert "Typing :: Typed" in PROJECT["classifiers"]


def test_exactly_four_exact_reader_pins() -> None:
    pins = [dep for dep in PROJECT["dependencies"] if READER_DEP.match(dep)]
    assert len(pins) == 4, pins


def test_no_agpl_reader_in_dependencies_or_lock() -> None:
    for dep in PROJECT["dependencies"]:
        assert not any(name in dep.lower() for name in FORBIDDEN_READERS), dep
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    names = re.findall(r'^name = "([^"]+)"$', lock, re.M)
    assert names, "uv.lock has no package names"
    for name in names:
        assert name.lower() not in FORBIDDEN_READERS, name


def test_notice_files_are_identical() -> None:
    root_notice = (ROOT / "NOTICE").read_bytes()
    package_notice = (ROOT / "src" / "resume_lens" / "data" / "NOTICE").read_bytes()
    assert root_notice == package_notice


def test_licence_text_is_mit() -> None:
    assert (ROOT / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")


def test_package_is_typed_and_revision_is_an_integer() -> None:
    assert (ROOT / "src" / "resume_lens" / "py.typed").is_file()
    assert isinstance(RULES_REVISION, int) and RULES_REVISION >= 1


def test_history_matches_current_schema_version() -> None:
    assert rp.schema_history_problems(rp.SCHEMA_DIR, SCHEMA_VERSION) == []


def test_released_lock_has_no_regressions() -> None:
    if not rp.RELEASED_LOCK.is_file():
        pytest.skip("owner freezes the baseline at release")
    released: dict[str, str] = json.loads(rp.RELEASED_LOCK.read_text(encoding="utf-8"))
    current: dict[str, str] = json.loads(rp.LOCK.read_text(encoding="utf-8"))
    assert rp.lock_problems(released, current) == []
