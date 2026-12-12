from __future__ import annotations

import copy

import pytest

from resume_lens import rules
from resume_lens.lexicon import Entry, Lexicon, Match, key


def _skill(entry_id: str, name: str, *aliases: str) -> Entry:
    return Entry(entry_id, name, "skill", aliases=aliases)


PYTHON = _skill("supp:python", "Python", "Python3")
KAFKA = _skill("supp:kafka", "Kafka", "Apache Kafka")
GO = _skill("supp:go", "Go", "Golang")
R = _skill("supp:r", "R")
SQL = _skill("supp:sql", "SQL")
C = _skill("supp:c", "C")
CPP = _skill("supp:cpp", "C++")
CSHARP = _skill("supp:csharp", "C#")


def _lex(*entries: Entry) -> Lexicon:
    return Lexicon(tuple(entries))


def _ids(matches: tuple[Match, ...]) -> list[str]:
    return [m.entry_id for m in matches]


def test_spans_and_surface() -> None:
    found = _lex(PYTHON, KAFKA).match("Used Python, Kafka.")
    assert found == (
        Match(5, 11, "Python", "supp:python", "python"),
        Match(13, 18, "Kafka", "supp:kafka", "kafka"),
    )


def test_sentence_final_period_is_not_part_of_a_match() -> None:
    lexicon = _lex(PYTHON, R, CPP, CSHARP)
    assert lexicon.match("Used Python, R.") == (
        Match(5, 11, "Python", "supp:python", "python"),
        Match(13, 14, "R", "supp:r", "r"),
    )
    assert lexicon.match("C#.") == (Match(0, 2, "C#", "supp:csharp", "c#"),)
    assert lexicon.match("Use C++.") == (Match(4, 7, "C++", "supp:cpp", "c++"),)


def test_trailing_dot_trim_keeps_interior_dots() -> None:
    lexicon = _lex(_skill("supp:nodejs", "Node.js"), _skill("supp:dotnet", ".NET"))
    assert [m.surface for m in lexicon.match("Node.js.")] == ["Node.js"]
    assert [m.surface for m in lexicon.match("Built on .NET.")] == [".NET"]


def test_longest_match_wins() -> None:
    found = _lex(_skill("supp:ml", "machine learning"), _skill("supp:learn", "learning")).match(
        "machine learning"
    )
    assert len(found) == 1
    assert found[0].surface == "machine learning"
    assert found[0].entry_id == "supp:ml"


def test_vendor_prefix_longer_surface_wins_over_short_form() -> None:
    found = _lex(KAFKA).match("Apache Kafka")
    assert len(found) == 1
    assert found[0].surface == "Apache Kafka"
    assert found[0].key == "kafka"


def test_java_does_not_match_javascript() -> None:
    assert _lex(_skill("supp:java", "Java")).match("JavaScript") == ()


def test_script_does_not_match_javascript() -> None:
    assert _lex(_skill("supp:script", "Script")).match("JavaScript") == ()


def test_dotted_name_matches_whole() -> None:
    found = _lex(_skill("supp:nodejs", "Node.js")).match("Node.js")
    assert [m.surface for m in found] == ["Node.js"]


def test_slash_name_matches_inside_text() -> None:
    found = _lex(_skill("supp:cicd", "CI/CD")).match("CI/CD pipelines")
    assert [m.surface for m in found] == ["CI/CD"]


def test_hyphen_and_space_are_the_same_key() -> None:
    found = _lex(_skill("supp:sk", "scikit-learn")).match("scikit learn")
    assert [m.surface for m in found] == ["scikit learn"]


def test_long_label_is_case_insensitive() -> None:
    found = _lex(PYTHON).match("PYTHON")
    assert [m.surface for m in found] == ["PYTHON"]


def test_short_label_is_case_sensitive() -> None:
    lexicon = _lex(GO)
    assert [m.surface for m in lexicon.match("Go")] == ["Go"]
    assert lexicon.match("go") == ()
    assert lexicon.match("GO") == ()


