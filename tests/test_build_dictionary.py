from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from tools import build_dictionary as bd
from tools.build_dictionary import Raw

SKILLS_HEADER = "conceptUri,preferredLabel,altLabels,inScheme\n"
SKILLS_SCHEME = "http://data.europa.eu/esco/concept-scheme/skills"
TRANSVERSAL_SCHEME = "http://data.europa.eu/esco/concept-scheme/transversal-skills"
URI_K8S = "http://data.europa.eu/esco/skill/k8s"
URI_COMMUNICATION = "http://data.europa.eu/esco/skill/communication"
URI_PROBLEM = "http://data.europa.eu/esco/skill/problem"
URI_EMPTY = "http://data.europa.eu/esco/skill/empty"

SUPPLEMENT = (
    '[[entry]]\nslug = "python"\nname = "Python"\naliases = ["Python3"]\n\n'
    '[[entry]]\nslug = "go"\nname = "Go"\naliases = []\n'
)


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _esco(root: Path) -> Path:
    directory = root / "esco"
    _write(
        directory / "skills_en.csv",
        SKILLS_HEADER
        + f'{URI_K8S},Kubernetes,"Container orchestration\nCluster management",{SKILLS_SCHEME}\n'
        + f"{URI_COMMUNICATION},Communication,,{SKILLS_SCHEME}\n"
        + f"{URI_PROBLEM},Problem solving,,{TRANSVERSAL_SCHEME}\n"
        + f"{URI_EMPTY},,,{SKILLS_SCHEME}\n",
    )
    _write(
        directory / "transversalSkillsCollection_en.csv",
        f"conceptUri\n{URI_COMMUNICATION}\n",
    )
    return directory


def _supplement(root: Path, text: str = SUPPLEMENT) -> Path:
    return _write(root / "supplement.toml", text)


def _ids(payload: bytes) -> set[str]:
    document = json.loads(gzip.decompress(payload).decode("utf-8"))
    found: set[str] = set()
    for entry in document["entries"]:
        found.add(entry["id"])
        found.update(entry["also_ids"])
    return found


def _document(payload: bytes) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(gzip.decompress(payload).decode("utf-8"))
    return loaded


def test_supplement_ids_and_slug_checks(tmp_path: Path) -> None:
    raws = bd.read_supplement(_supplement(tmp_path))
    assert [raw.id for raw in raws] == ["supp:python", "supp:go"]
    assert all(raw.source == "supplement" and raw.kind == "skill" for raw in raws)

    with pytest.raises(ValueError, match="bad slug"):
        bd.read_supplement(
            _supplement(tmp_path / "bad", '[[entry]]\nslug = "Bad_Slug"\nname = "X"\n')
        )
    duplicate = '[[entry]]\nslug = "a"\nname = "A"\n\n[[entry]]\nslug = "a"\nname = "B"\n'
    with pytest.raises(ValueError, match="duplicate slug"):
        bd.read_supplement(_supplement(tmp_path / "dup", duplicate))


def test_esco_reader_keeps_one_of_identical_repeated_rows(tmp_path: Path) -> None:
    directory = _esco(tmp_path)
    repeated = (
        f'{URI_K8S},Kubernetes,"Container orchestration\nCluster management",{SKILLS_SCHEME}\n'
    )
    skills = directory / "skills_en.csv"
    skills.write_text(skills.read_text(encoding="utf-8") + repeated, encoding="utf-8")
    raws = bd.read_esco(directory)
    assert [raw.id for raw in raws] == [URI_K8S]


def test_esco_reader_rejects_conflicting_repeated_rows(tmp_path: Path) -> None:
    directory = _esco(tmp_path)
    skills = directory / "skills_en.csv"
    conflict = f"{URI_K8S},K8s,,{SKILLS_SCHEME}\n"
    skills.write_text(skills.read_text(encoding="utf-8") + conflict, encoding="utf-8")
    with pytest.raises(ValueError, match="conflicting rows"):
        bd.read_esco(directory)


def test_esco_reader_drops_transversal_empty_and_splits_alt_labels(tmp_path: Path) -> None:
    raws = bd.read_esco(_esco(tmp_path))
    assert [raw.id for raw in raws] == [URI_K8S]
    assert raws[0].name == "Kubernetes"
    assert raws[0].aliases == ("Container orchestration", "Cluster management")
    assert raws[0].source == "esco"


def test_transversal_concepts_never_reach_the_dictionary(tmp_path: Path) -> None:
    payload, _ = build_for(tmp_path, esco=_esco(tmp_path))
    ids = _ids(payload)
    assert URI_K8S in ids
    assert URI_COMMUNICATION not in ids
    assert URI_PROBLEM not in ids


