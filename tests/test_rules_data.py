"""The read and layout sections of rules.toml exist with the right types."""

from __future__ import annotations

import re
from typing import Any

from resume_lens import rules
from resume_lens.job.text import words
from resume_lens.scoring.bullets import RULE_CHECKS


def _section(*path: str) -> dict[str, Any]:
    node: Any = rules.load_rules()
    for key in path:
        node = node[key]
    assert isinstance(node, dict)
    return node


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _str_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def test_report_section_is_kept() -> None:
    assert isinstance(_section("report")["method_note"], str)


def test_lexicon_table() -> None:
    lexicon = _section("lexicon")
    assert isinstance(lexicon["short_name_max_len"], int)
    assert lexicon["short_name_max_len"] >= 1
    assert isinstance(lexicon["short_name_neighbours"], str)
    assert lexicon["short_name_neighbours"]
    for key in ("vendor_prefixes", "vendor_keep_whole", "generic_words"):
        assert _str_list(lexicon[key]), key
    for key in ("vendor_prefixes", "vendor_keep_whole", "generic_words"):
        for entry in lexicon[key]:
            assert entry == entry.casefold(), entry
            assert entry == " ".join(entry.split()), entry
    assert all(" " not in word for word in lexicon["generic_words"])


def test_read_section_numbers() -> None:
    read = _section("read")
    for key in ("sniff_bytes", "max_bytes", "max_pages", "min_text_chars"):
        assert isinstance(read[key], int), key
    for key in ("pdf_x_tolerance", "pdf_y_tolerance"):
        assert _is_number(read[key]), key
    assert _str_list(read["bold_font_markers"])


def test_read_docx_section() -> None:
    docx = _section("read", "docx")
    for key in (
        "max_uncompressed_bytes",
        "layout_table_min_rich_cells",
        "layout_table_min_cell_paragraphs",
        "layout_table_min_cell_chars",
    ):
        assert isinstance(docx[key], int), key


def test_read_text_box_section() -> None:
    box = _section("read", "text_box")
    for key in ("max_line_width_share", "max_area_share", "min_width", "min_height", "tolerance"):
        assert _is_number(box[key]), key


def test_language_section() -> None:
    language = _section("language")
    assert isinstance(language["min_tokens"], int)
    for key in ("min_latin_share", "min_stopword_ratio"):
        assert _is_number(language[key]), key
    assert _str_list(language["stopwords"])
    assert len(language["stopwords"]) > 0


def test_layout_section() -> None:
    layout = _section("layout")
    for key in ("line_center_tolerance", "segment_gap_factor", "epsilon", "excerpt_chars"):
        assert _is_number(layout[key]), key
    assert _str_list(layout["marker_glyphs"])
    assert _str_list(layout["bullet_style_prefixes"])
    assert isinstance(layout["default_marker"], str)
    assert isinstance(layout["excerpt_lines"], int)
    pattern = layout["marker_cid_pattern"]
    assert isinstance(pattern, str)
    re.compile(pattern)


def test_layout_columns_section() -> None:
    columns = _section("layout", "columns")
    for key in (
        "scan_start_pct",
        "scan_end_pct",
        "scan_step_pct",
        "min_boxes_per_side",
    ):
        assert isinstance(columns[key], int), key
    assert columns["scan_step_pct"] > 0
    for key in (
        "min_height_share",
        "flush_right_tolerance",
        "flush_right_share",
        "flush_right_max_width_share",
        "merged_min_mixed_share",
    ):
        assert _is_number(columns[key]), key


def test_sections_tables() -> None:
    sections = _section("sections")
    for key in ("max_heading_words", "max_joined_parts"):
        assert isinstance(sections[key], int) and sections[key] >= 1, key
    assert isinstance(sections["strip_chars"], str)
    for key in ("joiners", "reject_final_chars"):
        assert _str_list(sections[key]) and sections[key], key

    kinds = _section("sections", "kinds")
    allowed = {
        "summary",
        "experience",
        "education",
        "skills",
        "projects",
        "certifications",
        "other",
    }
    assert set(kinds) <= allowed
    assert {"summary", "experience", "education", "skills"} <= set(kinds)

    seen: set[str] = set()
    for kind, phrases in kinds.items():
        assert _str_list(phrases) and phrases, kind
        for phrase in phrases:
            assert phrase == phrase.casefold() and "  " not in phrase, phrase
            assert phrase == " ".join(phrase.split()), phrase
            assert not any(symbol in phrase for symbol in ("&", "/", "+", ",")), phrase
            assert phrase not in seen, f"duplicate phrase: {phrase}"
            seen.add(phrase)


