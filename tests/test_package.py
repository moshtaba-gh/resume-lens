from __future__ import annotations

from pathlib import Path

import resume_lens


def test_public_names_import() -> None:
    from resume_lens import JobReport, ResumeReport, analyze_job, analyze_resume

    assert callable(analyze_resume)
    assert callable(analyze_job)
    assert ResumeReport.__name__ == "ResumeReport"
    assert JobReport.__name__ == "JobReport"


def test_version() -> None:
    assert resume_lens.__version__ == "0.1.0"


def test_py_typed_marker_exists() -> None:
    package_dir = Path(resume_lens.__file__).resolve().parent
    assert (package_dir / "py.typed").is_file()
