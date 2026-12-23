"""CI's built-artifact smoke job (RR-08).

`package` builds the sdist and wheel, and `artifact_smoke` installs each into its own clean
venv and runs `houndmind --dry-run` from the checkout's config. A release path that only runs
the editable checkout never proves the files a user installs, so these tests pin the job's
parts and fail when any of them is removed.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / ".github" / "workflows" / "ci.yml"
SMOKE = "houndmind --config config/settings.jsonc --dry-run"


def test_ci_uploads_the_built_dist_for_the_smoke_job() -> None:
    """The package job hands `dist/` to the smoke job instead of rebuilding silently."""
    text = CI.read_text(encoding="utf-8")
    assert "name: Upload built artifacts" in text
    assert "actions/upload-artifact@" in text
    assert "name: dist" in text


def test_ci_smokes_wheel_and_sdist_each_in_a_clean_venv() -> None:
    """Both artifacts install in a fresh venv and the installed entry point starts."""
    text = CI.read_text(encoding="utf-8")
    job = text[text.index("  artifact_smoke:") :]
    assert "needs: package" in job
    assert "actions/download-artifact@" in job
    assert "dist/*.whl" in job and "dist/*.tar.gz" in job
    assert job.count("python -m venv ") >= 2
    assert job.count(SMOKE) >= 2