def _fields_regex(pattern: str) -> str:
    """The placeholders the code fills before compiling (see fields/dates.py)."""
    months = "|".join(sorted(_section("fields", "dates")["months"], key=len, reverse=True))
    return pattern.replace("{year}", _section("fields", "dates")["year"]).replace(
        "{months}", months
    )


def test_fields_tables() -> None:
    contact = _section("fields", "contact")
    dates = _section("fields", "dates")
    positions = _section("fields", "positions")
    education = _section("fields", "education")

    for table, key in (
        (contact, "name_word_pattern"),
        (contact, "email_pattern"),
        (contact, "link_pattern"),
        (contact, "phone_pattern"),
        (contact, "phone_reject_pattern"),
        (contact, "location_pattern"),
        (contact, "location_comma_pattern"),
        (dates, "year"),
        (education, "field_paren_pattern"),
    ):
        re.compile(_fields_regex(str(table[key])))
    for pattern in dates["token_patterns"]:
        re.compile(_fields_regex(pattern))
    assert _str_list(dates["token_patterns"]) and dates["token_patterns"]

    months = dates["months"]
    assert all(key == key.casefold() for key in months)
    assert all(isinstance(value, int) and 1 <= value <= 12 for value in months.values())

    for table, key in (
        (dates, "present_words"),
        (dates, "range_separators"),
        (positions, "head_separators"),
        (education, "part_separators"),
        (education, "field_separators"),
        (contact, "separators"),
        (contact, "name_skip_lines"),
        (contact, "location_labels"),
        (contact, "location_reject_words"),
        (positions, "skill_line_labels"),
        (positions, "title_words"),
        (positions, "company_words"),
        (education, "degree_words"),
        (education, "institution_words"),
    ):
        assert _str_list(table[key]) and table[key], key

    for table, key in (
        (positions, "title_words"),
        (positions, "company_words"),
        (education, "degree_words"),
        (education, "institution_words"),
        (contact, "location_reject_words"),
        (positions, "skill_line_labels"),
    ):
        words = table[key]
        assert all(word == word.casefold() for word in words), key
        assert len(words) == len(set(words)), key
    assert not set(positions["title_words"]) & set(positions["company_words"])

    assert positions["default_order"] in ("title-company", "company-title")
    for table, key in (
        (contact, "scan_lines"),
        (contact, "name_min_words"),
        (contact, "name_max_words"),
        (contact, "phone_min_digits"),
        (contact, "phone_max_digits"),
        (positions, "header_max_words"),
        (positions, "date_line_max_words"),
    ):
        assert isinstance(table[key], int) and table[key] >= 1, key
    assert contact["name_min_words"] <= contact["name_max_words"]


def test_skills_table() -> None:
    skills = _section("skills")
    for key in ("separators", "spaced_separators"):
        assert _str_list(skills[key]) and skills[key], key
    for key in ("open_brackets", "close_brackets"):
        assert isinstance(skills[key], str) and skills[key], key
    assert len(skills["open_brackets"]) == len(skills["close_brackets"])
    assert isinstance(skills["label_separator"], str) and len(skills["label_separator"]) == 1
    for key in ("label_max_words", "max_item_words"):
        assert isinstance(skills[key], int) and skills[key] >= 1, key
    for key in ("strip_leading", "strip_trailing"):
        assert isinstance(skills[key], str), key
    assert "." not in skills["strip_leading"]


_FIXTURE_FIRST_WORDS = (
    "assess administer teach supported led completed recorded own reconcile prepare processed "
    "maintained coordinated ran tracked framed read plan lead run taught introduced manage "
    "exceeded negotiate opened presented build cut review added wrote built"
).split()


