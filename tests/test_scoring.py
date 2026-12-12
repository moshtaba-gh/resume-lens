"""score() wiring: bullet part from score_bullets (story 7), findability from story 8."""

from __future__ import annotations

from fractions import Fraction

from resume_lens.model import Bullet, FieldsResult, LayoutResult, Position
from resume_lens.scoring import score
from resume_lens.scoring.bullets import score_bullets
from resume_lens.scoring.findability import score_findability


def _pos(*texts: str) -> Position:
    bullets = tuple(Bullet(bullet_id=i, lines=(i,), text=t) for i, t in enumerate(texts))
    return Position(None, None, None, None, False, None, bullets=bullets)


def test_score_fills_the_bullet_part_from_score_bullets() -> None:
    positions = (_pos("Led five teams by weekly planning", "Team lunch"), _pos("Built a tool"))
    result = score(LayoutResult(()), (), FieldsResult(positions=positions), (), ("python",))
    bullets, bullet_score = score_bullets(positions)
    assert result.bullets == bullets
    assert result.bullet_score == bullet_score
    assert result.findability == score_findability(LayoutResult(()), (), None, (), ("python",))
    assert result.findability is not None
    assert [name for name, _ in result.findability.parts] == [
        "headings",
        "reading_order",
        "contact",
        "focus_skills",
    ]
    assert result.findability.rescaled is False


def test_no_positions_gives_no_bullets() -> None:
    result = score(LayoutResult(()), (), FieldsResult(), (), ())
    assert result.bullets == ()
    assert result.bullet_score is None
    assert result.findability is not None
    assert result.findability.rescaled is True
    # No warnings: reading order 35 raw, rescaled by 100/80 to 175/4; no sections, no contact.
    assert result.findability.total == Fraction(35) * Fraction(5, 4)
    assert result.findability.total == Fraction(175, 4)
