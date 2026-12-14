"""The one lexicon and the one identity function (AD-5).

This package may import only `resume_lens.rules` plus the standard library.
"""

from __future__ import annotations

import gzip
import json
import re
import unicodedata
from dataclasses import dataclass
from functools import cache, lru_cache
from typing import Any

from resume_lens import rules

_TOKEN = re.compile(r"(?:[^\W_]|[.+#'’])+")
_NORM_PASSES = 16  # per-token rules are applied until they stop changing (idempotence)
_FORMAT = 1


@dataclass(frozen=True, slots=True)
class Match:
    start: int
    end: int
    surface: str
    entry_id: str
    key: str


@dataclass(frozen=True, slots=True)
class Entry:
    id: str
    name: str
    kind: str  # "skill" or "title"
    also_ids: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()


def _norm_once(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw).casefold()
    text = text.replace("'", "").replace("’", "")
    text = text.lstrip("+#").rstrip(".")
    if text.startswith("."):
        rest = text.lstrip(".")
        text = "." + rest if rest[:1].isalnum() else rest
    return text


@lru_cache(maxsize=1 << 16)
def _norm_token(raw: str) -> str:
    text = raw
    for _ in range(_NORM_PASSES):
        following = _norm_once(text)
        if following == text:
            break
        text = following
    return text


def _spans(text: str) -> list[tuple[int, int, str]]:
    found: list[tuple[int, int, str]] = []
    for found_token in _TOKEN.finditer(text):
        norm = _norm_token(found_token.group())
        if norm:
            found.append((found_token.start(), found_token.end(), norm))
    return found


def _trim_trailing_dots(text: str, start: int, end: int) -> int:
    """A sentence-final period is not part of a match ("I know R." matches "R").

    Keeps at least one character, so "." itself never becomes an empty match. Labels ending in
    "+" or "#" are untouched, and interior dots ("Node.js", ".NET") are never reached.
    """
    while end - start > 1 and text[end - 1] == ".":
        end -= 1
    return end


_vendor_memo: list[Any] = [None, None, frozenset(), ()]


def _vendor_rules() -> tuple[frozenset[str], tuple[str, ...]]:
    """Keep-whole keys and vendor heads ("apache "), longest prefix first, listed order kept.

    Recomputed only when the rules objects change (tests may patch `rules.load_rules`).
    """
    cfg = rules.load_rules()["lexicon"]
    keep, prefixes = cfg["vendor_keep_whole"], cfg["vendor_prefixes"]
    if _vendor_memo[0] is not keep or _vendor_memo[1] is not prefixes:
        ordered = sorted(prefixes, key=lambda p: -len(p.split()))
        _vendor_memo[:] = [keep, prefixes, frozenset(keep), tuple(p + " " for p in ordered)]
    return _vendor_memo[2], _vendor_memo[3]


def _strip_vendor(joined: str) -> str:
    keep_whole, heads = _vendor_rules()
    if joined in keep_whole:
        return joined
    for head in heads:
        if joined.startswith(head) and len(joined) > len(head):
            return joined[len(head) :]
    return joined


def written_key(text: str) -> str:
    """The normalised form as written, vendor prefix kept ("microsoft excel")."""
    return " ".join(norm for _, _, norm in _spans(text))


def key(text: str) -> str:
    """The one identity function: the normalised form of a skill, title or label."""
    return _strip_vendor(written_key(text))


def _source_rank(entry_id: str) -> int:
    """Supplement before O*NET before ESCO, as in the dictionary merge (AD-6)."""
    if entry_id.startswith("supp:"):
        return 0
    if entry_id.startswith("onet:"):
        return 1
    return 2


