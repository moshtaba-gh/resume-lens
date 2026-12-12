from __future__ import annotations

import copy

import pytest

from resume_lens import rules
from resume_lens.lexicon import key

EXAMPLES: list[tuple[str, str]] = [
    ("Apache Kafka", "kafka"),
    ("CI/CD", "ci cd"),
    ("C++", "c++"),
    ("", ""),
    ("  Node.js ", "node.js"),
    (".NET", ".net"),
    ("Python.", "python"),
    ("Scikit-learn", "scikit learn"),
    ("Parkinson’s", "parkinsons"),
    ("ＳＱＬ", "sql"),
    ("Apache", "apache"),
    ("Amazon Web Services", "amazon web services"),
    ("Microsoft Excel", "excel"),
    ("Red Hat Linux", "linux"),
]


@pytest.mark.parametrize(("text", "expected"), EXAMPLES)
def test_key_examples(text: str, expected: str) -> None:
    assert key(text) == expected


@pytest.mark.parametrize(("text", "_expected"), EXAMPLES)
def test_key_is_idempotent(text: str, _expected: str) -> None:
    once = key(text)
    assert key(once) == once


@pytest.mark.parametrize("text", [".+a", "#.NET", "'+#.a", "+.a..", "..x", "a.’b", "Ⅻ.+"])
def test_key_is_idempotent_on_awkward_tokens(text: str) -> None:
    once = key(text)
    assert key(once) == once


def test_newline_is_a_separator() -> None:
    assert key("a\nb") == "a b"


@pytest.mark.parametrize("text", ["", " ", "\u0000", "…", "a" * 10_000, "+#.'’", "\n\n"])
def test_key_never_raises(text: str) -> None:
    assert isinstance(key(text), str)


def test_vendor_prefix_comes_from_rules_data(monkeypatch: pytest.MonkeyPatch) -> None:
    data = copy.deepcopy(rules.load_rules())
    data["lexicon"]["vendor_prefixes"] = []
    monkeypatch.setattr(rules, "load_rules", lambda: data)
    assert key("Apache Kafka") == "apache kafka"
