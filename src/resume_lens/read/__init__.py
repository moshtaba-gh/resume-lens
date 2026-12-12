"""Reader edge: the only stage that touches bytes or third-party parsers (AD-1, AD-4)."""

from __future__ import annotations

import os

from resume_lens.model import ReadResult


def read(source: bytes | str | os.PathLike[str]) -> ReadResult:
    """Read a PDF or DOCX source and decide its status. Story 2."""
    raise NotImplementedError("story 2")
