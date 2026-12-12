"""Internal frozen model shared by every stage (AD-13).

Stages exchange only these types. Later stories may add fields with defaults only.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

STATUS_OK = "ok"
STATUS_NOT_ENGLISH = "not_english"
STATUS_NO_TEXT_LAYER = "no_text_layer"
STATUS_UNREADABLE = "unreadable"
STATUS_TOO_LARGE = "too_large"


@dataclass(frozen=True, slots=True)
class BBox:
    x0: float
    top: float
    x1: float
    bottom: float


@dataclass(frozen=True, slots=True)
class Word:
    id: int
    text: str
    page: int
    bbox: BBox
    font_name: str | None
    size: float | None
    bold: bool


@dataclass(frozen=True, slots=True)
class Paragraph:
    id: int
    text: str
    page: int
    style: str | None = None
    bold: bool = False


@dataclass(frozen=True, slots=True)
class Region:
    """A table or text box annotation over the flat text stream (AD-1)."""

    kind: (
        str  # "table" | "text_box" | "columns" | "layout_table" (columns, layout_table: DOCX only)
    )
    page: int
    ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Document:
    source_format: str  # "pdf" | "docx"
    page_count: int
    words: tuple[Word, ...] = ()
    paragraphs: tuple[Paragraph, ...] = ()
    regions: tuple[Region, ...] = ()
    page_sizes: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True, slots=True)
class ReadResult:
    status: str
    document: Document | None


@dataclass(frozen=True, slots=True)
class Line:
    index: int
    text: str  # never contains "\n"
    page: int
    marker: str | None = None
    bbox: BBox | None = None


@dataclass(frozen=True, slots=True)
class LayoutWarning:
    code: str
    page: int | None
    excerpt: str | None


@dataclass(frozen=True, slots=True)
class LayoutResult:
    lines: tuple[Line, ...]
    warnings: tuple[LayoutWarning, ...] = ()
    regions: tuple[Region, ...] = ()


@dataclass(frozen=True, slots=True)
class Section:
    """Half-open range over Line.index, including the heading line (AD-15)."""

    kind: str
    heading_line: int | None
    heading_text: str | None
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class Contact:
    name: str | None
    email: str | None
    phone: str | None
    location: str | None = None
    links: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Bullet:
    bullet_id: int
    lines: tuple[int, ...]
    text: str


@dataclass(frozen=True, slots=True)
class Position:
    title: str | None
    company: str | None
    start: str | None
    end: str | None
    current: bool
    duration_months: int | None
    bullets: tuple[Bullet, ...] = ()
    skill_lines: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class Education:
    degree: str | None
    field: str | None
    institution: str | None
    start: str | None
    end: str | None


@dataclass(frozen=True, slots=True)
class FieldsResult:
    contact: Contact | None = None
    positions: tuple[Position, ...] = ()
    education: tuple[Education, ...] = ()
    total_experience_months: int | None = None
    open_ended_since: str | None = None


@dataclass(frozen=True, slots=True)
class Skill:
    name: str
    key: str
    canonical: str | None
    origin: str  # "declared" | "found"
    lines: tuple[int, ...] = ()
    position_indices: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class BulletResult:
    bullet_id: int
    score: Fraction
    failed_rules: tuple[str, ...] = ()
    advice: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class FindabilityResult:
    parts: tuple[tuple[str, Fraction], ...]
    total: Fraction
    focus_skills_provided: bool
    rescaled: bool


@dataclass(frozen=True, slots=True)
class ScoringResult:
    bullets: tuple[BulletResult, ...] = ()
    bullet_score: Fraction | None = None
    findability: FindabilityResult | None = None


@dataclass(frozen=True, slots=True)
class JobKeyword:
    term: str
    canonical: str | None
    level: str  # "required" | "preferred" | "unspecified"
    weight: Fraction
    group: int | None


@dataclass(frozen=True, slots=True)
class JobResult:
    title: str | None = None
    keywords: tuple[JobKeyword, ...] = ()
