"""Skills: declared line splitting and the one-Skill-per-key extraction (story 6)."""

from __future__ import annotations

from pathlib import Path

import pytest

from resume_lens.fields import extract_fields
from resume_lens.layout import layout
from resume_lens.lexicon import Entry, Lexicon, key, load_lexicon
from resume_lens.model import Bullet, FieldsResult, Line, Position, Section, Skill
from resume_lens.read import read
from resume_lens.sections import split_sections
from resume_lens.skills import extract_skills
from resume_lens.skills.declared import split_declared_line
from tests.accuracy.harness import load_expected
from tests.conftest import RESUMES, expected_path, resume_fixture_files


@pytest.mark.parametrize(
    ("text", "items"),
    [
        ("Skills: IV therapy, Triage, Telemetry", ("IV therapy", "Triage", "Telemetry")),
        ("Python; Go | Rust • Kotlin", ("Python", "Go", "Rust", "Kotlin")),
        ("Docker / Kubernetes", ("Docker", "Kubernetes")),
        ("CI/CD, Git", ("CI/CD", "Git")),
        ("Python (pandas, numpy), SQL", ("Python (pandas, numpy)", "SQL")),
        ("Languages: Python, Go; Databases: PostgreSQL", ("Python", "Go", "PostgreSQL")),
        ("Telemetry, Wound care,", ("Telemetry", "Wound care")),
        ("Languages:", ()),
        (",, ;;", ()),
        # An unclosed opener: from it on, separators split again with brackets off.
        ("a (b, c", ("a (b", "c")),
        ("Python (3.x, Go, Rust", ("Python (3.x", "Go", "Rust")),
        (".NET, Node.js, C++, C#", (".NET", "Node.js", "C++", "C#")),
        ("Git.", ("Git",)),
        ("Excel,  Word   processing", ("Excel", "Word processing")),
        ("R, Go", ("R", "Go")),
        ("Stack: Python 3.12", ("Python 3.12",)),
        (
            "Experienced in building scalable distributed systems quickly, Git",
            ("Git",),
        ),
        (
            "Programming languages and frameworks: Python",
            ("Programming languages and frameworks: Python",),
        ),
    ],
)
def test_split_declared_line(text: str, items: tuple[str, ...]) -> None:
    assert split_declared_line(text) == items


def test_split_keeps_duplicates_for_the_caller_to_dedupe() -> None:
    assert split_declared_line("Git, git") == ("Git", "git")


def test_split_of_empty_text_is_empty() -> None:
    assert split_declared_line("") == ()


def _entry(entry_id: str, name: str, *aliases: str, kind: str = "skill") -> Entry:
    return Entry(id=entry_id, name=name, kind=kind, aliases=aliases)


def _line(index: int, text: str) -> Line:
    return Line(index=index, text=text, page=1)


def _section(kind: str, heading: int | None, start: int, end: int) -> Section:
    heading_text = None if heading is None else "Heading"
    return Section(kind=kind, heading_line=heading, heading_text=heading_text, start=start, end=end)


def _position(bullets: tuple[Bullet, ...] = (), skill_lines: tuple[int, ...] = ()) -> Position:
    return Position(
        title="Engineer",
        company="Acme",
        start="2020-01",
        end=None,
        current=True,
        duration_months=None,
        bullets=bullets,
        skill_lines=skill_lines,
    )


def _bullet(bullet_id: int, index: int, text: str) -> Bullet:
    return Bullet(bullet_id=bullet_id, lines=(index,), text=text)


def _run(
    lines: tuple[Line, ...],
    sections: tuple[Section, ...],
    positions: tuple[Position, ...] = (),
    lexicon: Lexicon | None = None,
) -> tuple[Skill, ...]:
    return extract_skills(
        lines,
        sections,
        FieldsResult(positions=positions),
        lexicon if lexicon is not None else Lexicon(),
    )


def test_empty_input_gives_no_skills() -> None:
    assert _run((), ()) == ()


def test_declared_items_unknown_to_the_dictionary_are_skills() -> None:
    lines = (_line(0, "Jane Doe"), _line(1, "Skills"), _line(2, "Foo, Bar"))
    sections = (_section("header", None, 0, 1), _section("skills", 1, 1, 3))
    lexicon = Lexicon()
    skills = _run(lines, sections, lexicon=lexicon)
    assert [s.name for s in skills] == ["Foo", "Bar"]
    for skill in skills:
        assert skill.canonical is None
        assert skill.origin == "declared"
        assert skill.key == key(skill.name)
        assert skill.lines == (2,)
        assert skill.position_indices == ()


