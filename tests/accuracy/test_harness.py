from __future__ import annotations

from pathlib import Path

import pytest

from tests.accuracy import harness


def test_section_perfect() -> None:
    expected = [{"kind": "header", "start": 0, "end": 2}, {"kind": "skills", "start": 2, "end": 5}]
    assert harness.section_accuracy(expected, [dict(e) for e in expected]) == 1.0


def test_section_partial() -> None:
    expected = [{"kind": "header", "start": 0, "end": 2}, {"kind": "skills", "start": 2, "end": 5}]
    actual = [{"kind": "header", "start": 0, "end": 2}, {"kind": "skills", "start": 2, "end": 6}]
    assert harness.section_accuracy(expected, actual) == 0.5


def test_section_empty_expected_is_one() -> None:
    assert harness.section_accuracy([], [{"kind": "header"}]) == 1.0
    assert harness.section_accuracy([], []) == 1.0


def test_section_missing_actual_counts_as_wrong() -> None:
    assert harness.section_accuracy([{"kind": "header"}], []) == 0.0


def test_section_kinds_only_expected_ignores_bounds() -> None:
    expected = [{"kind": "header"}, {"kind": "summary"}]
    actual = [
        {"kind": "header", "start": 0, "end": 3},
        {"kind": "summary", "start": 3, "end": 9},
    ]
    assert harness.section_accuracy(expected, actual) == 1.0


def test_section_wrong_kind_does_not_match() -> None:
    assert harness.section_accuracy([{"kind": "skills"}], [{"kind": "summary"}]) == 0.0


def test_position_perfect() -> None:
    expected = [{"title": "Nurse", "company": "Lakeside", "start": "2019-01", "end": "2021-03"}]
    assert harness.position_accuracy(expected, [dict(expected[0])]) == 1.0


def test_position_partial_counts_each_value() -> None:
    expected = [{"title": "Nurse", "company": "Lakeside", "start": "2019-01", "end": "2021-03"}]
    actual = [{"title": "Nurse", "company": "Lakeside", "start": "2019-02", "end": "2021-03"}]
    assert harness.position_accuracy(expected, actual) == 0.75


def test_position_only_checks_keys_the_expected_has() -> None:
    expected = [{"title": "Nurse"}]
    actual = [{"title": "Nurse", "company": "Other", "start": None, "end": None}]
    assert harness.position_accuracy(expected, actual) == 1.0


def test_position_empty_expected_is_one() -> None:
    assert harness.position_accuracy([], [{"title": "x"}]) == 1.0


def test_position_missing_actual_counts_as_wrong() -> None:
    assert harness.position_accuracy([{"title": "Nurse"}], []) == 0.0


def test_declared_skill_perfect() -> None:
    actual = [{"name": "Python", "origin": "declared"}, {"name": "SQL", "origin": "declared"}]
    assert harness.declared_skill_recall(["Python", "SQL"], actual) == 1.0


def test_declared_skill_partial() -> None:
    actual = [{"name": "Python", "origin": "declared"}, {"name": "SQL", "origin": "found"}]
    assert harness.declared_skill_recall(["Python", "SQL"], actual) == 0.5


def test_declared_skill_case_insensitive() -> None:
    actual = [{"name": "apache kafka", "origin": "declared"}]
    assert harness.declared_skill_recall(["Apache Kafka"], actual) == 1.0


def test_declared_skill_empty_expected_is_one() -> None:
    assert harness.declared_skill_recall([], [{"name": "x", "origin": "found"}]) == 1.0


def test_declared_skill_found_origin_does_not_count() -> None:
    actual = [{"name": "Excel", "origin": "found"}]
    assert harness.declared_skill_recall(["Excel"], actual) == 0.0


def test_keyword_perfect() -> None:
    actual = [{"term": "SQL"}, {"term": "Python"}]
    assert harness.keyword_precision_recall(["SQL", "Python"], actual) == (1.0, 1.0)


def test_keyword_partial_precision_and_recall() -> None:
    actual = [{"term": "SQL"}, {"term": "Cooking"}]
    precision, recall = harness.keyword_precision_recall(["SQL", "Python"], actual)
    assert precision == 0.5
    assert recall == 0.5


def test_keyword_case_insensitive() -> None:
    actual = [{"term": "sql"}, {"term": "PYTHON"}]
    assert harness.keyword_precision_recall(["SQL", "Python"], actual) == (1.0, 1.0)


def test_keyword_empty_sides() -> None:
    assert harness.keyword_precision_recall([], []) == (1.0, 1.0)
    assert harness.keyword_precision_recall([], [{"term": "x"}]) == (0.0, 1.0)
    assert harness.keyword_precision_recall(["SQL"], []) == (0.0, 0.0)


def test_is_deterministic_true_for_constant_output() -> None:
    assert harness.is_deterministic(lambda: "same")


def test_is_deterministic_false_for_changing_output() -> None:
    counter = iter(["a", "b"])
    assert not harness.is_deterministic(lambda: next(counter))


def test_time_one_returns_non_negative_seconds() -> None:
    elapsed = harness.time_one(lambda: sum(range(1000)))
    assert elapsed >= 0.0


def test_load_expected_reads_json(tmp_path: Path) -> None:
    path = tmp_path / "x.expected.json"
    path.write_text('{"status": "ok"}', encoding="utf-8")
    assert harness.load_expected(path) == {"status": "ok"}


@pytest.mark.parametrize(
    "fn_name",
    ["section_accuracy", "position_accuracy"],
)
def test_list_measures_return_values_in_unit_interval(fn_name: str) -> None:
    fn = getattr(harness, fn_name)
    value = fn([{"kind": "a", "title": "t"}], [{"kind": "b", "title": "x"}])
    assert 0.0 <= value <= 1.0