def test_scoring_bullet_table() -> None:
    bullet = _section("scoring", "bullet")
    rule_keys = bullet["rules"]
    assert isinstance(rule_keys, list) and len(rule_keys) == len(set(rule_keys))
    assert all(isinstance(key, str) for key in rule_keys)
    assert set(rule_keys) == set(RULE_CHECKS)

    points = bullet["points"]
    assert set(points) == set(rule_keys)
    for key, value in points.items():
        assert isinstance(value, int) and not isinstance(value, bool) and value >= 0, key
    assert sum(points.values()) == 100

    for key in ("min_words", "max_words"):
        assert isinstance(bullet[key], int) and not isinstance(bullet[key], bool), key
        assert bullet[key] >= 1, key
    assert bullet["min_words"] <= bullet["max_words"]
    assert isinstance(bullet["repeated_opening_min"], int) and bullet["repeated_opening_min"] >= 2
    re.compile(bullet["word_pattern"])

    for key in ("apostrophe_variants", "exclamation_chars", "quantity_symbols"):
        assert _str_list(bullet[key]) and bullet[key], key
    for key in (
        "action_verbs",
        "number_words",
        "method_words",
        "first_person_words",
        "weak_phrases",
    ):
        words = bullet[key]
        assert _str_list(words) and words, key
        assert all(word == word.casefold() for word in words), key
        assert len(words) == len(set(words)), key

    action_verbs = set(bullet["action_verbs"])
    for phrase in bullet["weak_phrases"]:
        assert phrase.split()[0] not in action_verbs, phrase
    assert set(_FIXTURE_FIRST_WORDS) <= action_verbs


def test_scoring_findability_table() -> None:
    findability = _section("scoring", "findability")
    points = findability["points"]
    assert set(points) == {"headings", "reading_order", "contact", "focus_skills"}
    for key, value in points.items():
        assert isinstance(value, int) and not isinstance(value, bool) and value >= 0, key
    assert sum(points.values()) == 100

    parts = findability["parts"]
    assert _str_list(parts) and len(parts) == len(set(parts))
    assert set(parts) == set(points)

    heading_kinds = findability["heading_kinds"]
    assert _str_list(heading_kinds) and heading_kinds
    assert len(heading_kinds) == len(set(heading_kinds))
    valid_kinds = {
        "summary",
        "experience",
        "education",
        "skills",
        "projects",
        "certifications",
        "other",
    }
    assert set(heading_kinds) <= valid_kinds
    assert "header" not in heading_kinds
    assert points["headings"] / len(heading_kinds) > 0

    penalties = findability["reading_order_penalties"]
    assert penalties and all(isinstance(code, str) and code for code in penalties)
    for code, value in penalties.items():
        assert isinstance(value, int) and not isinstance(value, bool), code
        assert 0 <= value <= points["reading_order"], code

    contact_points = findability["contact_points"]
    assert set(contact_points) == {"email", "phone", "link", "name"}
    assert all(isinstance(v, int) and not isinstance(v, bool) for v in contact_points.values())
    assert sum(contact_points.values()) == points["contact"]

    assert findability["rescale_to"] == 100


def test_job_tables() -> None:
    job = _section("job")
    for key in ("title_labels", "title_reject_final_chars", "level_order", "or_gaps"):
        assert _str_list(job[key]) and job[key], key
        assert len(job[key]) == len(set(job[key])), key
    assert job["level_order"] == ["required", "preferred", "unspecified"]

    weights = job["weights"]
    assert set(weights) == set(job["level_order"])
    for level, value in weights.items():
        assert isinstance(value, int) and not isinstance(value, bool) and value >= 0, level

    bonus = job["title_bonus"]
    assert isinstance(bonus["numerator"], int) and bonus["numerator"] >= 0
    assert isinstance(bonus["denominator"], int) and bonus["denominator"] > 0

    for key in ("title_max_words", "heading_max_words"):
        assert isinstance(job[key], int) and not isinstance(job[key], bool) and job[key] >= 1, key
    for key in ("lead_strip_chars", "trail_strip_chars", "sentence_end", "label_separator"):
        assert isinstance(job[key], str) and job[key], key

    headings = _section("job", "headings")
    assert set(headings) == {"required", "preferred", "neutral"}
    cues = _section("job", "cues")
    assert set(cues) == {"required", "preferred"}
    for table in (headings, cues):
        for kind, phrases in table.items():
            assert _str_list(phrases) and phrases, kind
            for phrase in phrases:
                assert phrase and phrase == phrase.casefold(), phrase
                assert words(phrase), phrase

    assert not set(headings["required"]) & set(headings["preferred"])
    assert not set(cues["required"]) & set(cues["preferred"])
