"""Public report models and the mapping from internal results (AD-2, AD-3).

Only this package defines public pydantic models. `SCHEMA_VERSION` is defined before the
submodule imports because `models` reads it as a field default.
"""

from __future__ import annotations

SCHEMA_VERSION = 1

from resume_lens.report.build import build_job_report, build_resume_report  # noqa: E402
from resume_lens.report.models import JobReport, ResumeReport  # noqa: E402

__all__ = ["SCHEMA_VERSION", "JobReport", "ResumeReport", "build_job_report", "build_resume_report"]
