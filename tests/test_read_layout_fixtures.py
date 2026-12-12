"""read.read then layout.layout over the committed fixtures (no api)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from resume_lens.layout import layout
from resume_lens.model import STATUS_NO_TEXT_LAYER, STATUS_OK, Line
from resume_lens.read import read
from tests.conftest import expected_path, resume_fixture_files

SUMMARY_FIRST = ("Summary", "Experience", "Education", "Skills")
SKILLS_FIRST = ("Skills", "Education", "Summary", "Experience")
SIDEBAR_FIRST = ("Skills", "Summary", "Experience", "Education")

# Heading order per fixture base name (format-independent). Not stored in the expected JSON.
HEADING_ORDER: dict[str, tuple[str, ...]] = {
    "accounting_single": SUMMARY_FIRST,
    "construction_single": SUMMARY_FIRST,
    "sales_single": SUMMARY_FIRST,
    "software_single": SUMMARY_FIRST,
    "teaching_single": SUMMARY_FIRST,
    "nursing_single": SUMMARY_FIRST,
    "nursing_table": SUMMARY_FIRST,
    "nursing_textbox": SUMMARY_FIRST,
    "detect_flush_right_dates": SUMMARY_FIRST,
    "nursing_two_col": SKILLS_FIRST,
    "nursing_two_col_mixed": SKILLS_FIRST,
    "detect_narrow_sidebar": SIDEBAR_FIRST,
    "detect_sparse_sidebar": SIDEBAR_FIRST,
}
HEADINGS = frozenset({"Skills", "Education", "Summary", "Experience"})
NAMED = ("nursing", "detect")  # these fixtures start with the name line "Jordan Example"
SUMMARY_SENTENCE = "Registered nurse with six years of experience"


def _base(path: Path) -> str:
    return path.name.split(".", 1)[0]


def _ok_files() -> list[Path]:
    return [path for path in resume_fixture_files() if _base(path) != "image_only"]


@pytest.mark.parametrize("fixture", resume_fixture_files(), ids=lambda p: p.name)
def test_status_and_warnings_match_expected(fixture: Path) -> None:
    expected = json.loads(expected_path(fixture).read_text(encoding="utf-8"))
    result = read(fixture)
    assert result.status == expected["status"]
    if expected["status"] == STATUS_OK:
        assert result.document is not None
        codes = [w.code for w in layout(result.document).warnings]
        assert codes == [w["code"] for w in expected["warnings"]]
    else:
        assert result.document is None


def test_image_only_is_no_text_layer_with_no_document() -> None:
    result = read(next(p for p in resume_fixture_files() if _base(p) == "image_only"))
    assert result.status == STATUS_NO_TEXT_LAYER
    assert result.document is None


@pytest.mark.parametrize("fixture", _ok_files(), ids=lambda p: p.name)
def test_line_indexes_and_text_are_clean(fixture: Path) -> None:
    document = read(fixture).document
    assert document is not None
    lines: tuple[Line, ...] = layout(document).lines
    assert [line.index for line in lines] == list(range(len(lines)))
    for line in lines:
        assert "\n" not in line.text
        assert "(cid:" not in line.text
        assert line.text
        assert line.text == line.text.strip()


@pytest.mark.parametrize("fixture", _ok_files(), ids=lambda p: p.name)
def test_heading_order_and_name_line(fixture: Path) -> None:
    document = read(fixture).document
    assert document is not None
    lines = layout(document).lines
    base = _base(fixture)
    order = [line.text for line in lines if line.text in HEADINGS]
    assert order == list(HEADING_ORDER[base]), base
    if base.startswith(NAMED):
        assert lines[0].text == "Jordan Example"


@pytest.mark.parametrize(
    "fixture",
    [p for p in resume_fixture_files() if _base(p) == "nursing_single"],
    ids=lambda p: p.name,
)
def test_nursing_single_has_bullet_markers(fixture: Path) -> None:
    document = read(fixture).document
    assert document is not None
    markers = [line for line in layout(document).lines if line.marker == "•"]
    assert len(markers) >= 3


def test_nursing_textbox_docx_has_summary_sentence_once() -> None:
    fixture = next(p for p in resume_fixture_files() if p.name == "nursing_textbox.docx")
    document = read(fixture).document
    assert document is not None
    matches = [line for line in layout(document).lines if SUMMARY_SENTENCE in line.text]
    assert len(matches) == 1
