"""Shared fixture paths and the fixture table from story 1 (the "Fixtures" section)."""

from __future__ import annotations

from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
RESUMES = FIXTURES / "resumes"
JOBS = FIXTURES / "jobs"

BOTH = ("pdf", "docx")
PDF_ONLY = ("pdf",)

# Resume fixture base name -> formats that exist for it.
RESUME_FORMATS: dict[str, tuple[str, ...]] = {
    "nursing_single": BOTH,
    "nursing_two_col": BOTH,
    "nursing_two_col_mixed": PDF_ONLY,
    "nursing_table": BOTH,
    "nursing_textbox": BOTH,
    "image_only": PDF_ONLY,
    "detect_flush_right_dates": PDF_ONLY,
    "detect_narrow_sidebar": PDF_ONLY,
    "detect_sparse_sidebar": PDF_ONLY,
    "accounting_single": BOTH,
    "construction_single": BOTH,
    "teaching_single": BOTH,
    "sales_single": BOTH,
    "software_single": BOTH,
}

JOB_FIELDS: tuple[str, ...] = (
    "nursing",
    "accounting",
    "construction",
    "teaching",
    "sales",
    "software",
)


def resume_fixture_files() -> list[Path]:
    """Every resume fixture file the table names, PDF and DOCX, in a stable order."""
    return [
        RESUMES / f"{name}.{fmt}" for name in sorted(RESUME_FORMATS) for fmt in RESUME_FORMATS[name]
    ]


def resume_pdf_fixture_files() -> list[Path]:
    return [path for path in resume_fixture_files() if path.suffix == ".pdf"]


def resume_docx_fixture_files() -> list[Path]:
    return [path for path in resume_fixture_files() if path.suffix == ".docx"]


def job_fixture_files() -> list[Path]:
    return [JOBS / f"{field}.txt" for field in JOB_FIELDS]


def expected_path(fixture: Path) -> Path:
    """`<fixture file name>.expected.json`, beside the fixture."""
    return fixture.with_name(fixture.name + ".expected.json")
