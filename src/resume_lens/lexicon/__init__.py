"""The one lexicon and the one identity function (AD-5). Bodies: story 5.

This package may import only `resume_lens.rules`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Match:
    start: int
    end: int
    surface: str
    entry_id: str
    key: str


def key(text: str) -> str:
    raise NotImplementedError("story 5")


class Lexicon:
    def match(self, line: str) -> tuple[Match, ...]:
        raise NotImplementedError("story 5")


def load_lexicon() -> Lexicon:
    raise NotImplementedError("story 5")
