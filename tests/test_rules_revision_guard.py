"""AD-8 CI check: expected fixture JSON may change only with a RULES_REVISION bump, and the guard
file must be current. Runs as part of `pytest` in CI."""

from __future__ import annotations

import json

import tools.release_prep as rp
from resume_lens.rules import RULES_REVISION


def test_fixture_expected_json_matches_the_guard() -> None:
    recorded = json.loads(rp.GUARD.read_text(encoding="utf-8"))
    problems = rp.guard_problems(
        int(recorded["rules_revision"]),
        str(recorded["expected_digest"]),
        RULES_REVISION,
        rp.fixture_digest(rp.FIXTURES),
    )
    assert problems == [], "\n".join(problems)
