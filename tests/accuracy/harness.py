"""Pure measure functions over the report JSON shape. Each returns a float in [0, 1].

An empty expected side scores 1.0. For keyword precision with no actual terms, the score is 1.0
when nothing was expected and 0.0 otherwise.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

_POSITION_KEYS = ("title", "company", "start", "end")
_SECTION_KEYS = ("start", "end")


def _same(expected: str, actual: str) -> bool:
    return expected.casefold() == actual.casefold()


def section_accuracy(expected: list[dict[str, Any]], actual: list[dict[str, Any]]) -> float:
    """Share of expected sections matching the actual section at the same index.

    A match needs equal `kind`, and equal `start` and `end` wherever the expected entry has them.
    """
    if not expected:
        return 1.0
    matched = 0
    for index, want in enumerate(expected):
        if index >= len(actual):
            continue
        got = actual[index]
        if got.get("kind") != want["kind"]:
            continue
        if all(got.get(key) == want[key] for key in _SECTION_KEYS if key in want):
            matched += 1
    return matched / len(expected)


def position_accuracy(expected: list[dict[str, Any]], actual: list[dict[str, Any]]) -> float:
    """Share of expected title, company, start and end values equal to the actual position at the
    same index. Only keys the expected position has are counted."""
    total = 0
    matched = 0
    for index, want in enumerate(expected):
        got = actual[index] if index < len(actual) else {}
        for key in _POSITION_KEYS:
            if key not in want:
                continue
            total += 1
            if got.get(key) == want[key]:
                matched += 1
    return 1.0 if total == 0 else matched / total


def declared_skill_recall(expected_names: list[str], actual: list[dict[str, Any]]) -> float:
    """Share of expected skill names that match, case-insensitively, the name of an actual skill
    whose origin is `declared`."""
    if not expected_names:
        return 1.0
    declared = [str(skill.get("name", "")) for skill in actual if skill.get("origin") == "declared"]
    matched = sum(1 for name in expected_names if any(_same(name, got) for got in declared))
    return matched / len(expected_names)


def keyword_precision_recall(
    expected_terms: list[str], actual: list[dict[str, Any]]
) -> tuple[float, float]:
    """Return (precision, recall) for job keyword terms, compared case-insensitively."""
    expected_folded = {term.casefold() for term in expected_terms}
    actual_terms = [str(keyword.get("term", "")) for keyword in actual]
    if not expected_folded:
        recall = 1.0
    else:
        found = {term.casefold() for term in actual_terms} & expected_folded
        recall = len(found) / len(expected_folded)
    if not actual_terms:
        precision = 1.0 if not expected_folded else 0.0
    else:
        hits = sum(1 for term in actual_terms if term.casefold() in expected_folded)
        precision = hits / len(actual_terms)
    return precision, recall


def is_deterministic(fn: Callable[[], str], runs: int = 2) -> bool:
    """True when every one of `runs` calls returns the same string."""
    outputs = [fn() for _ in range(runs)]
    return all(output == outputs[0] for output in outputs)


def time_one(fn: Callable[[], object]) -> float:
    """Seconds taken by one call, measured with `time.perf_counter`."""
    started = time.perf_counter()
    fn()
    return time.perf_counter() - started


def load_expected(path: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded
