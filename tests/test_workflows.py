"""Text checks on the GitHub workflow files (no YAML parser: the files are exact by design)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CI = ROOT / ".github" / "workflows" / "ci.yml"
RELEASE = ROOT / ".github" / "workflows" / "release.yml"


def test_both_workflow_files_exist() -> None:
    assert CI.is_file()
    assert RELEASE.is_file()


def test_release_runs_only_on_version_tags() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    assert 'tags: ["v*"]' in text
    for forbidden in ("branches", "workflow_dispatch", "pull_request"):
        assert forbidden not in text, forbidden


def test_release_publishes_with_trusted_publishing_and_no_secret() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    assert "environment: pypi" in text
    assert text.count("id-token: write") == 1
    for forbidden in ("secrets.", "password", "API_TOKEN"):
        assert forbidden not in text, forbidden


def test_ci_runs_locked_sync_and_pytest() -> None:
    text = CI.read_text(encoding="utf-8")
    assert "uv sync --locked" in text
    assert "pytest" in text


def test_release_syncs_locked_dependencies() -> None:
    assert "uv sync --locked" in RELEASE.read_text(encoding="utf-8")