def test_short_label_r_needs_whole_neighbours() -> None:
    lexicon = _lex(PYTHON, R, SQL)
    assert [m.surface for m in lexicon.match("Python, R, SQL")] == ["Python", "R", "SQL"]
    assert _ids(_lex(R).match("R&D")) == []
    assert _ids(_lex(R).match("R-based")) == []
    assert _ids(_lex(R).match("area")) == []


def test_c_cpp_and_csharp_in_one_line() -> None:
    found = _lex(C, CPP, CSHARP).match("C/C++ and C#")
    assert [(m.surface, m.entry_id) for m in found] == [
        ("C", "supp:c"),
        ("C++", "supp:cpp"),
        ("C#", "supp:csharp"),
    ]


def test_tie_on_shared_alias_goes_to_lowest_primary_id() -> None:
    lexicon = _lex(
        Entry("supp:b", "PostgreSQL", "skill", aliases=("Postgres",)),
        Entry("supp:a", "PG", "skill", aliases=("Postgres",)),
    )
    found = lexicon.match("Postgres")
    assert len(found) == 1
    assert found[0].entry_id == "supp:a"


def test_matches_are_sorted_and_never_overlap() -> None:
    line = "Python Kafka Go, Apache Kafka; machine learning and R, SQL. " * 40
    lexicon = _lex(
        PYTHON,
        KAFKA,
        GO,
        R,
        SQL,
        _skill("supp:ml", "machine learning"),
        _skill("supp:learn", "learning"),
    )
    found = lexicon.match(line)
    assert len(found) > 100
    starts = [m.start for m in found]
    assert starts == sorted(starts)
    for before, after in zip(found, found[1:], strict=False):
        assert before.end <= after.start
    for m in found:
        assert line[m.start : m.end] == m.surface


def test_newline_is_matched_per_segment() -> None:
    found = _lex(PYTHON, KAFKA).match("Python\nKafka")
    assert [(m.start, m.end, m.entry_id) for m in found] == [
        (0, 6, "supp:python"),
        (7, 12, "supp:kafka"),
    ]


def test_no_match_across_newline() -> None:
    assert _lex(_skill("supp:ps", "Python Kafka")).match("Python\nKafka") == ()


def test_empty_lexicon_and_empty_text_give_nothing() -> None:
    assert Lexicon().match("x") == ()
    assert _lex(PYTHON).match("") == ()
    assert _lex(PYTHON).match("nothing relevant here") == ()


def test_titles_are_not_matched_but_are_kept() -> None:
    title = Entry("onet:15-1252.00", "Software Developer", "title")
    lexicon = _lex(title)
    assert lexicon.match("Software Developer") == ()
    assert lexicon.entry("onet:15-1252.00") == title
    assert lexicon.entry("missing") is None


def test_is_generic_follows_the_stop_list() -> None:
    lexicon = _lex(_skill("supp:lead", "Lead"), PYTHON)
    lead = lexicon.match("lead")[0]
    python = lexicon.match("Python")[0]
    assert lexicon.is_generic(lead)
    assert not lexicon.is_generic(python)


def test_generic_list_is_rules_data(monkeypatch: pytest.MonkeyPatch) -> None:
    data = copy.deepcopy(rules.load_rules())
    data["lexicon"]["generic_words"] = ["python"]
    monkeypatch.setattr(rules, "load_rules", lambda: data)
    lexicon = _lex(_skill("supp:lead", "Lead"), PYTHON)
    assert lexicon.is_generic(lexicon.match("Python")[0])
    assert not lexicon.is_generic(lexicon.match("lead")[0])


def test_match_key_is_key_of_canonical_name() -> None:
    found = _lex(KAFKA).match("Kafka and Apache Kafka")
    assert {m.key for m in found} == {key("Kafka")}


def test_determinism() -> None:
    lexicon = _lex(PYTHON, KAFKA, R)
    text = "Python, R and Apache Kafka"
    assert lexicon.match(text) == lexicon.match(text)


def test_match_never_raises_on_odd_input() -> None:
    lexicon = _lex(PYTHON)
    for text in ["", " ", "\u0000", "…", "\n\n", "+#.'’", "a" * 5000]:
        assert isinstance(lexicon.match(text), tuple)
