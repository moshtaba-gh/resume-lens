"""The only place stages are composed (AD-2, AD-4, AD-20).

Wrong argument types raise `TypeError`. Everything else, including a stage stub's
`NotImplementedError`, becomes a report with status `unreadable`.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence

from resume_lens.fields import extract_fields
from resume_lens.job import extract_keywords
from resume_lens.layout import layout as build_layout
from resume_lens.lexicon import load_lexicon
from resume_lens.model import STATUS_NOT_ENGLISH, STATUS_OK, STATUS_UNREADABLE
from resume_lens.read import read as read_source
from resume_lens.read.language import is_english
from resume_lens.report import JobReport, ResumeReport, build_job_report, build_resume_report
from resume_lens.scoring import score
from resume_lens.sections import split_sections
from resume_lens.skills import extract_skills, resolve_key

_log = logging.getLogger("resume_lens")


def _focus_keys(focus_skills: Sequence[str] | None) -> tuple[str, ...]:
    if not focus_skills:
        return ()
    lexicon = load_lexicon()
    keys = (resolve_key(skill, lexicon) for skill in focus_skills)
    return tuple(dict.fromkeys(item for item in keys if item))


def analyze_resume(
    source: bytes | str | os.PathLike[str],
    focus_skills: Sequence[str] | None = None,
) -> ResumeReport:
    if not isinstance(source, (bytes, str, os.PathLike)):
        raise TypeError("source must be bytes, str or PathLike")
    if focus_skills is not None and not (
        isinstance(focus_skills, (list, tuple)) and all(isinstance(s, str) for s in focus_skills)
    ):
        raise TypeError("focus_skills must be None or a list or tuple of str")
    try:
        read_result = read_source(source)
        if read_result.status != STATUS_OK:
            return build_resume_report(read_result.status)
        if read_result.document is None:
            raise RuntimeError("status ok without a document")
        layout_result = build_layout(read_result.document)
        sections = split_sections(layout_result.lines)
        fields = extract_fields(layout_result.lines, sections)
        lexicon = load_lexicon()
        skills = extract_skills(layout_result.lines, sections, fields, lexicon)
        focus_keys = _focus_keys(focus_skills)
        scoring = score(layout_result, sections, fields, skills, focus_keys)
        return build_resume_report(
            STATUS_OK,
            layout=layout_result,
            sections=sections,
            fields=fields,
            skills=skills,
            scoring=scoring,
        )
    except Exception as exc:
        _log.debug("analyze_resume: unreadable (%s)", type(exc).__name__)
        return build_resume_report(STATUS_UNREADABLE)


def analyze_job(text: str) -> JobReport:
    if not isinstance(text, str):
        raise TypeError("text must be str")
    try:
        if not is_english(text):
            return build_job_report(STATUS_NOT_ENGLISH)
        result = extract_keywords(text, load_lexicon())
        return build_job_report(STATUS_OK, result)
    except Exception as exc:
        _log.debug("analyze_job: unreadable (%s)", type(exc).__name__)
        return build_job_report(STATUS_UNREADABLE)
