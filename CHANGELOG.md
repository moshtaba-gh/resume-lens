# Changelog

All notable changes to resume-lens. Versions follow the rules in the README ("Schemas and versioning").

## [0.1.0] - 2026-12-14

First release.

- Read PDF and DOCX resumes into text in reading order, with layout warnings (`two_columns`, `merged_columns`, `table`, `text_box`).
- Split a resume into sections; extract contact details, positions (dates, duration, bullets) and education.
- Declared and found skills, with canonical names from the bundled dictionary.
- Bullet structure score with named failed rules and advice codes.
- 0-100 Findability Score with its parts; optional focus skills.
- Job-description keywords with level, weight and "X or Y" groups.
- JSON Schemas for both reports (`schema_version` 1), shipped in the package and copied to `schemas/history/v1/`.
- `rules_version` on every report; deterministic output, no network, no AI.
- Bundled dictionary built from ESCO v1.2.1 (without the transversal skills collection), O*NET 31.0 and a curated supplement; attribution in NOTICE.
- In free text a skill is found only when one of its names is written in full: "Microsoft Teams" is found, "teams" is not. A resume's own skills list may drop the vendor ("Teams").
- Known limits: every weight and threshold is uncalibrated (see docs/accuracy.md).
