"""JSON Schemas for the two public reports (AD-3)."""

from __future__ import annotations

import json
from typing import Any

from resume_lens.report import SCHEMA_VERSION
from resume_lens.report.models import JobReport, ResumeReport

_DRAFT = "https://json-schema.org/draft/2020-12/schema"
_KEYED_CONTAINERS = ("properties", "$defs")


def _with_identity(name: str, schema: dict[str, Any]) -> dict[str, Any]:
    return {
        **schema,
        "$schema": _DRAFT,
        "$id": f"urn:resume-lens:schema:{name}:v{SCHEMA_VERSION}",
    }


def resume_report_schema() -> dict[str, Any]:
    schema: dict[str, Any] = ResumeReport.model_json_schema(mode="serialization")
    return _with_identity("resume-report", schema)


def job_report_schema() -> dict[str, Any]:
    schema: dict[str, Any] = JobReport.model_json_schema(mode="serialization")
    return _with_identity("job-report", schema)


def schema_text(schema: dict[str, Any]) -> str:
    return json.dumps(schema, sort_keys=True, indent=2) + "\n"


def missing_in_current(old: Any, new: Any, path: str = "#") -> list[str]:
    """Paths of every property, `$defs` name or `x-known-values` entry in `old` missing from `new`.

    Adding anything to `new` is never reported; removing or renaming is.
    """
    missing: list[str] = []
    if isinstance(old, dict):
        new_dict: dict[str, Any] = new if isinstance(new, dict) else {}
        for key, old_value in old.items():
            here = f"{path}/{key}"
            if key in _KEYED_CONTAINERS and isinstance(old_value, dict):
                new_container = new_dict.get(key)
                new_container = new_container if isinstance(new_container, dict) else {}
                for name, old_child in old_value.items():
                    child_path = f"{here}/{name}"
                    if name not in new_container:
                        missing.append(child_path)
                    else:
                        missing.extend(
                            missing_in_current(old_child, new_container[name], child_path)
                        )
            elif key == "x-known-values" and isinstance(old_value, list):
                new_values = new_dict.get(key)
                new_values = new_values if isinstance(new_values, list) else []
                for value in old_value:
                    if value not in new_values:
                        missing.append(f"{here}/{value}")
            else:
                missing.extend(missing_in_current(old_value, new_dict.get(key), here))
    elif isinstance(old, list):
        new_list: list[Any] = new if isinstance(new, list) else []
        for index, old_item in enumerate(old):
            item_new = new_list[index] if index < len(new_list) else None
            missing.extend(missing_in_current(old_item, item_new, f"{path}[{index}]"))
    return missing
