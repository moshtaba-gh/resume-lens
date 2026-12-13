from __future__ import annotations

import re
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import cast

import pytest

from resume_lens import rules
from resume_lens.rules import (
    RULES_REVISION,
    compute_hash,
    method_note,
    rules_version,
)

PINS = [
    "pdfplumber==0.11.11",
    "pdfminer.six==20260107",
    "pypdfium2==5.15.2",
    "python-docx==1.2.0",
]


def _tree(root: Path) -> Traversable:
    root.mkdir(parents=True, exist_ok=True)
    (root / "rules.toml").write_bytes(b'[report]\nmethod_note = "a"\n')
    (root / "sub").mkdir(exist_ok=True)
    (root / "sub" / "words.txt").write_bytes(b"alpha\nbeta\n")
    return cast(Traversable, root)


def test_revision_is_two() -> None:
    assert RULES_REVISION == 2  # 2: ESCO and O*NET data, full-name matching


def test_rules_version_format_and_stable() -> None:
    first = rules_version()
    assert re.fullmatch(r"^2\.[0-9a-f]{8}$", first) is not None
    assert rules_version() == first


def test_hash_changes_when_a_file_byte_changes(tmp_path: Path) -> None:
    root = _tree(tmp_path / "data")
    before = compute_hash(root, PINS)
    (tmp_path / "data" / "sub" / "words.txt").write_bytes(b"alpha\nbetx\n")
    assert compute_hash(root, PINS) != before


def test_hash_changes_when_a_file_path_changes(tmp_path: Path) -> None:
    root = _tree(tmp_path / "data")
    before = compute_hash(root, PINS)
    (tmp_path / "data" / "sub" / "words.txt").rename(tmp_path / "data" / "sub" / "other.txt")
    assert compute_hash(root, PINS) != before


def test_hash_changes_when_a_pin_changes(tmp_path: Path) -> None:
    root = _tree(tmp_path / "data")
    before = compute_hash(root, PINS)
    bumped = [*PINS[:3], "python-docx==1.2.1"]
    assert compute_hash(root, bumped) != before


def test_hash_ignores_pin_order(tmp_path: Path) -> None:
    root = _tree(tmp_path / "data")
    assert compute_hash(root, PINS) == compute_hash(root, list(reversed(PINS)))


def test_hash_is_eight_hex_chars(tmp_path: Path) -> None:
    root = _tree(tmp_path / "data")
    assert re.fullmatch(r"[0-9a-f]{8}", compute_hash(root, PINS)) is not None


def test_exactly_four_pins_read_from_metadata() -> None:
    pins = rules._metadata_pins()
    assert len(pins) == 4
    names = sorted(pin.split("==", 1)[0] for pin in pins)
    assert names == ["pdfminer.six", "pdfplumber", "pypdfium2", "python-docx"]


def test_read_data() -> None:
    notice = Path(rules.__file__).parent.parent / "data" / "NOTICE"
    data = rules.read_data("NOTICE")
    assert data
    assert data == notice.read_bytes()
    with pytest.raises(FileNotFoundError):
        rules.read_data("missing")


def test_method_note_is_non_empty_and_from_data() -> None:
    note = method_note()
    assert note
    assert "no AI" in note


def test_hash_ignores_dotfiles(tmp_path: Path) -> None:
    root = _tree(tmp_path / "data")
    before = compute_hash(root, PINS)
    (tmp_path / "data" / ".DS_Store").write_bytes(b"junk")
    (tmp_path / "data" / "sub" / ".hidden").write_bytes(b"junk")
    assert compute_hash(root, PINS) == before