def test_the_skills_heading_is_never_a_skill() -> None:
    lines = (_line(0, "Skills"), _line(1, "Git"))
    skills = _run(lines, (_section("skills", 0, 0, 2),))
    assert [s.name for s in skills] == ["Git"]


def test_declared_item_that_is_one_match_gets_the_entry_name() -> None:
    lines = (_line(0, "Skills"), _line(1, "Apache Kafka, Kafka"))
    lexicon = Lexicon((_entry("kafka", "Kafka", "Apache Kafka"),))
    skills = _run(lines, (_section("skills", 0, 0, 2),), lexicon=lexicon)
    assert len(skills) == 1
    assert skills[0].name == "Apache Kafka"
    assert skills[0].key == "kafka"
    assert skills[0].canonical == "Kafka"


def test_trailing_group_is_cut_at_the_opener_matching_the_final_closer() -> None:
    # "Git (b [c])": the final ")" matches the "(" at index 4, so the base is "Git". A cut at the
    # last opener of any kind would give "Git (b" and miss the entry.
    lines = (_line(0, "Skills"), _line(1, "Git (b [c])"))
    lexicon = Lexicon((_entry("git", "Git"),))
    skills = _run(lines, (_section("skills", 0, 0, 2),), lexicon=lexicon)
    assert len(skills) == 1
    assert skills[0].key == "git"
    assert skills[0].canonical == "Git"
    assert skills[0].name == "Git (b [c])"


def test_parenthetical_is_kept_in_the_name_and_removed_for_the_key() -> None:
    lines = (_line(0, "Skills"), _line(1, "Python (3.11)"))
    lexicon = Lexicon((_entry("python", "Python"),))
    skills = _run(lines, (_section("skills", 0, 0, 2),), lexicon=lexicon)
    assert len(skills) == 1
    assert skills[0].key == "python"
    assert skills[0].canonical == "Python"
    assert skills[0].name == "Python (3.11)"


def test_found_skills_come_in_text_order_with_canonical_names() -> None:
    lines = (
        _line(0, "Jane Doe"),
        _line(1, "Experience"),
        _line(2, "Built pipelines with Kafka and Python"),
    )
    lexicon = Lexicon((_entry("kafka", "Kafka"), _entry("python", "Python")))
    positions = (_position(bullets=(_bullet(0, 2, lines[2].text),)),)
    skills = _run(lines, (_section("experience", 1, 1, 3),), positions, lexicon)
    assert [(s.name, s.canonical, s.origin) for s in skills] == [
        ("Kafka", "Kafka", "found"),
        ("Python", "Python", "found"),
    ]
    assert skills[0].position_indices == (0,)
    assert skills[1].position_indices == (0,)


def test_summary_line_is_scanned_but_its_heading_is_not() -> None:
    lines = (_line(0, "Kafka"), _line(1, "Kafka engineer with Python experience."))
    lexicon = Lexicon((_entry("kafka", "Kafka"), _entry("python", "Python")))
    skills = _run(lines, (_section("summary", 0, 0, 2),), lexicon=lexicon)
    assert [(s.name, s.lines, s.position_indices) for s in skills] == [
        ("Kafka", (1,), ()),
        ("Python", (1,), ()),
    ]


def test_projects_header_and_education_lines_are_not_scanned() -> None:
    lines = (
        _line(0, "Kafka Hero"),
        _line(1, "Projects"),
        _line(2, "Built a Kafka demo"),
        _line(3, "Education"),
        _line(4, "Studied Python"),
    )
    sections = (
        _section("projects", 1, 1, 3),
        _section("education", 3, 3, 5),
    )
    lexicon = Lexicon((_entry("kafka", "Kafka"), _entry("python", "Python")))
    assert _run(lines, sections, lexicon=lexicon) == ()


def test_generic_found_match_is_dropped_but_declared_generic_is_kept() -> None:
    lines = (_line(0, "Skills"), _line(1, "Lead"), _line(2, "Lead the team"))
    sections = (_section("skills", 0, 0, 2),)
    positions = (_position(bullets=(_bullet(0, 2, "Lead the team"),)),)
    lexicon = Lexicon((_entry("lead", "Lead"),))
    skills = _run(lines, sections, positions, lexicon)
    assert [(s.name, s.origin, s.position_indices) for s in skills] == [("Lead", "declared", ())]


