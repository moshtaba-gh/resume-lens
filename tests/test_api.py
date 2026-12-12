from __future__ import annotations

import pathlib
from typing import Any, cast

import pytest

from resume_lens import analyze_job, analyze_resume


def test_wrong_source_type_raises_type_error() -> None:
    with pytest.raises(TypeError):
        analyze_resume(cast(Any, 123))


def test_wrong_focus_skills_type_raises_type_error() -> None:
    with pytest.raises(TypeError):
        analyze_resume(b"x", focus_skills=cast(Any, "Python"))


def test_wrong_job_text_type_raises_type_error() -> None:
    with pytest.raises(TypeError):
        analyze_job(cast(Any, None))


@pytest.mark.parametrize(
    "call",
    [
        lambda: analyze_resume(b"not a pdf"),
        lambda: analyze_resume("/does/not/exist.pdf"),
        lambda: analyze_resume(pathlib.Path("/does/not/exist.pdf")),
    ],
    ids=["bytes", "missing-str-path", "missing-pathlike"],
)
def test_resume_stub_returns_unreadable_and_never_raises(call: Any) -> None:
    # Stub behaviour; story 2 updates this test.
    report = call()
    assert report.status == "unreadable"


def test_job_stub_returns_unreadable_and_never_raises() -> None:
    # Stub behaviour; story 9 updates this test.
    assert analyze_job("text").status == "unreadable"


def test_empty_and_none_focus_skills_behave_the_same() -> None:
    none_report = analyze_resume(b"x", focus_skills=None)
    empty_report = analyze_resume(b"x", focus_skills=[])
    assert none_report.to_json() == empty_report.to_json()


def test_tuple_focus_skills_are_accepted() -> None:
    assert analyze_resume(b"x", focus_skills=("Python",)).status == "unreadable"
