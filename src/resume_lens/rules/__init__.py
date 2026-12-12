"""Rules are data (AD-7) and rules_version is made here (AD-8).

Stage code reads every number and list through this module. Imports only the standard library.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import re
import tomllib
from collections.abc import Iterator, Sequence
from functools import cache
from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import Any

RULES_REVISION: int = 1

_PACKAGE = "resume-lens"
# Package metadata normalises `pdfminer.six` to `pdfminer-six` (PEP 503), so both spellings match.
_PIN_RE = re.compile(r"^(pdfplumber|pdfminer[.\-]six|pypdfium2|python-docx)==([^;\s]+)")
_PIN_COUNT = 4


@cache
def load_rules() -> dict[str, Any]:
    """Parse data/rules.toml once per process."""
    raw = files("resume_lens").joinpath("data", "rules.toml").read_bytes()
    parsed: dict[str, Any] = tomllib.loads(raw.decode("utf-8"))
    return parsed


def read_data(name: str) -> bytes:
    """Bytes of a file directly under data/ (e.g. the compiled dictionary)."""
    return files("resume_lens").joinpath("data", name).read_bytes()


def method_note() -> str:
    note: str = load_rules()["report"]["method_note"]
    return note


def _walk(node: Traversable, prefix: str) -> Iterator[tuple[str, Traversable]]:
    for child in node.iterdir():
        if child.name.startswith("."):
            continue  # OS and editor dotfiles (e.g. .DS_Store) are not rule data
        relpath = f"{prefix}{child.name}"
        if child.is_dir():
            yield from _walk(child, relpath + "/")
        else:
            yield relpath, child


def compute_hash(data_root: Traversable, pins: Sequence[str]) -> str:
    """First 8 hex chars of SHA-256 over data files and pins, per AD-8."""
    digest = hashlib.sha256()
    for relpath, node in sorted(_walk(data_root, ""), key=lambda item: item[0]):
        file_hash = hashlib.sha256(node.read_bytes()).hexdigest()
        digest.update(f"{relpath}\0{file_hash}\n".encode())
    for pin in sorted(pins, key=lambda p: p.split("==", 1)[0]):
        name, version = pin.split("==", 1)
        digest.update(f"{name}=={version}\n".encode())
    return digest.hexdigest()[:8]


def _metadata_pins() -> list[str]:
    """The four reader pins declared in package metadata, as `name==version`."""
    requirements = importlib.metadata.requires(_PACKAGE) or []
    pins: list[str] = []
    for requirement in requirements:
        match = _PIN_RE.match(requirement)
        if match is not None:
            name = match.group(1).lower()
            if name == "pdfminer-six":
                name = "pdfminer.six"
            pins.append(f"{name}=={match.group(2)}")
    if len(pins) != _PIN_COUNT:
        raise RuntimeError(f"expected {_PIN_COUNT} reader pins in metadata, found {len(pins)}")
    return pins


@cache
def rules_version() -> str:
    data_root = files("resume_lens").joinpath("data")
    return f"{RULES_REVISION}.{compute_hash(data_root, _metadata_pins())}"
