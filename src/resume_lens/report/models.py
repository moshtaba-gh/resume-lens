"""Public pydantic models. Field names are the contract (report-contract.md).

Open enums are plain `str` fields with their known codes in `x-known-values`. Consumers must
accept unknown codes, so nothing here uses `Literal` or `Enum`.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from resume_lens.report import SCHEMA_VERSION

KNOWN_STATUS: tuple[str, ...] = ("ok", "not_english", "no_text_layer", "unreadable", "too_large")
KNOWN_JOB_STATUS: tuple[str, ...] = ("ok", "not_english", "unreadable")
KNOWN_WARNING_CODES: tuple[str, ...] = ("two_columns", "merged_columns", "table", "text_box")
KNOWN_SECTION_KINDS: tuple[str, ...] = (
    "header",
    "summary",
    "experience",
    "education",
    "skills",
    "projects",
    "certifications",
    "other",
)
KNOWN_ORIGINS: tuple[str, ...] = ("declared", "found")
KNOWN_LEVELS: tuple[str, ...] = ("required", "preferred", "unspecified")
KNOWN_FINDABILITY_PARTS: tuple[str, ...] = ("headings", "reading_order", "contact", "focus_skills")

_CONFIG = ConfigDict(
    extra="forbid",
    frozen=True,
    json_schema_serialization_defaults_required=True,
)


def _known(values: tuple[str, ...]) -> dict[str, Any]:
    return {"x-known-values": list(values)}


class ReportWarning(BaseModel):
    model_config = _CONFIG

    code: str = Field(json_schema_extra=_known(KNOWN_WARNING_CODES))
    page: int | None = None
    excerpt: str | None = None


class ReportSection(BaseModel):
    model_config = _CONFIG

    kind: str = Field(json_schema_extra=_known(KNOWN_SECTION_KINDS))
    heading: str | None = None
    start: int
    end: int


class ReportContact(BaseModel):
    model_config = _CONFIG

    name: str | None = None
    email: str | None = None
    phone: str | None = None
    links: list[str] = []
    location: str | None = None


class ReportBullet(BaseModel):
    model_config = _CONFIG

    bullet_id: int
    text: str
    score: float | None = None
    failed_rules: list[str] = []
    advice: list[str] = []


class ReportPosition(BaseModel):
    model_config = _CONFIG

    title: str | None
    company: str | None
    start: str | None
    end: str | None
    current: bool = False
    duration_months: int | None
    bullets: list[ReportBullet] = []
    skills: list[str] = []


class ReportEducation(BaseModel):
    model_config = _CONFIG

    degree: str | None = None
    field: str | None = None
    institution: str | None = None
    start: str | None = None
    end: str | None = None


class ReportSkill(BaseModel):
    model_config = _CONFIG

    name: str
    canonical: str | None = None
    origin: str = Field(json_schema_extra=_known(KNOWN_ORIGINS))
    positions: list[int] = []


class ReportFindability(BaseModel):
    model_config = _CONFIG

    total: float
    parts: dict[str, float] = Field(json_schema_extra=_known(KNOWN_FINDABILITY_PARTS))
    focus_skills_provided: bool
    rescaled: bool


class ResumeReport(BaseModel):
    model_config = _CONFIG

    rules_version: str
    schema_version: int = SCHEMA_VERSION
    status: str = Field(json_schema_extra=_known(KNOWN_STATUS))
    method_note: str
    text: str = ""
    warnings: list[ReportWarning] = []
    sections: list[ReportSection] = []
    contact: ReportContact | None = None
    positions: list[ReportPosition] = []
    total_experience_months: int | None = None
    open_ended_since: str | None = None
    education: list[ReportEducation] = []
    skills: list[ReportSkill] = []
    bullet_score: float | None = None
    findability: ReportFindability | None = None

    def to_json(self) -> str:
        return _dump(self)


class ReportKeyword(BaseModel):
    model_config = _CONFIG

    term: str
    canonical: str | None = None
    level: str = Field(json_schema_extra=_known(KNOWN_LEVELS))
    weight: float
    group: int | None = None


class JobReport(BaseModel):
    model_config = _CONFIG

    schema_version: int = SCHEMA_VERSION
    rules_version: str
    status: str = Field(json_schema_extra=_known(KNOWN_JOB_STATUS))
    method_note: str
    title: str | None = None
    keywords: list[ReportKeyword] = []

    def to_json(self) -> str:
        return _dump(self)


def _dump(model: BaseModel) -> str:
    return json.dumps(
        model.model_dump(mode="json"),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
