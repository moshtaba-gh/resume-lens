from __future__ import annotations

from fractions import Fraction

from resume_lens import job
from resume_lens.lexicon import Entry, Lexicon, load_lexicon
from resume_lens.model import JobResult


def _lexicon() -> Lexicon:
    return Lexicon(
        (
            Entry(id="t:python", name="Python", kind="skill", aliases=("Python3",)),
            Entry(id="t:go", name="Go", kind="skill"),
            Entry(id="t:sql", name="SQL", kind="skill"),
            Entry(id="t:docker", name="Docker", kind="skill"),
            Entry(id="t:k8s", name="Kubernetes", kind="skill"),
            Entry(id="t:excel", name="Excel", kind="skill"),
            Entry(id="t:lead", name="Lead", kind="skill"),
        )
    )


def _run(text: str) -> JobResult:
    return job.extract_keywords(text, _lexicon())


def _rows(text: str) -> list[tuple[str, str | None, str, Fraction, int | None]]:
    return [(k.term, k.canonical, k.level, k.weight, k.group) for k in _run(text).keywords]


def test_section_headings_set_the_level_for_following_lines() -> None:
    text = "Requirements\nPython\nSQL\nNice to have\nDocker\nResponsibilities\nKubernetes"
    assert _rows(text) == [
        ("Python", "Python", "required", Fraction(2), None),
        ("SQL", "SQL", "required", Fraction(2), None),
        ("Docker", "Docker", "preferred", Fraction(1), None),
        ("Kubernetes", "Kubernetes", "unspecified", Fraction(1), None),
    ]


def test_a_resume_heading_resets_the_section_level() -> None:
    assert _rows("Requirements\nPython\nEducation\nSQL") == [
        ("Python", "Python", "required", Fraction(2), None),
        ("SQL", "SQL", "unspecified", Fraction(1), None),
    ]


def test_inline_labels_and_cues() -> None:
    text = "Required: Python. Preferred: Docker. Kubernetes is a plus. Excel is required."
    levels = [(k.term, k.level) for k in _run(text).keywords]
    assert levels == [
        ("Python", "required"),
        ("Docker", "preferred"),
        ("Kubernetes", "preferred"),
        ("Excel", "required"),
    ]


def test_unlabelled_sentence_is_unspecified() -> None:
    assert _rows("We use Python daily.") == [("Python", "Python", "unspecified", Fraction(1), None)]


def test_preferred_cue_beats_required_cue_in_one_sentence() -> None:
    assert _rows("Docker is a plus but Python is required.") == [
        ("Docker", "Docker", "preferred", Fraction(1), None),
        ("Python", "Python", "preferred", Fraction(1), None),
    ]


def test_label_beats_cue() -> None:
    assert _rows("Required: Docker is a plus.") == [
        ("Docker", "Docker", "required", Fraction(2), None)
    ]


def test_strongest_level_wins_and_surface_is_the_first_occurrence() -> None:
    assert _rows("We use Python. Required: Python3.") == [
        ("Python", "Python", "required", Fraction(2), None)
    ]
    # "Python3 and python" is also the title (no period, 3 words), so the title bonus applies once.
    assert _rows("Python3 and python") == [
        ("Python3", "Python", "unspecified", Fraction(3, 2), None)
    ]


def test_title_bonus_applies_once_through_the_key() -> None:
    text = "Python Developer\nRequired: Python and SQL."
    result = _run(text)
    assert result.title == "Python Developer"
    assert [(k.term, k.weight) for k in result.keywords] == [
        ("Python", Fraction(5, 2)),
        ("SQL", Fraction(2)),
    ]


def test_title_bonus_applies_through_an_alias() -> None:
    result = _run("Python3 Developer\nRequired: Python and SQL.")
    assert result.title == "Python3 Developer"
    assert [(k.term, k.canonical, k.weight) for k in result.keywords] == [
        ("Python3", "Python", Fraction(5, 2)),
        ("SQL", "SQL", Fraction(2)),
    ]


