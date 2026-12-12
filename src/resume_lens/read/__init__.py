"""Reader edge: the only stage that touches bytes or third-party parsers (AD-1, AD-4)."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from resume_lens import rules
from resume_lens.model import (
    STATUS_NOT_ENGLISH,
    STATUS_OK,
    STATUS_TOO_LARGE,
    STATUS_UNREADABLE,
    Document,
    ReadResult,
)
from resume_lens.read.docx import read_docx
from resume_lens.read.language import is_english
from resume_lens.read.pdf import read_pdf

_log = logging.getLogger("resume_lens")
_PDF_MAGIC = b"%PDF-"
_DOCX_MAGIC = b"PK\x03\x04"


def _sniff(head: bytes) -> str | None:
    if _PDF_MAGIC in head:
        return "pdf"
    if head[:4] == _DOCX_MAGIC:
        return "docx"
    return None


def _document_text(document: Document) -> str:
    if document.source_format == "pdf":
        return " ".join(word.text for word in document.words)
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def _read(source: bytes | str | os.PathLike[str]) -> ReadResult:
    sniff_bytes = rules.load_rules()["read"]["sniff_bytes"]
    max_bytes = rules.load_rules()["read"]["max_bytes"]
    if isinstance(source, bytes):
        head = source[:sniff_bytes]
        size = len(source)
    else:
        path = Path(os.fspath(source))
        with path.open("rb") as fh:
            head = fh.read(sniff_bytes)
        size = path.stat().st_size

    kind = _sniff(head)
    if kind is None:
        return ReadResult(STATUS_UNREADABLE, None)
    if size > max_bytes:
        return ReadResult(STATUS_TOO_LARGE, None)

    data = source if isinstance(source, bytes) else path.read_bytes()
    result = read_pdf(data) if kind == "pdf" else read_docx(data)
    if result.status != STATUS_OK or result.document is None:
        return result
    if not is_english(_document_text(result.document)):
        return ReadResult(STATUS_NOT_ENGLISH, None)
    return result


def read(source: bytes | str | os.PathLike[str]) -> ReadResult:
    """Read a PDF or DOCX source and decide its status. Never raises."""
    try:
        return _read(source)
    except Exception as exc:
        _log.debug("read: unreadable (%s)", type(exc).__name__)
        return ReadResult(STATUS_UNREADABLE, None)
