from __future__ import annotations

import inspect
import typing

import pytest

from resume_lens import fields, job, layout, lexicon, read, scoring, sections, skills
from resume_lens.job import text as job_text_module
from resume_lens.job import title as job_title_module
from resume_lens.lexicon import Lexicon
from resume_lens.read import docx as read_docx_module
from resume_lens.read import language as language_module
from resume_lens.read import pdf as read_pdf_module
from resume_lens.scoring import bullets as scoring_bullets_module
from resume_lens.scoring import findability as scoring_findability_module


def _public_callables() -> list[tuple[str, object]]:
    targets: list[tuple[str, object]] = []
    for module in (
        read,
        read_pdf_module,
        read_docx_module,
        language_module,
        layout,
        sections,
        fields,
        lexicon,
        skills,
        scoring,
        scoring_bullets_module,
        scoring_findability_module,
        job,
        job_text_module,
        job_title_module,
    ):
        for name, obj in vars(module).items():
            if name.startswith("_") or not inspect.isfunction(obj):
                continue
            if getattr(obj, "__module__", "") != module.__name__:
                continue
            targets.append((f"{module.__name__}.{name}", obj))
    targets.append(("lexicon.Lexicon.match", Lexicon.match))
    targets.append(("lexicon.Lexicon.is_generic", Lexicon.is_generic))
    targets.append(("lexicon.Lexicon.entry", Lexicon.entry))
    return targets


@pytest.mark.parametrize(
    ("name", "func"), _public_callables(), ids=lambda v: v if isinstance(v, str) else ""
)
def test_every_parameter_and_return_is_annotated(name: str, func: object) -> None:
    assert callable(func)
    hints = typing.get_type_hints(func)
    sig = inspect.signature(func)
    for param_name in sig.parameters:
        if param_name == "self":
            continue
        assert param_name in hints, f"{name}: parameter {param_name} not annotated"
    assert "return" in hints, f"{name}: return type not annotated"
