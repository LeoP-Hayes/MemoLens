import importlib.util
import subprocess
import sys
from pathlib import Path


def _load_release_check():
    path = Path(__file__).resolve().parents[2] / "scripts" / "check_day28_release.py"
    spec = importlib.util.spec_from_file_location("memolens_day28_release", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_day28_release_docs_have_links_boundaries_and_no_open_p0():
    release_check = _load_release_check()

    result = release_check.audit()

    assert result["status"] == "passed"
    assert result["documentation_links_checked"] == 2
    assert result["p0_open_count"] == 0


def test_day28_release_tag_remains_valid_when_present():
    release_check = _load_release_check()
    root = Path(__file__).resolve().parents[2]

    if (root / ".github" / "SANITIZED_SNAPSHOT.md").is_file():
        result = release_check.audit()
        assert result["status"] == "passed", result["errors"]
        return

    tag = subprocess.run(
        ["git", "cat-file", "-t", "v0.1.0"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if tag.returncode != 0:
        # The sanitized public snapshot intentionally excludes the private local
        # history and its tags. Explicit ``--require-tag`` checks remain strict.
        return

    result = release_check.audit(require_tag=True)

    assert result["status"] == "passed", result["errors"]
    assert result["release_tag_target"]
    assert result["head"]
    assert result["release_tag_is_ancestor"] is True
