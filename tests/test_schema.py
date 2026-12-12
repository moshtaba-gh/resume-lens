from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import jsonschema  # type: ignore[import-untyped]
import pytest

import resume_lens
from resume_lens.model import (
    STATUS_NOT_ENGLISH,
    STATUS_OK,
    JobKeyword,
    JobResult,
    LayoutResult,
    LayoutWarning,
    Line,
    Section,
)
from resume_lens.report import SCHEMA_VERSION
from resume_lens.report.build import build_job_report, build_resume_report
from resume_lens.report.schema import (
    job_report_schema,
    missing_in_current,
    resume_report_schema,
    schema_text,
)

SCHEMA_DIR = Path(resume_lens.__file__).resolve().parent / "schemas"
HISTORY_DIR = SCHEMA_DIR / "history"
COMMITTED = {
    "resume-report.schema.json": resume_report_schema,
    "job-report.schema.json": job_report_schema,
}


@pytest.mark.parametrize("filename", sorted(COMMITTED))
def test_committed_schema_matches_generated(filename: str) -> None:
    generated = schema_text(COMMITTED[filename]())
    committed = (SCHEMA_DIR / filename).read_text(encoding="utf-8")
    assert committed == generated
    assert json.loads(committed) == json.loads(generated)


@pytest.mark.parametrize(
    ("schema", "name"),
    [(resume_report_schema(), "resume-report"), (job_report_schema(), "job-report")],
)
def test_id_carries_schema_version(schema: dict[str, Any], name: str) -> None:
    assert schema["$id"] == f"urn:resume-lens:schema:{name}:v{SCHEMA_VERSION}"
    assert schema["$id"].endswith(f":v{SCHEMA_VERSION}")
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["properties"]["schema_version"]["default"] == SCHEMA_VERSION


def _walk_keys(node: Any, found: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            found.append(key)
            _walk_keys(value, found)
    elif isinstance(node, list):
        for item in node:
            _walk_keys(item, found)


@pytest.mark.parametrize("schema", [resume_report_schema(), job_report_schema()])
def test_no_enum_keyword_is_used(schema: dict[str, Any]) -> None:
    keys: list[str] = []
    _walk_keys(schema, keys)
    assert "enum" not in keys


def test_open_enum_fields_declare_known_values() -> None:
    resume = resume_report_schema()
    assert resume["properties"]["status"]["x-known-values"] == [
        "ok",
        "not_english",
        "no_text_layer",
        "unreadable",
        "too_large",
    ]
    defs = resume["$defs"]
    assert defs["ReportWarning"]["properties"]["code"]["x-known-values"] == [
        "two_columns",
        "merged_columns",
        "table",
        "text_box",
    ]
    assert "x-known-values" in defs["ReportSection"]["properties"]["kind"]
    assert defs["ReportSkill"]["properties"]["origin"]["x-known-values"] == ["declared", "found"]

    job = job_report_schema()
    assert job["properties"]["status"]["x-known-values"] == ["ok", "not_english", "unreadable"]
    assert job["$defs"]["ReportKeyword"]["properties"]["level"]["x-known-values"] == [
        "required",
        "preferred",
        "unspecified",
    ]


def _validator(schema: dict[str, Any]) -> jsonschema.Draft202012Validator:
    jsonschema.Draft202012Validator.check_schema(schema)
    return jsonschema.Draft202012Validator(schema)


def _ok_resume_instance() -> dict[str, Any]:
    layout = LayoutResult(
        lines=(Line(0, "Jane Example", 1), Line(1, "Summary", 1)),
        warnings=(LayoutWarning("two_columns", 1, None),),
    )
    report = build_resume_report(
        STATUS_OK,
        layout=layout,
        sections=(Section("header", None, None, 0, 1), Section("summary", 1, "Summary", 1, 2)),
    )
    return report.model_dump(mode="json")


def test_ok_resume_sample_validates() -> None:
    _validator(resume_report_schema()).validate(_ok_resume_instance())
    committed = json.loads((SCHEMA_DIR / "resume-report.schema.json").read_text("utf-8"))
    _validator(committed).validate(_ok_resume_instance())


def test_non_ok_resume_sample_validates() -> None:
    instance = build_resume_report(STATUS_NOT_ENGLISH).model_dump(mode="json")
    _validator(resume_report_schema()).validate(instance)


def test_ok_job_sample_validates() -> None:
    result = JobResult(
        title="Nurse",
        keywords=(JobKeyword("SQL", None, "required", Fraction(1), None),),
    )
    instance = build_job_report(STATUS_OK, result).model_dump(mode="json")
    _validator(job_report_schema()).validate(instance)


def test_non_ok_job_sample_validates() -> None:
    instance = build_job_report("unreadable").model_dump(mode="json")
    _validator(job_report_schema()).validate(instance)


def test_missing_in_current_reports_removed_property() -> None:
    old = {"properties": {"a": {"type": "string"}, "b": {"type": "integer"}}}
    new = {"properties": {"a": {"type": "string"}}}
    assert missing_in_current(old, new) == ["#/properties/b"]


def test_missing_in_current_reports_removed_code() -> None:
    old = {"properties": {"code": {"type": "string", "x-known-values": ["table", "text_box"]}}}
    new = {"properties": {"code": {"type": "string", "x-known-values": ["table"]}}}
    assert missing_in_current(old, new) == ["#/properties/code/x-known-values/text_box"]


def test_missing_in_current_reports_removed_def() -> None:
    old = {"$defs": {"Gone": {"type": "object"}, "Kept": {"type": "object"}}}
    new = {"$defs": {"Kept": {"type": "object"}}}
    assert missing_in_current(old, new) == ["#/$defs/Gone"]


def test_missing_in_current_ignores_added_property() -> None:
    old = {"properties": {"a": {"type": "string"}}}
    new = {
        "properties": {
            "a": {"type": "string"},
            "added": {"type": "string"},
        },
    }
    assert missing_in_current(old, new) == []


def test_missing_in_current_ignores_added_code() -> None:
    old = {"properties": {"code": {"x-known-values": ["table"]}}}
    new = {"properties": {"code": {"x-known-values": ["table", "new_code"]}}}
    assert missing_in_current(old, new) == []


def test_missing_in_current_recurses_into_lists() -> None:
    old = {"anyOf": [{"properties": {"gone": {}}}, {"type": "null"}]}
    new = {"anyOf": [{"properties": {}}, {"type": "null"}]}
    assert missing_in_current(old, new) == ["#/anyOf[0]/properties/gone"]


def test_every_history_schema_is_covered_by_the_current_one() -> None:
    """Story 10 copied v1 into schemas/history/v1/, so this checks that release."""
    if HISTORY_DIR.is_dir():
        for version_dir in sorted(HISTORY_DIR.glob("v*")):
            for path in sorted(version_dir.glob("*.schema.json")):
                old = json.loads(path.read_text(encoding="utf-8"))
                assert missing_in_current(old, COMMITTED[path.name]()) == [], str(path)
