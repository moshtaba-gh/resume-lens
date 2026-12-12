"""Bullet structure scores (story 7): rules, advice and the resume average."""

from __future__ import annotations

import copy
from fractions import Fraction

import pytest

from resume_lens import rules
from resume_lens.model import Bullet, Position
from resume_lens.scoring.bullets import RULE_CHECKS, score_bullets

LONG_36 = "Led five teams by " + " ".join(["word"] * 32)  # 36 words: too long
LONG_35 = "Led five teams by " + " ".join(["word"] * 31)  # 35 words: inclusive upper bound


def _pos(*texts: str) -> Position:
    bullets = tuple(Bullet(bullet_id=i, lines=(i,), text=t) for i, t in enumerate(texts))
    return Position(None, None, None, None, False, None, bullets=bullets)


def _one(text: str) -> tuple[Fraction, tuple[str, ...], tuple[str, ...]]:
    (result,), _ = score_bullets((_pos(text),))
    return result.score, result.failed_rules, result.advice


@pytest.mark.parametrize(
    ("text", "score", "failed", "advice"),
    [
        ("Led a team of five engineers by setting clear weekly goals", 100, (), ()),
        (
            "The team grew sales by 20 percent through weekly outreach calls",
            70,
            ("action_verb",),
            (),
        ),
        ("Led the weekly team meeting by preparing clear agendas", 70, ("quantity",), ()),
        ("Led five training sessions for new staff members", 85, ("method",), ()),
        ("Led five teams by example", 85, ("length",), ()),
        ("Led five teams by hard work", 100, (), ()),
        (LONG_36, 85, ("length",), ()),
        (LONG_35, 100, (), ()),
        (
            "Led five teams by being responsible for weekly planning",
            90,
            ("weak_wording",),
            (),
        ),
        ("I led five teams by weekly planning", 60, ("action_verb", "weak_wording"), ()),
        ("I’m leading five teams by weekly planning", 60, ("action_verb", "weak_wording"), ()),
        ("Helped five teams by weekly planning", 60, ("action_verb", "weak_wording"), ()),
        ("Worked on five projects by weekly planning", 60, ("action_verb", "weak_wording"), ()),
        ("Team lunch", 10, ("action_verb", "quantity", "method", "length"), ()),
        ("", 10, ("action_verb", "quantity", "method", "length"), ()),
        ("Led SIX teams by weekly planning", 100, (), ()),
        ("Led twenty-five teams by weekly planning", 100, (), ()),
        ("Led teams of 5 by weekly planning", 100, (), ()),
        ("Boosted profits with a huge %", 100, (), ()),
        ('"Led five teams by weekly planning"', 100, (), ()),
        ("Led five teams by example!", 85, ("length",), ("exclamation_mark",)),
    ],
)
def test_single_bullet_rules(
    text: str, score: int, failed: tuple[str, ...], advice: tuple[str, ...]
) -> None:
    got_score, got_failed, got_advice = _one(text)
    assert got_score == Fraction(score)
    assert got_failed == failed
    assert got_advice == advice


def test_every_score_is_a_fraction_and_order_and_ids_are_kept() -> None:
    results, average = score_bullets(
        (_pos("Led five teams by weekly planning", "Team lunch"), _pos("Built a tool")),
    )
    assert [r.bullet_id for r in results] == [0, 1, 0]
    assert all(isinstance(r.score, Fraction) for r in results)
    assert isinstance(average, Fraction)


def test_repeated_opening_flags_every_bullet_with_three_or_more_same_openings() -> None:
    results, _ = score_bullets(
        (
            _pos(
                "Led five teams by weekly planning",
                "led five teams by weekly planning",
                "Built a new tool using Python and Git",
                "LED five teams by weekly planning",
            ),
        )
    )
    assert [r.advice for r in results] == [
        ("repeated_opening",),
        ("repeated_opening",),
        (),
        ("repeated_opening",),
    ]
    assert [r.score for r in results] == [100, 100, 70, 100]
    assert results[2].failed_rules == ("quantity",)


def test_two_same_openings_in_one_position_are_not_flagged() -> None:
    results, _ = score_bullets((_pos("Led five teams by weekly planning", "Led five teams"),))
    assert [r.advice for r in results] == [(), ()]


def test_repeated_opening_is_not_counted_across_positions() -> None:
    results, _ = score_bullets(
        (
            _pos("Led five teams by weekly planning", "Led five teams by weekly planning"),
            _pos("Led five teams by weekly planning", "Led five teams by weekly planning"),
        )
    )
    assert all(r.advice == () for r in results)


def test_exclamation_and_repeated_opening_advice_order() -> None:
    text = "Led five teams by weekly planning!"
    results, _ = score_bullets((_pos(text, text, text),))
    for result in results:
        assert result.advice == ("exclamation_mark", "repeated_opening")
        assert result.score == Fraction(100)


def test_bullets_without_tokens_have_no_opening() -> None:
    results, _ = score_bullets((_pos("—", "—", "—"),))
    assert [r.advice for r in results] == [(), (), ()]
    assert [r.score for r in results] == [Fraction(10)] * 3
    assert all(r.failed_rules == ("action_verb", "quantity", "method", "length") for r in results)


def test_bullet_score_is_the_mean_over_all_bullets_not_of_positions() -> None:
    results, average = score_bullets(
        (
            _pos(
                "Led five teams by weekly planning",
                "Maintained the fixed asset register and depreciation schedules.",
            ),
        )
    )
    assert [r.score for r in results] == [Fraction(100), Fraction(55)]
    assert average == Fraction(155, 2)

    _, weighted = score_bullets(
        (
            _pos("Led five teams by weekly planning", "Led five teams by weekly planning"),
            _pos("Maintained the fixed asset register and depreciation schedules."),
        )
    )
    assert weighted == Fraction(85)


def test_no_bullets_gives_no_average() -> None:
    assert score_bullets(()) == ((), None)
    assert score_bullets((_pos(),)) == ((), None)


def test_scoring_is_deterministic() -> None:
    positions = (_pos("Led five teams by weekly planning", "I led the team"),)
    assert score_bullets(positions) == score_bullets(positions)


def test_thresholds_come_from_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    patched = copy.deepcopy(rules.load_rules())
    patched["scoring"]["bullet"]["min_words"] = 9
    monkeypatch.setattr(rules, "load_rules", lambda: patched)
    (result,), _ = score_bullets((_pos("Led five teams by weekly planning"),))
    assert result.score == Fraction(85)
    assert result.failed_rules == ("length",)


def test_action_verbs_come_from_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    patched = copy.deepcopy(rules.load_rules())
    patched["scoring"]["bullet"]["action_verbs"] = ["zzz"]
    monkeypatch.setattr(rules, "load_rules", lambda: patched)
    (result,), _ = score_bullets((_pos("Led five teams by weekly planning"),))
    assert result.score == Fraction(70)
    assert result.failed_rules == ("action_verb",)


def test_rule_checks_has_the_five_keys() -> None:
    assert set(RULE_CHECKS) == {"action_verb", "quantity", "method", "length", "weak_wording"}
