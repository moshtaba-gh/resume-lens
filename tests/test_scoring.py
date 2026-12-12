"""score() wiring for story 7: the bullet part comes from score_bullets."""

from __future__ import annotations

from resume_lens.model import Bullet, FieldsResult, LayoutResult, Position
from resume_lens.scoring import score
from resume_lens.scoring.bullets import score_bullets


def _pos(*texts: str) -> Position:
    bullets = tuple(Bullet(bullet_id=i, lines=(i,), text=t) for i, t in enumerate(texts))
    return Position(None, None, None, None, False, None, bullets=bullets)


def test_score_fills_the_bullet_part_from_score_bullets() -> None:
    positions = (_pos("Led five teams by weekly planning", "Team lunch"), _pos("Built a tool"))
    result = score(LayoutResult(()), (), FieldsResult(positions=positions), (), ("python",))
    bullets, bullet_score = score_bullets(positions)
    assert result.bullets == bullets
    assert result.bullet_score == bullet_score
    # Story 8 replaces this assertion when findability is computed.
    assert result.findability is None


def test_no_positions_gives_no_bullets() -> None:
    result = score(LayoutResult(()), (), FieldsResult(), (), ())
    assert result.bullets == ()
    assert result.bullet_score is None
    assert result.findability is None