def build_for(
    root: Path, esco: Path | None = None, onet: Path | None = None
) -> tuple[bytes, dict[str, str]]:
    return bd.build(esco, onet, _supplement(root), False)


def _onet(root: Path, with_alternates: bool = True) -> Path:
    directory = root / "onet"
    _write(
        directory / "software_skills.csv",
        "O*NET-SOC Code,Title,Workplace Example,Element ID,Element Name,Hot Technology,In Demand\n"
        "15-1252.00,Software Developers,Python,2.E.5.b,Development software,Y,Y\n"
        '15-1211.00,"Computer Systems Analysts, Other",Python,2.E.5.b,Development software,Y,N\n',
    )
    _write(
        directory / "occupation_data.csv",
        "O*NET-SOC Code,Title,Description\n"
        '15-1252.00,Software Developers,"Writes code, tests it"\n',
    )
    if with_alternates:
        _write(
            directory / "job_titles.csv",
            "O*NET-SOC Code,Title,Job Title,Short Title,Source(s)\n"
            '15-1252.00,Software Developers,Programmer,,"01,02"\n',
        )
    return directory


def test_onet_technology_rows_merge_by_key(tmp_path: Path) -> None:
    raws = bd.read_onet(_onet(tmp_path))
    technology = [raw for raw in raws if raw.id.startswith("onet:tech:")]
    assert [raw.id for raw in technology] == ["onet:tech:python"]
    assert technology[0].name == "Python"
    assert technology[0].kind == "skill"


def test_onet_occupation_is_a_title_with_alternate_titles(tmp_path: Path) -> None:
    raws = bd.read_onet(_onet(tmp_path))
    occupation = next(raw for raw in raws if raw.id == "onet:15-1252.00")
    assert occupation.kind == "title"
    assert occupation.name == "Software Developers"
    assert occupation.aliases == ("Programmer",)


def test_onet_alternate_titles_file_is_optional(tmp_path: Path) -> None:
    raws = bd.read_onet(_onet(tmp_path / "no-alt", with_alternates=False))
    occupation = next(raw for raw in raws if raw.id == "onet:15-1252.00")
    assert occupation.aliases == ()


def test_merge_precedence_and_also_ids() -> None:
    raws = [
        Raw("http://esco/kafka", "Kafka", (), "skill", "esco"),
        Raw("supp:kafka", "Kafka", (), "skill", "supplement"),
        Raw("onet:tech:kafka", "kafka", (), "skill", "onet"),
    ]
    entries, _ = bd.merge(raws, {})
    assert len(entries) == 1
    assert entries[0]["id"] == "supp:kafka"
    assert entries[0]["also_ids"] == ["http://esco/kafka", "onet:tech:kafka"]
    assert entries[0]["name"] == "Kafka"


def test_merge_uses_onet_over_esco_when_supplement_absent() -> None:
    raws = [
        Raw("http://esco/apache", "Apache Kafka", (), "skill", "esco"),
        Raw("onet:tech:kafka", "Kafka", (), "skill", "onet"),
    ]
    entries, _ = bd.merge(raws, {})
    assert entries[0]["id"] == "onet:tech:kafka"
    assert entries[0]["name"] == "Kafka"
    assert entries[0]["also_ids"] == ["http://esco/apache"]
    # The vendor variant stays a label: free text must match a label as written.
    assert entries[0]["aliases"] == ["Apache Kafka"]


def test_merge_drops_spelling_variants_but_keeps_vendor_variants() -> None:
    raws = [
        Raw("supp:excel", "Excel", ("EXCEL",), "skill", "supplement"),
        Raw("onet:tech:excel", "Microsoft Excel", (), "skill", "onet"),
    ]
    entries, _ = bd.merge(raws, {})
    assert entries[0]["name"] == "Excel"
    assert entries[0]["aliases"] == ["Microsoft Excel"]


def test_merge_rejects_two_locked_names_in_one_group() -> None:
    raws = [
        Raw("supp:a", "Alpha", (), "skill", "supplement"),
        Raw("onet:b", "ALPHA", (), "skill", "onet"),
    ]
    with pytest.raises(ValueError, match="lock conflict"):
        bd.merge(raws, {"supp:a": "Alpha", "onet:b": "Beta"})


