import json
import subprocess
import sys
from pathlib import Path


def test_mvp_source_audit_passes_with_explicit_initial_commit_boundary():
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, str(root / "scripts" / "check_mvp_candidate.py")],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    audit = json.loads(result.stdout)

    assert audit["status"] == "passed"
    assert audit["possible_secret_findings"] == []
    assert audit["personal_absolute_path_findings"] == []
    assert audit["large_candidate_files"] == []
    assert audit["private_boundaries_checked"] == 5
    assert audit["tag_gate"] in {"ready", "initial_commit_review_pending"}


def test_private_eval_media_and_raw_runs_are_ignored_but_sanitized_checkpoint_is_not():
    root = Path(__file__).resolve().parents[2]

    def ignored(path: str) -> bool:
        result = subprocess.run(["git", "check-ignore", "-q", path], cwd=root, check=False)
        return result.returncode == 0

    assert ignored("pictures/makeLatte/磨咖啡粉.png")
    assert ignored("eval/reviews/private/example.jsonl")
    assert ignored("eval/results/real_core_v1_retry1.jsonl")
    assert not ignored("eval/results/real_core_v1_day14_v7_full.jsonl")


def test_day21_http_regression_script_declares_cache_and_stable_error_contracts():
    root = Path(__file__).resolve().parents[2]
    source = (root / "scripts" / "verify_mvp_candidate.py").read_text()

    assert '"cache_hits"' in source
    assert '"stable_error_contracts": 4' in source
    assert "asset_not_found" in source
    assert "unsupported_media_type" in source
