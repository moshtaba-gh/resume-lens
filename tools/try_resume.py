"""Run resume-lens on your own resumes by hand and print a readable summary.

Examples (from the resume-lens folder):

    uv run python -m tools.try_resume my_cv.pdf
    uv run python -m tools.try_resume test_resume/            # every PDF and DOCX, recursively
    uv run python -m tools.try_resume test_resume/ --brief    # one line per file
    uv run python -m tools.try_resume cv.pdf --focus "Excel, SQL, Jira"
    uv run python -m tools.try_resume cv.pdf --job job.txt    # job keywords become focus skills
    uv run python -m tools.try_resume cv.pdf --json out/      # also save the full JSON reports

Output goes to your terminal only. Nothing is sent anywhere and nothing is saved unless you
pass --json.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from resume_lens import JobReport, ResumeReport, analyze_job, analyze_resume

SUFFIXES = (".pdf", ".docx")


def _files(paths: list[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        if path.is_dir():
            found.extend(sorted(p for p in path.rglob("*") if p.suffix.lower() in SUFFIXES))
        elif path.is_file():
            found.append(path)
        else:
            print(f"not found: {path}", file=sys.stderr)
    return found


def _months(value: int | None) -> str:
    if value is None:
        return "-"
    years, months = divmod(value, 12)
    return f"{value} months ({years}y {months}m)"


def _brief(path: Path, report: ResumeReport, seconds: float) -> str:
    if report.status != "ok":
        return f"{path.name:40} {report.status}"
    total = report.findability.total if report.findability is not None else None
    warnings = ",".join(w.code for w in report.warnings) or "-"
    return (
        f"{path.name:40} ok  findability={total}  bullets={report.bullet_score}  "
        f"positions={len(report.positions)}  skills={len(report.skills)}  "
        f"warnings={warnings}  {seconds:.2f}s"
    )


def _detail(path: Path, report: ResumeReport, seconds: float) -> None:
    print("=" * 80)
    print(f"{path}  ({seconds:.2f}s)")
    print(f"status: {report.status}   rules_version: {report.rules_version}")
    if report.status != "ok":
        return

    f = report.findability
    if f is not None:
        parts = ", ".join(f"{name} {value}" for name, value in f.parts.items())
        note = " (rescaled, no focus skills)" if f.rescaled else ""
        print(f"\nfindability: {f.total}/100{note}\n  {parts}")
    print(f"bullet score: {report.bullet_score}")

    if report.warnings:
        print("\nwarnings:")
        for w in report.warnings:
            page = f" page {w.page}" if w.page is not None else ""
            print(f"  - {w.code}{page}")

    print("\nsections:")
    for s in report.sections:
        print(f"  - {s.kind:15} {s.heading or '(no heading)'}  [lines {s.start}-{s.end}]")

    c = report.contact
    if c is not None:
        print("\ncontact:")
        for label, value in (
            ("name", c.name),
            ("email", c.email),
            ("phone", c.phone),
            ("location", c.location),
        ):
            print(f"  {label:9} {value or '-'}")
        for link in c.links:
            print(f"  link      {link}")

    print(f"\nexperience: {_months(report.total_experience_months)}", end="")
    if report.open_ended_since:
        print(f", plus current role since {report.open_ended_since}", end="")
    print()
    for i, p in enumerate(report.positions):
        end = "present" if p.current else (p.end or "?")
        print(f"\n  [{i}] {p.title or '?'} @ {p.company or '?'}  {p.start or '?'} - {end}")
        if p.skills:
            print(f"      skills: {', '.join(p.skills)}")
        for b in p.bullets:
            print(f"      ({b.score}) {b.text}")
            if b.failed_rules:
                print(f"            failed: {', '.join(b.failed_rules)}")
            if b.advice:
                print(f"            advice: {', '.join(b.advice)}")

    if report.education:
        print("\neducation:")
        for e in report.education:
            dates = f"{e.start or '?'} - {e.end or '?'}"
            print(f"  - {e.degree or '?'} {e.field or ''} @ {e.institution or '?'}  {dates}")

    if report.skills:
        print("\nskills:")
        for skill in report.skills:
            canonical = skill.canonical
            arrow = f" -> {canonical}" if canonical and canonical != skill.name else ""
            print(f"  - [{skill.origin}] {skill.name}{arrow}")


def _job_summary(job: JobReport, reports: list[ResumeReport]) -> None:
    print("=" * 80)
    print(f"job status: {job.status}   title: {job.title or '-'}")
    for k in job.keywords:
        group = f" group {k.group}" if k.group is not None else ""
        print(f"  - {k.term:25} {k.level:12} weight {k.weight}{group}")
    for report in reports:
        if report.status != "ok":
            continue
        have = {(s.canonical or s.name).casefold() for s in report.skills}
        missing = [k.term for k in job.keywords if (k.canonical or k.term).casefold() not in have]
        print(f"  missing in resume: {', '.join(missing) or 'none'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("paths", nargs="+", type=Path, help="resume files or folders")
    parser.add_argument("--focus", default="", help="comma-separated focus skills")
    parser.add_argument("--job", type=Path, help="a job description as a text file")
    parser.add_argument("--brief", action="store_true", help="one line per file")
    parser.add_argument("--json", type=Path, metavar="DIR", help="save each full JSON report")
    args = parser.parse_args(argv)

    focus = [s.strip() for s in args.focus.split(",") if s.strip()]
    job: JobReport | None = None
    if args.job is not None:
        job = analyze_job(args.job.read_text(encoding="utf-8"))
        if job.status == "ok":
            focus.extend(k.term for k in job.keywords if k.term not in focus)

    files = _files(args.paths)
    if not files:
        print("no PDF or DOCX files found", file=sys.stderr)
        return 1
    if args.json is not None:
        args.json.mkdir(parents=True, exist_ok=True)

    reports: list[ResumeReport] = []
    for path in files:
        started = time.perf_counter()
        report = analyze_resume(path, focus_skills=focus or None)
        print(report.status)
        seconds = time.perf_counter() - started
        reports.append(report)
        if args.brief:
            print(_brief(path, report, seconds))
        else:
            _detail(path, report, seconds)
        if args.json is not None:
            (args.json / f"{path.name}.json").write_text(report.to_json(), encoding="utf-8")

    if job is not None and not args.brief:
        _job_summary(job, reports)
    return 0


if __name__ == "__main__":
    sys.exit(main())