def test_lock_keeps_name_and_adds_new_label_as_alias(tmp_path: Path) -> None:
    esco = _esco(tmp_path)
    _, first_lock = build_for(tmp_path / "first", esco=esco)
    assert first_lock[URI_K8S] == "Kubernetes"

    _write(
        esco / "skills_en.csv",
        SKILLS_HEADER + f"{URI_K8S},K8s platform,,{SKILLS_SCHEME}\n",
    )
    payload, second_lock = bd.build(
        esco, None, _supplement(tmp_path / "second"), False, lock=first_lock
    )
    entry = next(e for e in _document(payload)["entries"] if e["id"] == URI_K8S)
    assert entry["name"] == "Kubernetes"
    assert "K8s platform" in entry["aliases"]
    assert second_lock[URI_K8S] == "Kubernetes"


def test_check_lock_raises_on_removed_or_renamed_id() -> None:
    with pytest.raises(ValueError, match="removed"):
        bd.check_lock({"a": "A"}, {})
    with pytest.raises(ValueError, match="renamed"):
        bd.check_lock({"a": "A"}, {"a": "B"})
    bd.check_lock({"a": "A"}, {"a": "A", "b": "B"})


def test_short_lower_case_esco_alias_is_dropped_but_supplement_go_kept(tmp_path: Path) -> None:
    esco = _write(
        tmp_path / "esco" / "skills_en.csv",
        SKILLS_HEADER + f'http://x/lang,Coding languages,"go\nAssembly",{SKILLS_SCHEME}\n',
    )
    directory = esco.parent
    _write(directory / "transversalSkillsCollection_en.csv", "conceptUri\n")
    payload, _ = build_for(tmp_path, esco=directory)
    entries = {e["id"]: e for e in _document(payload)["entries"]}
    assert entries["supp:go"]["name"] == "Go"
    assert entries["http://x/lang"]["aliases"] == ["Assembly"]


def test_build_is_deterministic_and_sorted(tmp_path: Path) -> None:
    esco = _esco(tmp_path)
    first, _ = build_for(tmp_path / "a", esco=esco)
    second, _ = build_for(tmp_path / "b", esco=esco)
    assert first == second
    assert first[4:8] == b"\x00\x00\x00\x00"
    document = _document(first)
    ids = [entry["id"] for entry in document["entries"]]
    assert ids == sorted(ids)
    assert document["format"] == 1
    assert document["sources"] == ["esco", "supplement"]


def test_require_all_fails_when_a_source_is_missing(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    code = bd.main(
        [
            "--esco",
            str(tmp_path / "missing-esco"),
            "--onet",
            str(tmp_path / "missing-onet"),
            "--supplement",
            str(_supplement(tmp_path)),
            "--out",
            str(out),
            "--require-all",
        ]
    )
    assert code == 1
    assert not (out / "dictionary.json.gz").exists()


def test_supplement_only_build_writes_both_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    code = bd.main(
        [
            "--esco",
            str(tmp_path / "missing-esco"),
            "--onet",
            str(tmp_path / "missing-onet"),
            "--supplement",
            str(_supplement(tmp_path)),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert (out / "dictionary.json.gz").is_file()
    assert (out / "canonical_names.lock").read_text(encoding="utf-8").endswith("}\n")
    printed = capsys.readouterr().out
    assert "skipped: esco" in printed
    assert "skipped: onet" in printed


def test_locked_id_missing_from_all_sources_makes_main_fail(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "canonical_names.lock").write_text(
        json.dumps({"http://gone": "Gone"}) + "\n", encoding="utf-8"
    )
    code = bd.main(
        [
            "--esco",
            str(_esco(tmp_path)),
            "--onet",
            str(tmp_path / "missing-onet"),
            "--supplement",
            str(_supplement(tmp_path)),
            "--out",
            str(out),
        ]
    )
    assert code == 1


def test_verify_transversal_reports_overlap(tmp_path: Path) -> None:
    payload, _ = build_for(tmp_path, esco=_esco(tmp_path))
    listed = _write(tmp_path / "listed.csv", f"conceptUri\n{URI_K8S}\n")
    unlisted = _write(tmp_path / "unlisted.csv", "conceptUri\nhttp://nothing\n")
    assert bd.verify_transversal(payload, listed) == [URI_K8S]
    assert bd.verify_transversal(payload, unlisted) == []


def test_main_creates_missing_out_directory(tmp_path: Path) -> None:
    out = tmp_path / "new" / "data"
    code = bd.main(
        [
            "--esco",
            str(tmp_path / "missing-esco"),
            "--onet",
            str(tmp_path / "missing-onet"),
            "--supplement",
            str(_supplement(tmp_path)),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert (out / "dictionary.json.gz").is_file()