def test_or_gaps_form_local_groups() -> None:
    text = "Required: Python or Go. Preferred: Docker or Kubernetes. Required: SQL."
    assert [(k.term, k.group) for k in _run(text).keywords] == [
        ("Python", 1),
        ("Go", 1),
        ("Docker", 2),
        ("Kubernetes", 2),
        ("SQL", None),
    ]


def test_or_gap_spellings_join_matches() -> None:
    for text in ("Go / Python", "Python/Go", "Python, or Go"):
        assert [k.group for k in _run(text).keywords] == [1, 1], text


def test_chained_or_gaps_form_one_group() -> None:
    assert [k.group for k in _run("Python or Go or SQL").keywords] == [1, 1, 1]


def test_groups_are_numbered_in_keyword_order() -> None:
    assert [(k.term, k.group) for k in _run("Docker or Kubernetes. Python or Go.").keywords] == [
        ("Docker", 1),
        ("Kubernetes", 1),
        ("Python", 2),
        ("Go", 2),
    ]


def test_a_group_takes_its_first_grouped_occurrence() -> None:
    assert [(k.term, k.group) for k in _run("Python or Go. Go or SQL.").keywords] == [
        ("Python", 1),
        ("Go", 1),
        ("SQL", None),
    ]


def test_one_distinct_keyword_forms_no_group() -> None:
    assert [(k.term, k.group) for k in _run("Python or Python").keywords] == [("Python", None)]


def test_an_unknown_term_breaks_a_group() -> None:
    assert [(k.term, k.group) for k in _run("Python or Rust or Go").keywords] == [
        ("Python", None),
        ("Go", None),
    ]


def test_comma_lists_without_or_are_not_grouped() -> None:
    assert [(k.term, k.group) for k in _run("Python, SQL").keywords] == [
        ("Python", None),
        ("SQL", None),
    ]


def test_keywords_keep_first_occurrence_order_and_repetition_adds_nothing() -> None:
    assert _rows("We use SQL. We use Python. We use SQL.") == [
        ("SQL", "SQL", "unspecified", Fraction(1), None),
        ("Python", "Python", "unspecified", Fraction(1), None),
    ]


def test_generic_and_unknown_terms_are_not_reported() -> None:
    assert _run("Required: Rust and lead.") == JobResult()


def test_empty_text_gives_an_empty_result() -> None:
    assert _run("") == JobResult()
    assert _run("  \n \n") == JobResult()


def test_two_calls_on_one_text_are_equal() -> None:
    text = "Software Engineer\nRequired: Python or Go. Preferred: Docker. SQL is a plus."
    assert _run(text) == _run(text)


def _sharp_lexicon() -> Lexicon:
    return Lexicon(
        (
            Entry(id="t:csharp", name="C#", kind="skill"),
            Entry(id="t:c", name="C", kind="skill"),
            Entry(id="t:python", name="Python", kind="skill"),
        )
    )


def test_trailing_hash_is_kept_in_a_keyword() -> None:
    result = job.extract_keywords("Required: C# or Python.", _sharp_lexicon())
    assert [(k.term, k.canonical, k.level, k.weight, k.group) for k in result.keywords] == [
        ("C#", "C#", "required", Fraction(2), 1),
        ("Python", "Python", "required", Fraction(2), 1),
    ]


def test_leading_bullet_is_stripped_but_hash_is_kept() -> None:
    result = job.extract_keywords("* C#", _sharp_lexicon())
    assert [(k.term, k.canonical) for k in result.keywords] == [("C#", "C#")]


def test_real_lexicon_smoke() -> None:
    result = job.extract_keywords("Required: SQL or Python.", load_lexicon())
    assert [(k.term, k.level, k.group) for k in result.keywords] == [
        ("SQL", "required", 1),
        ("Python", "required", 1),
    ]
