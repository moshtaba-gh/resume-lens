"""Compile ESCO, O*NET and tools/supplement.toml into the committed lexicon data.

Writes src/resume_lens/data/dictionary.json.gz and canonical_names.lock. Same inputs give
byte-identical output. A source whose raw directory is missing is skipped with a notice,
unless --require-all. The supplement is always required.

--verify-transversal FILE checks the committed dictionary against a real ESCO transversal
collection CSV and prints every shared concept id (nothing when there is no overlap).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import re
import sys
import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from resume_lens import rules
from resume_lens.lexicon import key, written_key

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ESCO = ROOT / "data-raw" / "esco"
DEFAULT_ONET = ROOT / "data-raw" / "onet"
DEFAULT_SUPPLEMENT = ROOT / "tools" / "supplement.toml"
DEFAULT_OUT = ROOT / "src" / "resume_lens" / "data"

DICTIONARY_NAME = "dictionary.json.gz"
LOCK_NAME = "canonical_names.lock"
FORMAT = 1

# Source file names and columns: check against the real downloads (story 1-5, Owner steps).
ESCO_SKILLS = "skills_en.csv"
ESCO_TRANSVERSAL = "transversalSkillsCollection_en.csv"
ESCO_SKILL_COLUMNS = ("conceptUri", "preferredLabel", "altLabels", "inScheme")
ESCO_TRANSVERSAL_COLUMNS = ("conceptUri",)
# O*NET 31.0 ships CSV only; 30.3 renamed Technology Skills to Software Skills and
# Alternate Titles to Job Titles.
ONET_TECHNOLOGY = "software_skills.csv"
ONET_TECHNOLOGY_COLUMNS = ("Workplace Example",)
ONET_OCCUPATIONS = "occupation_data.csv"
ONET_OCCUPATION_COLUMNS = ("O*NET-SOC Code", "Title")
ONET_ALTERNATE_TITLES = "job_titles.csv"
ONET_ALTERNATE_COLUMNS = ("O*NET-SOC Code", "Job Title")

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9+#._-]*$")
RANK = {"supplement": 0, "onet": 1, "esco": 2}


@dataclass(frozen=True, slots=True)
class Raw:
    id: str
    name: str
    aliases: tuple[str, ...]
    kind: str  # "skill" or "title"
    source: str  # "supplement", "onet" or "esco"


def _short_max_len() -> int:
    value: int = rules.load_rules()["lexicon"]["short_name_max_len"]
    return value


def _is_dropped_short(label: str) -> bool:
    """Lower-case labels of short names only add noise: they are dropped from ESCO and O*NET."""
    return len(label) <= _short_max_len() and label == label.lower() and label.isalpha()


def _open_rows(
    path: Path, columns: Sequence[str], delimiter: str = ","
) -> Iterator[dict[str, str]]:
    """Rows of a UTF-8 (BOM tolerated) delimited file. A missing required column raises."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        header = reader.fieldnames or []
        missing = [name for name in columns if name not in header]
        if missing:
            raise ValueError(f"{path.name}: missing column(s) {', '.join(missing)}")
        for row in reader:
            yield {name: (row.get(name) or "") for name in header}


def read_supplement(path: Path) -> list[Raw]:
    with path.open("rb") as handle:
        document = tomllib.load(handle)
    raws: list[Raw] = []
    seen: set[str] = set()
    for item in document.get("entry", []):
        slug = str(item["slug"])
        if not SLUG_PATTERN.fullmatch(slug):
            raise ValueError(f"supplement: bad slug {slug!r}")
        if slug in seen:
            raise ValueError(f"supplement: duplicate slug {slug!r}")
        seen.add(slug)
        raws.append(
            Raw(
                id=f"supp:{slug}",
                name=str(item["name"]),
                aliases=tuple(str(alias) for alias in item.get("aliases", [])),
                kind="skill",
                source="supplement",
            )
        )
    return raws


