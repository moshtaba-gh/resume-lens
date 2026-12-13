# resume-lens

resume-lens gives a deterministic, explainable reading of English resumes from any field, and the keywords of job descriptions. It applies fixed rules and a bundled skill dictionary; no AI, no network access and no ML model are used.

> Pre-release: v0.1.0 is not published yet. Until then install from a checkout with `uv sync`.

## Install

```sh
pip install resume-lens
```

Python 3.12 or newer. One package: the code and the data ship together.

## Quick start

`analyze_resume` takes a path, or the bytes of a PDF or DOCX file. Bad input never raises: the report's `status` says what happened, and only an `ok` report carries scores.

```python
from resume_lens import analyze_resume

report = analyze_resume("resume.pdf")  # a path, or the bytes of a PDF or DOCX
if report.status != "ok":
    print("not scored:", report.status)  # bad input never raises
else:
    print(report.findability.total)  # 0-100
    for section in report.sections:
        print(section.kind, section.heading)
    for skill in report.skills:
        print(skill.origin, skill.name, skill.canonical)
    for position in report.positions:
        for bullet in position.bullets:
            print(bullet.score, bullet.failed_rules, bullet.advice)
    print(report.to_json())  # the contract serialisation
```

## Focus skills

Skills you want the resume to show, for example the skills a job asks for, go in `focus_skills`. Without them the skills part of the findability score is dropped and the other parts are rescaled to 100. The report says so in `findability.focus_skills_provided` and `findability.rescaled`.

```python
from resume_lens import analyze_resume

report = analyze_resume("resume.pdf", focus_skills=["Excel", "Docker"])
if report.findability is not None:
    print(report.findability.focus_skills_provided, report.findability.rescaled)
```

## Job descriptions

`analyze_job` takes the text of a job description. Only terms the dictionary knows are reported. The terms of an "X or Y" requirement share one integer `group`.

```python
from resume_lens import analyze_job

job = analyze_job("Accountant. Required: Excel or SQL. Preferred: Jira.")
if job.status == "ok":
    for keyword in job.keywords:
        print(keyword.term, keyword.level, keyword.weight, keyword.group)
```

## Reading a report

Top-level fields of `ResumeReport`:

| field | content |
|---|---|
| `rules_version` | changes whenever any rule, list, dictionary or pinned reader library changes |
| `schema_version` | integer version of this report's schema |
| `status` | `ok`, `not_english`, `no_text_layer`, `unreadable`, `too_large`; only `ok` carries scores |
| `method_note` | rule-based, no AI, cannot judge meaning |
| `text` | linear text in reading order |
| `warnings[]` | `code`, page, excerpt |
| `sections[]` | `kind`, heading as written, line range |
| `contact` | name, email, phone, links, location |
| `positions[]` | title, company, `start`, `end` as `YYYY-MM` or `YYYY`, `current`, `duration_months`, `bullets[]`, `skills[]` |
| `total_experience_months` | months across closed position ranges, overlaps counted once |
| `open_ended_since` | `YYYY-MM` start of the earliest current position, or null |
| `education[]` | degree, field, institution, start, end |
| `skills[]` | name as written, canonical name or null, `origin`, positions where it occurs |
| `bullet_score` | resume average of the bullet scores |
| `findability` | total 0-100, its parts, `focus_skills_provided` and `rescaled` |

Top-level fields of `JobReport`: `schema_version`, `rules_version`, `status`, `method_note`, `title`, and `keywords[]` with `term`, `canonical`, `level`, `weight` and `group`.

Statuses of `ResumeReport`: `ok`, `not_english`, `no_text_layer` (an image-only PDF), `unreadable`, `too_large` (over a size cap). Statuses of `JobReport`: `ok`, `not_english`, `unreadable`.

Warning codes: `two_columns`, `merged_columns`, `table`, `text_box`.

Section kinds: `header`, `summary`, `experience`, `education`, `skills`, `projects`, `certifications`, `other`.

Keyword levels: `required`, `preferred`, `unspecified`.

Findability parts: `headings`, `reading_order`, `contact`, `focus_skills`.

Origins of a skill: `declared` (listed by the resume itself) and `found` (matched in the text).

A value that cannot be determined is null; it is never guessed. Codes are open: consumers must accept codes they do not know. A current position adds to `open_ended_since`, not to `total_experience_months`, so a report never depends on today's date.

## Schemas and versioning

Each report carries an integer `schema_version`, which is also in its schema's `$id`. The JSON Schemas ship in the package. Adding a field or a code raises the version. Codes are only added, never renamed or removed. Released schemas are kept in `schemas/history/v{n}/`.

```python
from importlib.resources import files

schema_text = files("resume_lens").joinpath("schemas", "resume-report.schema.json").read_text()
print(schema_text[:40])
```

## Determinism and rules_version

The same input with the same rules gives byte-identical output. `rules_version` has the form `{RULES_REVISION}.{hash8}`: the first part is the revision of the rules, the second an 8-character hash. It changes whenever any rule, list, dictionary data or pinned reader library changes. The four reader libraries (pdfplumber, pdfminer.six, pypdfium2 and python-docx) are pinned with `==`.

## Limits

- English only.
- No OCR: an image-only PDF gives `no_text_layer`.
- Rule-based: it cannot judge meaning. Every report says so in `method_note`. Use an AI tool for a deeper review.
- Size caps: a file over a cap gives `too_large`.
- Weights and thresholds are uncalibrated; see `docs/accuracy.md`.
- No comparison between a resume and a job, and no command-line tool in 0.1.
- No ATS vendor is imitated.

## Data and licences

The code is MIT licensed. The compiled dictionary is built from the sources named in the `NOTICE` file shipped in the package (`resume_lens/data/NOTICE`), which also gives each source's version, licence and link. The current build uses ESCO v1.2.1 (English, without the transversal skills collection) and the O*NET 31.0 Database, both CC BY 4.0, plus the package's own curated supplement (MIT). The data was modified (compiled, filtered and merged); the European Commission and USDOL/ETA do not endorse this package. "O*NET" is a trademark of USDOL/ETA.

## Development

```sh
uv sync --locked
uv run pytest -q
uv run ruff check .
uv run mypy
uv run python tools/export_schemas.py --check
uv run python -m tools.accuracy_report --check
uv build
```

## Licence

MIT. See `LICENSE`.