def test_declared_wins_over_found_and_keeps_both_line_indexes() -> None:
    lines = (
        _line(0, "Jane Doe"),
        _line(1, "Summary"),
        _line(2, "Python developer"),
        _line(3, "Skills"),
        _line(4, "Python (3.11)"),
    )
    sections = (_section("summary", 1, 1, 3), _section("skills", 3, 3, 5))
    lexicon = Lexicon((_entry("python", "Python"),))
    skills = _run(lines, sections, lexicon=lexicon)
    assert len(skills) == 1
    assert skills[0].origin == "declared"
    assert skills[0].name == "Python (3.11)"
    assert skills[0].lines == (2, 4)


def test_stack_line_gives_declared_skills_for_its_position() -> None:
    lines = (_line(0, "Engineer"), _line(1, "Stack: Python, Airflow"))
    positions = (
        _position(),
        _position(skill_lines=(1,)),
    )
    lexicon = Lexicon((_entry("python", "Python"),))
    skills = _run(lines, (), positions, lexicon)
    assert [(s.name, s.canonical, s.origin, s.position_indices) for s in skills] == [
        ("Python", "Python", "declared", (1,)),
        ("Airflow", None, "declared", (1,)),
    ]


def test_duplicates_collapse_to_one_skill_named_by_first_occurrence() -> None:
    lines = (_line(0, "Skills"), _line(1, "Git, git"))
    skills = _run(lines, (_section("skills", 0, 0, 2),))
    assert [(s.name, s.key) for s in skills] == [("Git", "git")]


def test_output_is_in_document_order_and_repeatable() -> None:
    lines = (_line(0, "Skills"), _line(1, "Zeta, Alpha"), _line(2, "Mid"))
    sections = (_section("skills", 0, 0, 3),)
    first = _run(lines, sections)
    assert [s.name for s in first] == ["Zeta", "Alpha", "Mid"]
    assert _run(lines, sections) == first


def test_lines_missing_from_the_layout_are_skipped() -> None:
    lines = (_line(0, "Skills"), _line(2, "Git"))
    sections = (_section("skills", 0, 0, 3),)
    assert [s.name for s in _run(lines, sections)] == ["Git"]


def _pipeline_skills(path: Path) -> tuple[Skill, ...]:
    result = read(path)
    assert result.document is not None, path.name
    lay = layout(result.document)
    sections = split_sections(lay.lines)
    fields = extract_fields(lay.lines, sections)
    return extract_skills(lay.lines, sections, fields, load_lexicon())


@pytest.mark.parametrize("name", ["software_single.pdf", "software_single.docx"])
def test_software_fixture_skills(name: str) -> None:
    skills = _pipeline_skills(RESUMES / name)
    assert [s.name for s in skills] == [
        "web services",
        "JavaScript",
        "Python",
        "SQL",
        "REST APIs",
        "Docker",
        "Git",
        "Testing",
    ]
    assert {s.name: s.origin for s in skills}["JavaScript"] == "found"
    assert {s.name: s.origin for s in skills}["web services"] == "found"
    assert {s.name: s.origin for s in skills if s.name not in ("JavaScript", "web services")} == {
        "Python": "declared",
        "SQL": "declared",
        "REST APIs": "declared",
        "Docker": "declared",
        "Git": "declared",
        "Testing": "declared",
    }
    canonical = {s.name: s.canonical for s in skills}
    assert canonical["JavaScript"] == "JavaScript"
    assert canonical["Python"] == "Python"
    assert canonical["SQL"] == "SQL"
    assert canonical["Docker"] == "Docker"
    assert canonical["Git"] == "Git"
    assert canonical["REST APIs"] is None
    assert canonical["Testing"] is None
    positions = {s.name: s.position_indices for s in skills}
    assert positions["JavaScript"] == (2,)
    assert positions["Python"] == (2,)
    assert {
        name: pos for name, pos in positions.items() if name not in ("JavaScript", "Python")
    } == {
        "web services": (),
        "SQL": (),
        "REST APIs": (),
        "Docker": (),
        "Git": (),
        "Testing": (),
    }


def _ok_fixtures() -> list[Path]:
    return [p for p in resume_fixture_files() if load_expected(expected_path(p))["status"] == "ok"]


@pytest.mark.parametrize("fixture", _ok_fixtures(), ids=lambda p: p.name)
def test_every_ok_fixture_gives_unique_keys_and_no_generic_or_raise(fixture: Path) -> None:
    skills = _pipeline_skills(fixture)
    keys = [s.key for s in skills]
    assert len(keys) == len(set(keys))
    declared_keys = {s.key for s in skills if s.origin == "declared"}
    for skill in skills:
        assert skill.name
        if skill.origin == "found":
            assert skill.canonical is not None, skill.name
            assert skill.key not in declared_keys
        assert list(skill.lines) == sorted(set(skill.lines))
        assert list(skill.position_indices) == sorted(set(skill.position_indices))
