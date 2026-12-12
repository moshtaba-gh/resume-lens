# Changelog

All notable changes to resume-lens. Versions follow the rules in the README ("Schemas and versioning").

## [0.1.0] - Unreleased

First release.

- Read PDF and DOCX resumes into text in reading order, with layout warnings (`two_columns`, `merged_columns`, `table`, `text_box`).
- Split a resume into sections; extract contact details, positions (dates, duration, bullets) and education.
- Declared and found skills, with canonical names from the bundled dictionary.
- Bullet structure score with named failed rules and advice codes.
- 0-100 Findability Score with its parts; optional focus skills.
- Job-description keywords with level, weight and "X or Y" groups.
- JSON Schemas for both reports (`schema_version` 1), shipped in the package and copied to `schemas/history/v1/`.
- `rules_version` on every report; deterministic output, no network, no AI.
- Known limits: the bundled dictionary may be a small curated supplement until the ESCO and O*NET data is added (see NOTICE); every weight and threshold is uncalibrated (see docs/accuracy.md).