def read_esco(directory: Path) -> list[Raw]:
    transversal = {
        row["conceptUri"]
        for row in _open_rows(directory / ESCO_TRANSVERSAL, ESCO_TRANSVERSAL_COLUMNS)
    }
    raws: list[Raw] = []
    read: dict[str, tuple[str, str, str]] = {}
    for row in _open_rows(directory / ESCO_SKILLS, ESCO_SKILL_COLUMNS):
        uri = row["conceptUri"].strip()
        name = row["preferredLabel"].strip()
        if not uri or not name:
            continue
        # ESCO v1.2.1 lists some concepts twice, differing only in modifiedDate: keep one.
        content = (name, row["altLabels"], row["inScheme"])
        if uri in read:
            if read[uri] != content:
                raise ValueError(f"{ESCO_SKILLS}: conflicting rows for {uri}")
            continue
        read[uri] = content
        if uri in transversal or "transversal" in row["inScheme"].casefold():
            continue
        if _is_dropped_short(name):
            continue
        aliases = tuple(
            label
            for label in (part.strip() for part in row["altLabels"].split("\n"))
            if label and not _is_dropped_short(label)
        )
        raws.append(Raw(uri, name, aliases, "skill", "esco"))
    return raws


def read_onet(directory: Path) -> list[Raw]:
    raws: list[Raw] = []

    examples: dict[str, set[str]] = {}
    for row in _open_rows(directory / ONET_TECHNOLOGY, ONET_TECHNOLOGY_COLUMNS):
        example = row["Workplace Example"].strip()
        group = key(example)
        if group:
            examples.setdefault(group, set()).add(example)
    for group, labels in sorted(examples.items()):
        ordered = sorted(labels)
        name = ordered[0]
        if _is_dropped_short(name):
            continue
        aliases = tuple(label for label in ordered[1:] if not _is_dropped_short(label))
        raws.append(Raw(f"onet:tech:{group.replace(' ', '-')}", name, aliases, "skill", "onet"))

    alternates: dict[str, set[str]] = {}
    alternate_path = directory / ONET_ALTERNATE_TITLES
    if alternate_path.exists():
        for row in _open_rows(alternate_path, ONET_ALTERNATE_COLUMNS):
            code = row["O*NET-SOC Code"].strip()
            title = row["Job Title"].strip()
            if code and title:
                alternates.setdefault(code, set()).add(title)
    for row in _open_rows(directory / ONET_OCCUPATIONS, ONET_OCCUPATION_COLUMNS):
        code = row["O*NET-SOC Code"].strip()
        title = row["Title"].strip()
        if not code or not title or _is_dropped_short(title):
            continue
        aliases = tuple(
            sorted(
                label
                for label in alternates.get(code, set())
                if label != title and not _is_dropped_short(label)
            )
        )
        raws.append(Raw(f"onet:{code}", title, aliases, "title", "onet"))
    return raws


