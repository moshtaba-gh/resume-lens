"""resume-lens: deterministic, explainable reading of English resumes and job descriptions."""

from resume_lens.api import analyze_job, analyze_resume
from resume_lens.report import JobReport, ResumeReport

__version__ = "0.1.0"

__all__ = ["JobReport", "ResumeReport", "__version__", "analyze_job", "analyze_resume"]