class Lexicon:
    def __init__(self, entries: tuple[Entry, ...] = ()) -> None:
        cfg = rules.load_rules()["lexicon"]
        self._short_max: int = int(cfg["short_name_max_len"])
        self._neighbours: str = str(cfg["short_name_neighbours"])
        self._generic: frozenset[str] = frozenset(str(word) for word in cfg["generic_words"])
        self._index: dict[str, list[tuple[str, str, bool, str]]] = {}
        self._max_tokens = 0
        self._names: dict[str, Entry] = {}
        self._entry_key: dict[str, str] = {}
        for entry in entries:
            self._names[entry.id] = entry
            self._entry_key[entry.id] = key(entry.name)
            if entry.kind != "skill":
                continue  # titles are kept for entry() but never matched
            for label in (entry.name, *entry.aliases):
                # Window size comes from the unstripped label: "Apache Kafka" has two tokens
                # although its key ("kafka") has one.
                raw_norm = written_key(label)
                label_key = _strip_vendor(raw_norm)
                if not label_key:
                    continue
                short = len(label) <= self._short_max
                self._index.setdefault(label_key, []).append((entry.id, label, short, raw_norm))
                self._max_tokens = max(self._max_tokens, raw_norm.count(" ") + 1)
        for labels in self._index.values():
            labels.sort(key=lambda item: (_source_rank(item[0]), item[0]))

    def entry(self, entry_id: str) -> Entry | None:
        return self._names.get(entry_id)

    def is_generic(self, match: Match) -> bool:
        return key(match.surface) in self._generic

    def match(self, line: str, *, full_names: bool = True) -> tuple[Match, ...]:
        """Matches in `line`. With `full_names` (free text) a label written with a vendor prefix
        ("Microsoft Teams") needs the whole label in the text: "teams" alone is not a match.
        A resume's own skills list passes `full_names=False`, so "Teams" there resolves.
        """
        if "\n" not in line:
            return tuple(self._match_segment(line, 0, full_names))
        found: list[Match] = []
        offset = 0
        for segment in line.split("\n"):
            found.extend(self._match_segment(segment, offset, full_names))
            offset += len(segment) + 1
        return tuple(sorted(found, key=lambda m: m.start))

    def _pick(
        self,
        labels: list[tuple[str, str, bool, str]],
        text: str,
        start: int,
        end: int,
        written: str | None,
    ) -> str | None:
        """`written` is the window as written (vendor kept); None accepts a stripped match."""
        surface = text[start:end]
        for entry_id, label, short, label_norm in labels:
            if written is not None and written != label_norm:
                continue
            if short:
                if surface != label:
                    continue
                if start > 0 and text[start - 1] not in self._neighbours:
                    continue
                if end < len(text) and text[end] not in self._neighbours:
                    continue
            return entry_id
        return None

    def _match_segment(self, text: str, offset: int, full_names: bool) -> list[Match]:
        spans = _spans(text)
        if not spans or not self._index:
            return []
        # (n tokens, length, start, end, entry_id)
        candidates: list[tuple[int, int, int, int, str]] = []
        for i in range(len(spans)):
            for n in range(min(self._max_tokens, len(spans) - i), 0, -1):
                window = spans[i : i + n]
                raw_gram = " ".join(norm for _, _, norm in window)
                gram = _strip_vendor(raw_gram)
                labels = self._index.get(gram)
                if labels is None:
                    continue
                start = window[0][0]
                end = _trim_trailing_dots(text, start, window[-1][1])
                # A vendor prefix written in the text ("Apache Kafka") is explicit: accept it.
                written = raw_gram if full_names and raw_gram == gram else None
                entry_id = self._pick(labels, text, start, end, written)
                if entry_id is not None:
                    candidates.append((n, end - start, start, end, entry_id))
        candidates.sort(key=lambda c: (-c[0], -c[1], c[2], c[4]))
        accepted: list[tuple[int, int, str]] = []
        for _, _, start, end, entry_id in candidates:
            if any(start < acc_end and acc_start < end for acc_start, acc_end, _ in accepted):
                continue
            accepted.append((start, end, entry_id))
        matches = [
            Match(
                start + offset,
                end + offset,
                text[start:end],
                entry_id,
                self._entry_key[entry_id],
            )
            for start, end, entry_id in accepted
        ]
        return sorted(matches, key=lambda m: m.start)


@cache
def load_lexicon() -> Lexicon:
    payload = gzip.decompress(rules.read_data("dictionary.json.gz"))
    document: dict[str, Any] = json.loads(payload.decode("utf-8"))
    if document.get("format") != _FORMAT:
        raise ValueError(f"unsupported dictionary format: {document.get('format')!r}")
    entries = tuple(
        Entry(
            id=str(raw["id"]),
            name=str(raw["name"]),
            kind=str(raw["kind"]),
            also_ids=tuple(str(item) for item in raw["also_ids"]),
            aliases=tuple(str(item) for item in raw["aliases"]),
        )
        for raw in document["entries"]
    )
    return Lexicon(entries)
