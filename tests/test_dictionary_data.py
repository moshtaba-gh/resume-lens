"""Checks on the committed dictionary, lock and NOTICE (real files, not synthetic)."""

from __future__ import annotations

import gzip
import json
import time
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest

from resume_lens import rules
from resume_lens.lexicon import load_lexicon
from tools import build_dictionary as bd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "src" / "resume_lens" / "data"
DICTIONARY = DATA / "dictionary.json.gz"
LOCK = DATA / "canonical_names.lock"
NOTICE = DATA / "NOTICE"
ROOT_NOTICE = ROOT / "NOTICE"
TRANSVERSAL_CSV = ROOT / "data-raw" / "esco" / "transversalSkillsCollection_en.csv"


def _document() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(gzip.decompress(DICTIONARY.read_bytes()).decode("utf-8"))
    return loaded


def _owned_ids(document: dict[str, Any]) -> dict[str, str]:
    """Every id (primary and also) mapped to the canonical name of the entry that owns it."""
    owned: dict[str, str] = {}
    for entry in document["entries"]:
        owned[entry["id"]] = entry["name"]
        for item in entry["also_ids"]:
            owned[item] = entry["name"]
    return owned


def test_lexicon_is_cached_and_well_formed() -> None:
    lexicon = load_lexicon()
    assert load_lexicon() is lexicon

    document = _document()
    entries = document["entries"]
    skills = [entry for entry in entries if entry["kind"] == "skill"]
    assert len(skills) >= 45
    ids = [entry["id"] for entry in entries]
    assert len(ids) == len(set(ids))
    for entry_id in ids:
        assert entry_id.startswith(("supp:", "onet:", "http")), entry_id
    assert {entry["kind"] for entry in entries} <= {"skill", "title"}
    assert all(entry["name"].strip() for entry in entries)


def test_real_terms_match() -> None:
    lexicon = load_lexicon()
    assert len(lexicon.match("Python, Go and R")) == 3
    assert lexicon.match("go to market") == ()
    # "R&D" is a real ESCO label, but never the language R.
    assert all(m.entry_id != "supp:r" for m in lexicon.match("R&D"))
    # Free text needs a label as written: "teams" is not Microsoft Teams.
    assert lexicon.match("worked with teams on reports") == ()
    assert [m.surface for m in lexicon.match("Microsoft Teams and PowerPoint")] == [
        "Microsoft Teams",
        "PowerPoint",
    ]
    assert [m.surface for m in lexicon.match("Teams", full_names=False)] == ["Teams"]
    kafka_and_k8s = {m.entry_id for m in lexicon.match("Apache Kafka and k8s")}
    assert kafka_and_k8s == {"supp:kafka", "supp:kubernetes"}
    assert len(lexicon.match("A/B testing in Excel")) == 2
    assert len(lexicon.match("CI/CD")) == 1


def test_lock_matches_dictionary_ids_and_names() -> None:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    owned = _owned_ids(_document())
    for entry_id, name in lock.items():
        assert owned.get(entry_id) == name, entry_id
    assert set(owned) <= set(lock)


def test_lock_file_is_lf_and_sorted() -> None:
    raw = LOCK.read_bytes()
    assert b"\r" not in raw
    loaded = json.loads(raw.decode("utf-8"))
    expected = json.dumps(loaded, sort_keys=True, indent=1, ensure_ascii=False) + "\n"
    assert raw.decode("utf-8") == expected


def test_committed_dictionary_matches_a_rebuild_from_the_supplement() -> None:
    document = _document()
    if document["sources"] != ["supplement"]:
        pytest.skip("committed dictionary includes ESCO or O*NET; rebuild needs the raw files")
    payload, _ = bd.build(None, None, bd.DEFAULT_SUPPLEMENT, False)
    assert json.loads(gzip.decompress(payload).decode("utf-8")) == document


def test_transversal_collection_is_absent_from_the_dictionary() -> None:
    if not TRANSVERSAL_CSV.exists():
        pytest.skip("no local ESCO transversal collection to check against")
    assert bd.verify_transversal(DICTIONARY.read_bytes(), TRANSVERSAL_CSV) == []


def test_notice_files_are_identical_and_truthful() -> None:
    text = NOTICE.read_bytes()
    assert text == ROOT_NOTICE.read_bytes()
    assert b"\r" not in text
    notice = text.decode("utf-8")
    assert "MIT" in notice
    assert "supplement" in notice

    sources = _document()["sources"]
    if "esco" in sources:
        for phrase in ("ESCO v1.2.1", "CC BY 4.0", "modified"):
            assert phrase in notice, phrase
    if "onet" in sources:
        for phrase in ("O*NET 31.0", "CC BY 4.0", "trademark", "USDOL/ETA"):
            assert phrase in notice, phrase


def test_dictionary_lock_and_notice_are_in_the_rules_hash() -> None:
    names = {relpath for relpath, _ in rules._walk(files("resume_lens").joinpath("data"), "")}
    assert {"dictionary.json.gz", "canonical_names.lock", "NOTICE"} <= names


def test_load_time_is_under_two_seconds() -> None:
    """The real dictionary (ESCO, O*NET, supplement) loads in under 2 s (story 1-5 target).

    About 0.35 s on a laptop and about 1 s on a GitHub runner; 1 s was the supplement-only limit.
    """
    load_lexicon.cache_clear()
    started = time.perf_counter()
    load_lexicon()
    assert time.perf_counter() - started < 2.0
