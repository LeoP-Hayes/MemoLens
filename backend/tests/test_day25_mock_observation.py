import importlib.util
import sys
from pathlib import Path


def _load_runner():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_day25_mock_observation.py"
    spec = importlib.util.spec_from_file_location("memolens_day25_observation", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _observation(snapshot_hash: str, *, failed: int = 0) -> dict:
    return {
        "stable_snapshot_sha256": snapshot_hash,
        "wall_clock_ms": 100.0,
        "fixture_count": 50,
        "failed": failed,
        "isolated_case_contract_latency_ms": {"p50": 10.0, "p95": 20.0},
        "model_usage": {"cache_hits": 1},
        "failed_fixture_ids_by_error_category": {
            "incorrect_citation": ["DIA-101"] if failed else []
        },
    }


def test_day25_summary_requires_matching_snapshots_and_passing_contracts():
    runner = _load_runner()

    summary = runner.summarize_observations([_observation("a"), _observation("a")])

    assert summary["status"] == "passed"
    assert summary["stable_snapshot_match"] is True
    assert summary["cache_hits_per_run"] == [1, 1]


def test_day25_summary_reports_snapshot_or_contract_regressions():
    runner = _load_runner()

    summary = runner.summarize_observations([_observation("a"), _observation("b", failed=1)])

    assert summary["status"] == "failed"
    assert summary["stable_snapshot_match"] is False
    assert summary["failure_error_categories"] == ["incorrect_citation"]
