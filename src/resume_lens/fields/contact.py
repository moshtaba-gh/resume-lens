"""Contact details from the header section (AD-16). Scope: the first section when it is a header.

Email, links and phone are masked in turn so that one span is never read as two fields. Every
pattern, separator and word list comes from `[fields.contact]` in data/rules.toml.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from resume_lens.fields.positions import section_lines, words
from resume_lens.model import Contact, Line, Section


@dataclass(frozen=True, slots=True)
class _Scan:
    line: Line
    masked: str  # the text with email, link and accepted phone spans blanked
    emails: tuple[str, ...]
    links: tuple[str, ...]
    phones: tuple[str, ...]

    @property
    def has_contact(self) -> bool:
        return bool(self.emails or self.links or self.phones)


def _blank(text: str, spans: list[tuple[int, int]]) -> str:
    """The text with each span replaced by spaces of the same length."""
    chars = list(text)
    for start, end in spans:
        chars[start:end] = " " * (end - start)
    return "".join(chars)


def _scan(line: Line, cfg: dict[str, Any]) -> _Scan:
    text = line.text
    email_re = re.compile(str(cfg["email_pattern"]))
    link_re = re.compile(str(cfg["link_pattern"]))
    phone_re = re.compile(str(cfg["phone_pattern"]))
    reject_re = re.compile(str(cfg["phone_reject_pattern"]))
    strip_links = str(cfg["link_strip_chars"])
    min_digits = int(cfg["phone_min_digits"])
    max_digits = int(cfg["phone_max_digits"])

    email_matches = list(email_re.finditer(text))
    emails = tuple(match.group(0) for match in email_matches)
    masked = _blank(text, [match.span() for match in email_matches])

    link_matches = list(link_re.finditer(masked))
    links = tuple(match.group(0).strip(strip_links) for match in link_matches)
    masked = _blank(masked, [match.span() for match in link_matches])

    phones: list[str] = []
    phone_spans: list[tuple[int, int]] = []
    for match in phone_re.finditer(masked):
        candidate = match.group(0).strip()
        digits = sum(char.isdigit() for char in candidate)
        if not min_digits <= digits <= max_digits or reject_re.fullmatch(candidate):
            continue
        phones.append(candidate)
        phone_spans.append(match.span())
    masked = _blank(masked, phone_spans)

    return _Scan(
        line=line,
        masked=masked,
        emails=emails,
        links=tuple(dict.fromkeys(link for link in links if link)),
        phones=tuple(phones),
    )


def _name(scans: list[_Scan], cfg: dict[str, Any]) -> _Scan | None:
    skip_lines = {str(item).casefold() for item in cfg["name_skip_lines"]}
    min_words = int(cfg["name_min_words"])
    max_words = int(cfg["name_max_words"])
    word_re = re.compile(str(cfg["name_word_pattern"]))
    for scan in scans:
        if scan.has_contact:
            continue
        text = scan.line.text.strip()
        if text.casefold() in skip_lines:
            continue
        parts = text.split()
        if not min_words <= len(parts) <= max_words:
            continue
        if all(word_re.fullmatch(part) for part in parts):
            return scan
    return None


def _location_candidates(scan: _Scan, cfg: dict[str, Any]) -> list[str]:
    """Location candidates of one line: label, `City, Region` part, then the last part."""
    strip_chars = str(cfg["strip_chars"])
    separators = [re.escape(str(sep)) for sep in cfg["separators"]]
    parts = [part.strip(strip_chars) for part in re.split("|".join(separators), scan.masked)]
    parts = [part for part in parts if part]

    labelled: list[str] = []
    for label in (str(item) for item in cfg["location_labels"]):
        for part in parts:
            if part.casefold().startswith(label.casefold()):
                rest = part[len(label) :].strip(strip_chars)
                if rest:
                    labelled.append(rest)

    comma_re = re.compile(str(cfg["location_comma_pattern"]))
    comma = [part for part in parts if comma_re.fullmatch(part)]

    last: list[str] = []
    location_re = re.compile(str(cfg["location_pattern"]))
    if scan.has_contact and parts and location_re.fullmatch(parts[-1]):
        last.append(parts[-1])
    return [*labelled, *comma, *last]


def _location(scans: list[_Scan], name_line: int | None, cfg: dict[str, Any]) -> str | None:
    reject = {str(item) for item in cfg["location_reject_words"]}
    for scan in scans:
        if scan.line.index == name_line:
            continue
        for candidate in _location_candidates(scan, cfg):
            if not reject.intersection(words(candidate)):
                return candidate
    return None


def _header(sections: tuple[Section, ...]) -> Section | None:
    if sections and sections[0].kind == "header":
        return sections[0]
    return None


def extract_contact(
    lines: tuple[Line, ...], sections: tuple[Section, ...], cfg: dict[str, Any]
) -> Contact:
    """Name and location from the first header section (AD-16).

    Email, phone and links are read from the header first. When the header has no email or no
    phone (a boxed contact block after a heading, for example), the first `scan_lines` lines of
    the whole document fill in the missing email, phone and links. The name is never taken
    from outside the header.
    """
    scan_count = int(cfg["scan_lines"])
    header = _header(sections)
    if header is None:
        return Contact(name=None, email=None, phone=None, location=None, links=())
    scans = [_scan(line, cfg) for line in section_lines(lines, header)[:scan_count]]

    emails = [email for scan in scans for email in scan.emails]
    phones = [phone for scan in scans for phone in scan.phones]
    links = list(dict.fromkeys(link for scan in scans for link in scan.links))
    if not emails or not phones:
        body = [_scan(line, cfg) for line in lines[:scan_count]]
        if not emails:
            emails = [email for scan in body for email in scan.emails]
        if not phones:
            phones = [phone for scan in body for phone in scan.phones]
        if not links:
            links = list(dict.fromkeys(link for scan in body for link in scan.links))
    name_scan = _name(scans, cfg)
    name_line = name_scan.line.index if name_scan is not None else None
    return Contact(
        name=name_scan.line.text.strip() if name_scan is not None else None,
        email=emails[0] if emails else None,
        phone=phones[0] if phones else None,
        location=_location(scans, name_line, cfg),
        links=tuple(links),
    )
