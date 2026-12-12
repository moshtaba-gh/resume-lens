"""Bullet structure scores (story 7, AD-9, AD-16). Form only: never a quality judgement.

Every weight, threshold, word list and symbol lives in rules.toml under [scoring.bullet] (AD-7).
Bullets are taken from `Bullet` as given (AD-16); this module never re-detects them.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from fractions import Fraction
from typing import Any

from resume_lens import rules
from resume_lens.model import Bullet, BulletResult, Position

Check = Callable[[str, list[str], dict[str, Any]], bool]  # (text, tokens, cfg) -> passed


def _tokens(text: str, cfg: dict[str, Any]) -> list[str]:
    folded = text.casefold()
    for variant in cfg["apostrophe_variants"]:
        folded = folded.replace(variant, "'")
    tokens: list[str] = re.findall(cfg["word_pattern"], folded)
    return tokens


def _contains_sequence(tokens: list[str], words: list[str]) -> bool:
    size = len(words)
    return any(tokens[i : i + size] == words for i in range(len(tokens) - size + 1))


def _action_verb(text: str, tokens: list[str], cfg: dict[str, Any]) -> bool:
    return bool(tokens) and tokens[0] in set(cfg["action_verbs"])


def _quantity(text: str, tokens: list[str], cfg: dict[str, Any]) -> bool:
    if any(char.isdigit() for char in text):
        return True
    if any(symbol in text for symbol in cfg["quantity_symbols"]):
        return True
    number_words = set(cfg["number_words"])
    return any(token in number_words for token in tokens)


def _method(text: str, tokens: list[str], cfg: dict[str, Any]) -> bool:
    method_words = set(cfg["method_words"])
    return any(token in method_words for token in tokens)


def _length(text: str, tokens: list[str], cfg: dict[str, Any]) -> bool:
    return bool(cfg["min_words"] <= len(text.split()) <= cfg["max_words"])


def _weak_wording(text: str, tokens: list[str], cfg: dict[str, Any]) -> bool:
    first_person = set(cfg["first_person_words"])
    if any(token in first_person for token in tokens):
        return False
    return not any(_contains_sequence(tokens, phrase.split()) for phrase in cfg["weak_phrases"])


RULE_CHECKS: dict[str, Check] = {
    "action_verb": _action_verb,
    "quantity": _quantity,
    "method": _method,
    "length": _length,
    "weak_wording": _weak_wording,
}


def score_bullets(
    positions: tuple[Position, ...],
) -> tuple[tuple[BulletResult, ...], Fraction | None]:
    """Score every bullet in document order; return the results and the resume average."""
    cfg: dict[str, Any] = rules.load_rules()["scoring"]["bullet"]
    rule_keys: list[str] = list(cfg["rules"])
    points: dict[str, int] = cfg["points"]
    results: list[BulletResult] = []
    for position in positions:
        tokens_of = [_tokens(bullet.text, cfg) for bullet in position.bullets]
        openings = Counter(tokens[0] for tokens in tokens_of if tokens)
        for bullet, tokens in zip(position.bullets, tokens_of, strict=True):
            results.append(_score_one(bullet, tokens, openings, rule_keys, points, cfg))
    if not results:
        return (), None
    total = sum((result.score for result in results), Fraction(0))
    return tuple(results), total / len(results)


def _score_one(
    bullet: Bullet,
    tokens: list[str],
    openings: Counter[str],
    rule_keys: list[str],
    points: dict[str, int],
    cfg: dict[str, Any],
) -> BulletResult:
    text = bullet.text
    failed = tuple(key for key in rule_keys if not RULE_CHECKS[key](text, tokens, cfg))
    score = Fraction(sum(points[key] for key in rule_keys if key not in failed))
    advice: list[str] = []
    if any(char in text for char in cfg["exclamation_chars"]):
        advice.append("exclamation_mark")
    if tokens and openings[tokens[0]] >= cfg["repeated_opening_min"]:
        advice.append("repeated_opening")
    return BulletResult(
        bullet_id=bullet.bullet_id,
        score=score,
        failed_rules=failed,
        advice=tuple(advice),
    )
