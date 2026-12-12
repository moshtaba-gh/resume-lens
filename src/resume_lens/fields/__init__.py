"""Contact, positions, bullets, dates and education (AD-16, AD-19). Story 4.

`extract_fields` is the only public function. It is pure and deterministic: no clock, no
environment, no locale. Every pattern and word list comes from `[fields]` in data/rules.toml.
"""

from __future__ import annotations

from resume_lens import rules
from resume_lens.fields import dates
from resume_lens.fields.contact import extract_contact
from resume_lens.fields.education import extract_education
from resume_lens.fields.positions import extract_positions
from resume_lens.model import FieldsResult, Line, Section


def extract_fields(lines: tuple[Line, ...], sections: tuple[Section, ...]) -> FieldsResult:
    """Contact, positions (with bullets and skill lines), education and the experience totals."""
    cfg = rules.load_rules()["fields"]
    contact = extract_contact(lines, sections, cfg["contact"])
    positions = extract_positions(lines, sections, cfg["positions"])
    education = extract_education(lines, sections, cfg["education"])
    return FieldsResult(
        contact=contact,
        positions=positions,
        education=education,
        total_experience_months=dates.total_experience_months(positions),
        open_ended_since=dates.open_ended_since(positions),
    )
