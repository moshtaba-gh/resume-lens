"""The README's Python blocks run against a fixture, and the README names every known code."""

from __future__ import annotations

import contextlib
import io
import re
from pathlib import Path

import pytest

from resume_lens import analyze_job
from resume_lens.report.models import (
    KNOWN_FINDABILITY_PARTS,
    KNOWN_JOB_STATUS,
    KNOWN_LEVELS,
    KNOWN_ORIGINS,
    KNOWN_SECTION_KINDS,
    KNOWN_STATUS,
    KNOWN_WARNING_CODES,
)
from tests.conftest import RESUMES

README = Path(__file__).resolve().parent.parent / "README.md"
TEXT = README.read_text(encoding="utf-8")
BLOCKS = re.findall(r"```python\n(.*?)```", TEXT, re.S)


def test_readme_has_at_least_four_python_blocks() -> None:
    assert len(BLOCKS) >= 4


@pytest.mark.parametrize("index", range(len(BLOCKS)))
def test_readme_block_runs(index: int) -> None:
    code = BLOCKS[index].replace('"resume.pdf"', repr(str(RESUMES / "nursing_single.pdf")))
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(code, "<readme>", "exec"), {})


def test_readme_names_every_known_code() -> None:
    known = (
        KNOWN_STATUS
        + KNOWN_JOB_STATUS
        + KNOWN_WARNING_CODES
        + KNOWN_SECTION_KINDS
        + KNOWN_ORIGINS
        + KNOWN_LEVELS
        + KNOWN_FINDABILITY_PARTS
    )
    missing = [code for code in known if code not in TEXT]
    assert missing == []


def test_readme_has_no_placeholder_or_engine_names() -> None:
    for word in ("PyMuPDF", "fitz", "TODO", "not implemented"):
        assert word not in TEXT, word


def test_readme_job_example_shows_an_or_group() -> None:
    match = re.search(r'analyze_job\("([^"]+)"\)', TEXT)
    assert match is not None
    groups = [k.group for k in analyze_job(match.group(1)).keywords if k.group is not None]
    assert len(groups) >= 2 and len(set(groups)) < len(groups)
