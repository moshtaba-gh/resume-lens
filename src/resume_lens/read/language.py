"""English check on reader text (AD-4). A stopword-ratio heuristic with data thresholds."""

from __future__ import annotations

import re

from resume_lens import rules

_TOKEN_RE = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")
_LATIN_CODE_POINT_LIMIT = 0x250


def is_english(text: str) -> bool:
    cfg = rules.load_rules()["language"]
    letters = [c for c in text if c.isalpha()]
    if letters:
        latin = sum(1 for c in letters if ord(c) < _LATIN_CODE_POINT_LIMIT)
        if latin / len(letters) < cfg["min_latin_share"]:
            return False
    tokens = _TOKEN_RE.findall(text.casefold())
    if len(tokens) < cfg["min_tokens"]:
        return True
    stopwords = set(cfg["stopwords"])
    stopword_tokens = sum(1 for token in tokens if token in stopwords)
    return bool(stopword_tokens / len(tokens) >= cfg["min_stopword_ratio"])
