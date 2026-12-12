from __future__ import annotations

import inspect
import typing
from collections.abc import Callable

import pytest

from resume_lens import fields, job, layout, lexicon, read, scoring, sections, skills
from resume_lens.lexicon import Lexicon
from resume_lens.model import Document, FieldsResult, LayoutResult
from resume_lens.read import docx as read_docx_module
from resume_lens.read import language as language_module
from resume_lens.read import pdf as read_pdf_module


def _stub_calls() -> list[tuple[str, Callable[[], object]]]:
    return [
        ("read.read", lambda: read.read(b"x")),
        ("read.pdf.read_pdf", lambda: read_pdf_module.read_pdf(b"x")),
        ("read.docx.read_docx", lambda: read_docx_module.read_docx(b"x")),
        ("read.language.is_english", lambda: language_module.is_english("x")),
        ("layout.layout", lambda: layout.layout(Document("pdf", 1))),
        ("sections.split_sections", lambda: sections.split_sections(())),
        ("fields.extract_fields", lambda: fields.extract_fields((), ())),
        ("lexicon.key", lambda: lexicon.key("x")),
        ("lexicon.Lexicon.match", lambda: Lexicon().match("x")),
        ("lexicon.load_lexicon", lambda: lexicon.load_lexicon()),
        (
            "skills.extract_skills",
            lambda: skills.extract_skills((), (), FieldsResult(), Lexicon()),
        ),
        (
            "scoring.score",
            lambda: scoring.score(LayoutResult(()), (), FieldsResult(), (), ()),
        ),
        ("job.extract_keywords", lambda: job.extract_keywords("x", Lexicon())),
    ]


@pytest.mark.parametrize(
    ("name", "call"), _stub_calls(), ids=lambda v: v if isinstance(v, str) else ""
)
def test_stub_raises_not_implemented(name: str, call: Callable[[], object]) -> None:
    with pytest.raises(NotImplementedError, match=r"^story \d+$"):
        call()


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
        job,
    ):
        for name, obj in vars(module).items():
            if name.startswith("_") or not inspect.isfunction(obj):
                continue
            if getattr(obj, "__module__", "") != module.__name__:
                continue
            targets.append((f"{module.__name__}.{name}", obj))
    targets.append(("lexicon.Lexicon.match", Lexicon.match))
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