def merge(raws: Sequence[Raw], lock: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Merge raws that share a canonical-name key (AD-6). Returns entries and the grown lock."""
    ordered = sorted(raws, key=lambda raw: (RANK[raw.source], raw.id))
    seen_ids: set[str] = set()
    groups: dict[tuple[str, str], list[Raw]] = {}
    for raw in ordered:
        if raw.id in seen_ids:
            raise ValueError(f"duplicate id {raw.id}")
        seen_ids.add(raw.id)
        group_key = key(raw.name)
        if not group_key:
            continue  # a name with no matchable text cannot be an entry
        groups.setdefault((raw.kind, group_key), []).append(raw)

    entries: list[dict[str, Any]] = []
    grown = dict(lock)
    for (kind, _), members in groups.items():
        primary = members[0]
        ids = sorted({member.id for member in members})
        locked = [item for item in ids if item in lock]
        locked_names = {lock[item] for item in locked}
        if len(locked_names) > 1:
            raise ValueError(f"lock conflict for {ids}: {sorted(locked_names)}")
        name = lock[locked[0]] if locked else primary.name
        canonical_written = written_key(name)

        labels: list[str] = []
        for member in members:
            labels.append(member.name)
            labels.extend(member.aliases)
        aliases: set[str] = set()
        for label in labels:
            if label == name:
                continue
            # Drop spelling variants of the name only; a vendor variant ("PowerPoint" beside
            # "Microsoft PowerPoint") stays, because free text must match a label as written.
            if len(label) > _short_max_len() and written_key(label) == canonical_written:
                continue
            aliases.add(label)

        also_ids = sorted(member.id for member in members if member.id != primary.id)
        entries.append(
            {
                "id": primary.id,
                "name": name,
                "kind": kind,
                "also_ids": also_ids,
                "aliases": sorted(aliases, key=lambda alias: (alias.casefold(), alias)),
            }
        )
        for entry_id in [primary.id, *also_ids]:
            grown.setdefault(entry_id, name)

    entries.sort(key=lambda entry: str(entry["id"]))
    return entries, grown


def check_lock(old: dict[str, str], new: dict[str, str]) -> None:
    for entry_id, name in old.items():
        if entry_id not in new:
            raise ValueError(f"locked id removed: {entry_id}")
        if new[entry_id] != name:
            raise ValueError(f"locked id renamed: {entry_id} ({name!r} -> {new[entry_id]!r})")


def _present_ids(entries: Sequence[dict[str, Any]]) -> set[str]:
    present: set[str] = set()
    for entry in entries:
        present.add(str(entry["id"]))
        present.update(str(item) for item in entry["also_ids"])
    return present


def _usable(name: str, directory: Path | None, require_all: bool) -> bool:
    if directory is not None and directory.is_dir():
        return True
    if require_all:
        raise ValueError(f"{name}: no directory {directory}")
    print(f"skipped: {name} (no {directory if directory is not None else 'directory given'})")
    return False


def build(
    esco: Path | None,
    onet: Path | None,
    supplement: Path,
    require_all: bool,
    lock: dict[str, str] | None = None,
) -> tuple[bytes, dict[str, str]]:
    """Return the gzip bytes of dictionary.json and the grown canonical-name lock."""
    old_lock = dict(lock or {})
    raws = read_supplement(supplement)
    sources = ["supplement"]
    if _usable("esco", esco, require_all) and esco is not None:
        raws.extend(read_esco(esco))
        sources.append("esco")
    if _usable("onet", onet, require_all) and onet is not None:
        raws.extend(read_onet(onet))
        sources.append("onet")

    entries, new_lock = merge(raws, old_lock)
    missing = sorted(item for item in old_lock if item not in _present_ids(entries))
    if missing:
        raise ValueError(f"locked id no longer in any source (remove it by hand): {missing}")
    check_lock(old_lock, new_lock)

    document = {"format": FORMAT, "sources": sorted(sources), "entries": entries}
    payload = json.dumps(
        document, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, mtime=0, compresslevel=9) as gz:
        gz.write(payload)
    return buffer.getvalue(), new_lock


def verify_transversal(dictionary_bytes: bytes, csv_path: Path) -> list[str]:
    document = json.loads(gzip.decompress(dictionary_bytes).decode("utf-8"))
    ids: set[str] = set()
    for entry in document["entries"]:
        ids.add(str(entry["id"]))
        ids.update(str(item) for item in entry["also_ids"])
    uris = {row["conceptUri"] for row in _open_rows(csv_path, ("conceptUri",))}
    return sorted(ids & uris)


def _lock_text(lock: dict[str, str]) -> bytes:
    text = json.dumps(lock, sort_keys=True, indent=1, ensure_ascii=False) + "\n"
    return text.encode("utf-8")


def _read_lock(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    loaded = json.loads(path.read_text(encoding="utf-8"))
    return {str(item): str(name) for item, name in loaded.items()}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esco", type=Path, default=DEFAULT_ESCO, help="ESCO CSV directory")
    parser.add_argument("--onet", type=Path, default=DEFAULT_ONET, help="O*NET text directory")
    parser.add_argument("--supplement", type=Path, default=DEFAULT_SUPPLEMENT)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="data directory to write")
    parser.add_argument(
        "--require-all", action="store_true", help="fail if ESCO or O*NET is missing"
    )
    parser.add_argument(
        "--verify-transversal",
        type=Path,
        metavar="FILE",
        help="check the committed dictionary against a real transversal CSV",
    )
    args = parser.parse_args(argv)
    try:
        if args.verify_transversal is not None:
            dictionary = (args.out / DICTIONARY_NAME).read_bytes()
            found = verify_transversal(dictionary, args.verify_transversal)
            for item in found:
                print(item)
            return 1 if found else 0

        lock_path = args.out / LOCK_NAME
        payload, new_lock = build(
            args.esco,
            args.onet,
            args.supplement,
            args.require_all,
            lock=_read_lock(lock_path),
        )
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / DICTIONARY_NAME).write_bytes(payload)
        lock_path.write_bytes(_lock_text(new_lock))
        print(f"wrote {args.out / DICTIONARY_NAME}")
        print(f"wrote {lock_path}")
        return 0
    except (OSError, ValueError, KeyError, tomllib.TOMLDecodeError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
