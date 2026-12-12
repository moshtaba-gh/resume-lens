from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any

import docx
import pdfplumber
import pytest

from resume_lens.model import STATUS_NO_TEXT_LAYER, STATUS_OK
from resume_lens.report.models import (
    KNOWN_SECTION_KINDS,
    KNOWN_STATUS,
    KNOWN_WARNING_CODES,
)

from .conftest import (
    JOB_FIELDS,
    JOBS,
    PDF_ONLY,
    RESUME_FORMATS,
    RESUMES,
    expected_path,
    job_fixture_files,
    resume_docx_fixture_files,
    resume_fixture_files,
    resume_pdf_fixture_files,
)

REQUIRED_KEYS = {"status", "warnings", "sections"}
OPTIONAL_KEYS = {
    "contact",
    "positions",
    "education",
    "total_experience_months",
    "open_ended_since",
    "declared_skills",
}
EMAIL = re.compile(r"[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+")


def _load(path: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def test_every_listed_resume_fixture_exists() -> None:
    missing = [str(p) for p in resume_fixture_files() if not p.is_file()]
    assert missing == []


def test_pdf_only_names_have_no_docx() -> None:
    for name, formats in RESUME_FORMATS.items():
        if formats == PDF_ONLY:
            assert not (RESUMES / f"{name}.docx").exists(), name


@pytest.mark.parametrize("fixture", resume_fixture_files(), ids=lambda p: p.name)
def test_resume_expected_json_exists_with_exact_keys(fixture: Path) -> None:
    expected = expected_path(fixture)
    assert expected.is_file(), f"missing {expected.name}"
    data = _load(expected)
    assert REQUIRED_KEYS <= set(data) <= REQUIRED_KEYS | OPTIONAL_KEYS


@pytest.mark.parametrize("fixture", resume_fixture_files(), ids=lambda p: p.name)
def test_expected_values_are_known(fixture: Path) -> None:
    data = _load(expected_path(fixture))
    assert data["status"] in KNOWN_STATUS
    for warning in data["warnings"]:
        assert warning["code"] in KNOWN_WARNING_CODES
    for section in data["sections"]:
        assert section["kind"] in KNOWN_SECTION_KINDS


@pytest.mark.parametrize("fixture", resume_fixture_files(), ids=lambda p: p.name)
def test_declared_skills_shape(fixture: Path) -> None:
    data = _load(expected_path(fixture))
    if data["status"] != STATUS_OK:
        assert "declared_skills" not in data
        return
    skills = data["declared_skills"]
    assert isinstance(skills, list) and skills, fixture.name
    assert all(isinstance(name, str) and name for name in skills), fixture.name
    assert len(skills) == len(set(skills)), fixture.name


def test_image_only_expects_no_text_layer_and_no_sections() -> None:
    image_only = RESUMES / "image_only.pdf"
    assert image_only.is_file()
    data = _load(expected_path(image_only))
    assert data["status"] == STATUS_NO_TEXT_LAYER
    assert data["warnings"] == []
    assert data["sections"] == []


@pytest.mark.parametrize("fixture", resume_pdf_fixture_files(), ids=lambda p: p.name)
def test_pdf_starts_with_pdf_header(fixture: Path) -> None:
    assert fixture.read_bytes()[:4] == b"%PDF"


@pytest.mark.parametrize("fixture", resume_docx_fixture_files(), ids=lambda p: p.name)
def test_docx_is_a_zip_that_python_docx_opens(fixture: Path) -> None:
    assert zipfile.is_zipfile(fixture)
    assert docx.Document(str(fixture)) is not None


def _pdf_char_count(path: Path) -> int:
    with pdfplumber.open(path) as pdf:
        return sum(len(page.chars) for page in pdf.pages)


@pytest.mark.parametrize("fixture", resume_pdf_fixture_files(), ids=lambda p: p.name)
def test_pdf_text_layer_matches_intent(fixture: Path) -> None:
    count = _pdf_char_count(fixture)
    if fixture.name == "image_only.pdf":
        assert count == 0
    else:
        assert count > 50


def test_job_fixtures_exist_with_expected_status() -> None:
    for field in JOB_FIELDS:
        text_path = JOBS / f"{field}.txt"
        expected = expected_path(text_path)
        assert text_path.is_file(), text_path.name
        assert _load(expected) == {"status": STATUS_OK}


@pytest.mark.parametrize("path", job_fixture_files(), ids=lambda p: p.name)
def test_job_text_is_100_to_200_words(path: Path) -> None:
    words = len(path.read_text(encoding="utf-8").split())
    assert 100 <= words <= 200, words


def _text_of(path: Path) -> str:
    if path.suffix == ".pdf":
        with pdfplumber.open(path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    if path.suffix == ".docx":
        with zipfile.ZipFile(path) as archive:
            return "\n".join(
                archive.read(name).decode("utf-8", errors="replace")
                for name in archive.namelist()
                if name.endswith(".xml")
            )
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "path",
    [*resume_fixture_files(), *job_fixture_files()],
    ids=lambda p: p.name,
)
def test_only_example_com_addresses(path: Path) -> None:
    for address in EMAIL.findall(_text_of(path)):
        assert address.endswith("@example.com"), f"{path.name}: {address}"
