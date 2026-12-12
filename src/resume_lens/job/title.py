"""Job title rule (scoring-rules.md, "Job title"; story 9).

Labels, the word limit, the final-char list and the strip characters come from `rules.toml`
`[job]` inside the function (AD-7).
"""

from __future__ import annotations

from typing import Any

from resume_lens import rules
from resume_lens.job.text import line_heading, trim_unit, words


def _label_line(line: str, cfg: dict[str, Any], labels: set[tuple[str, ...]]) -> tuple[bool, str]:
    """(is a label line, its stripped value). A label line has ":" after a known label."""
    index = line.find(str(cfg["label_separator"]))
    if index <= 0 or words(line[:index]) not in labels:
        return False, ""
    return True, trim_unit(line[index + 1 :])


def extract_title(text: str) -> str | None:
    cfg: dict[str, Any] = rules.load_rules()["job"]
    labels = {words(label) for label in cfg["title_labels"]}
    lines = text.splitlines()

    # (a) the first labelled line with a non-empty value, in document order
    for line in lines:
        is_label, value = _label_line(line, cfg, labels)
        if is_label and value:
            return value

    # (b) the first non-empty line, if it is short enough and not a heading or label
    first_raw = next((line for line in lines if line.strip()), None)
    if first_raw is None:
        return None
    first = trim_unit(first_raw)
    if not first:
        return None
    if _label_line(first, cfg, labels)[0]:
        return None
    if len(first.split()) > int(cfg["title_max_words"]):
        return None
    if first.endswith(tuple(cfg["title_reject_final_chars"])):
        return None
    if line_heading(first) is not None:
        return None
    return first
