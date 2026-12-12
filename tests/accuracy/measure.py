"""The seven measures of acceptance.md over the fixtures. Computes and renders; prints nothing.

`measure_all()` returns a plain dict of every measured value next to its threshold. Seconds per
file are not stored, so the rendered record is reproducible. `render_markdown()` turns that dict
into the text of docs/accuracy.md.
"""

from __future__ import annotations

import json
from functools import partial
from pathlib import Path
from typing import Any

from resume_lens import JobReport, analyze_job, analyze_resume
from tests.accuracy import thresholds
from tests.accuracy.harness import (
    declared_skill_recall,
    is_deterministic,
    keyword_precision_recall,
    load_expected,
    position_accuracy,
    section_accuracy,
    time_one,
)
from tests.conftest import RESUME_FORMATS, expected_path, job_fixture_files, resume_fixture_files

# Same definition as in tests/accuracy/test_acceptance.py (checked by test_measure.py).
SINGLE_COLUMN: tuple[str, ...] = tuple(
    sorted(
        name
        for name in RESUME_FORMATS
        if name.endswith("_single")
        or name in {"nursing_table", "nursing_textbox", "detect_flush_right_dates"}
    )
)

MEASURE_LABELS: dict[str, str] = {
    "sections": "section boundaries, single-column fixtures",
    "positions": "positions and dates, single-column fixtures",
    "declared_skills": "declared-skill recall",
    "job_recall": "job keywords found (recall)",
    "job_precision": "job keywords precision",
    "determinism": "identical output for identical input",
}


def _job_report(path: Path) -> JobReport:
    return analyze_job(path.read_text(encoding="utf-8"))


def _resume_json(path: Path) -> str:
    return analyze_resume(path).to_json()


def _job_json(path: Path) -> str:
    return _job_report(path).to_json()


def _measure(threshold: float, scores: dict[str, float]) -> dict[str, Any]:
    """Mean, worst file (first in name order on ties) and every file under the threshold."""
    names = sorted(scores)
    if not names:
        return {"threshold": threshold, "mean": 1.0, "worst_file": "", "worst": 1.0, "below": []}
    worst_file = names[0]
    worst = scores[worst_file]
    for name in names[1:]:
        if scores[name] < worst:
            worst_file, worst = name, scores[name]
    return {
        "threshold": threshold,
        "mean": sum(scores[name] for name in names) / len(names),
        "worst_file": worst_file,
        "worst": worst,
        "below": [[name, scores[name]] for name in names if scores[name] < threshold],
    }


def measure_all() -> dict[str, Any]:
    resumes = sorted(resume_fixture_files(), key=lambda p: p.name)
    jobs = sorted(job_fixture_files(), key=lambda p: p.name)

    sections: dict[str, float] = {}
    positions: dict[str, float] = {}
    declared: dict[str, float] = {}
    rules_version = ""
    for path in resumes:
        expected = load_expected(expected_path(path))
        report: dict[str, Any] = json.loads(analyze_resume(path).to_json())
        rules_version = str(report["rules_version"])
        if path.name.rsplit(".", 1)[0] in SINGLE_COLUMN:
            sections[path.name] = section_accuracy(expected["sections"], report["sections"])
            positions[path.name] = position_accuracy(expected["positions"], report["positions"])
        if expected["status"] == "ok":
            declared[path.name] = declared_skill_recall(
                expected["declared_skills"], report["skills"]
            )

    job_recall: dict[str, float] = {}
    job_precision: dict[str, float] = {}
    for path in jobs:
        expected = load_expected(expected_path(path))
        report = json.loads(_job_report(path).to_json())
        precision, recall = keyword_precision_recall(expected["terms"], report["keywords"])
        job_precision[path.name] = precision
        job_recall[path.name] = recall

    determinism: dict[str, float] = {}
    for path in resumes:
        determinism[path.name] = 1.0 if is_deterministic(partial(_resume_json, path)) else 0.0
    for path in jobs:
        determinism[path.name] = 1.0 if is_deterministic(partial(_job_json, path)) else 0.0

    times = [time_one(partial(analyze_resume, path)) for path in resumes]
    times += [time_one(partial(_job_report, path)) for path in jobs]

    return {
        "sections": _measure(thresholds.SECTION_BOUNDARIES, sections),
        "positions": _measure(thresholds.POSITIONS_AND_DATES, positions),
        "declared_skills": _measure(thresholds.DECLARED_SKILL_RECALL, declared),
        "job_recall": _measure(thresholds.JOB_KEYWORD_RECALL, job_recall),
        "job_precision": _measure(thresholds.JOB_KEYWORD_PRECISION, job_precision),
        "determinism": _measure(thresholds.DETERMINISM, determinism),
        "time": {
            "threshold": thresholds.SECONDS_PER_FILE,
            "all_under": all(t < thresholds.SECONDS_PER_FILE for t in times),
        },
        "rules_version": rules_version,
        "files": {"resumes": len(resumes), "jobs": len(jobs)},
    }


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _result(entry: dict[str, Any]) -> str:
    if entry["mean"] >= entry["threshold"] and not entry["below"]:
        return "meets"
    return "below threshold"


def _row(label: str, entry: dict[str, Any]) -> str:
    return (
        f"| {label} | {_pct(entry['threshold'])} | {_pct(entry['mean'])} "
        f"| {entry['worst_file']} {_pct(entry['worst'])} | {_result(entry)} |"
    )


def render_markdown(measures: dict[str, Any]) -> str:
    rows = [_row(label, measures[key]) for key, label in MEASURE_LABELS.items()]
    time = measures["time"]
    all_under = "yes" if time["all_under"] else "no"
    time_result = "meets" if time["all_under"] else "below threshold"
    rows.append(
        f"| time per file | under {thresholds.SECONDS_PER_FILE:g} s | "
        f"all files under {thresholds.SECONDS_PER_FILE:g} s: {all_under} | - | {time_result} |"
    )

    below: list[str] = []
    for key, label in MEASURE_LABELS.items():
        for name, score in measures[key]["below"]:
            below.append(f"- `{name}`: {label}, {_pct(score)}")
    if not time["all_under"]:
        below.append("- time: not every file was under the time budget")

    lines = [
        "# Accuracy record",
        "",
        "Measured by `uv run python -m tools.accuracy_report --write` over the generated "
        "fixtures with invented people (`tests/fixtures`), rules_version "
        f"`{measures['rules_version']}`. Fixtures: {measures['files']['resumes']} resume files, "
        f"{measures['files']['jobs']} job texts. The thresholds are the proposals of "
        "`acceptance.md`; none has been validated on real resumes.",
        "",
        "| measure | at least | measured (mean) | worst file | result |",
        "|---|---|---|---|---|",
        *rows,
        "",
        "## Below threshold",
        "",
        *(below or ["None."]),
        "",
        "## Read this before trusting the numbers",
        "",
        "- The fixtures are invented and generated by this repository; the thresholds were not "
        "measured on real resumes.",
        "- The job texts are labelled only with terms the shipped dictionary can match (see story "
        "1-9); precision and recall of job keywords therefore prove the matcher, not coverage of "
        "real postings. Re-label after the ESCO and O*NET data is added.",
        "- Weights, penalties, the merged-column threshold, size caps, the language threshold and "
        "the job-title bonus are uncalibrated.",
        "- Time is checked on each run; the seconds are not recorded here so that this file is "
        "reproducible.",
    ]
    return "\n".join(lines) + "\n"
