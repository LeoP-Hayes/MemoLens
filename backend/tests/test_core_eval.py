import importlib.util
import io
import json
from collections import Counter
from pathlib import Path

import pytest
from PIL import Image


def _load_runner():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_core_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_core_eval", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_core_eval_fixture_contract_and_mock_baseline():
    runner = _load_runner()

    fixtures = runner.load_fixtures(runner.FIXTURE_PATH)
    records, summary = runner.evaluate(fixtures)

    assert len(fixtures) == 25
    assert len(records) == 25
    assert summary["automated_case_count"] == 22
    assert summary["passed"] == 22
    assert summary["failed"] == 0
    assert summary["manual_review_required"] == 3
    assert summary["schema_pass_rate"] == 1.0
    assert summary["citation_correctness_rate"] == 1.0
    assert summary["refusal_correctness_rate"] == 1.0
    assert summary["manual_grounding_rate"] is None
    assert summary["model_usage"]["call_count"] > 0
    assert summary["model_usage"]["cache_hits"] == 1
    assert summary["model_usage"]["cache_hit_rate"] > 0
    assert summary["model_usage"]["input_tokens"] == 0
    cache_case = next(item for item in records if item["fixture_id"] == "QA-001")
    assert cache_case["detail"]["request_count"] == 2
    assert cache_case["detail"]["final_cached"] is True


def test_core_eval_result_write_is_atomic(tmp_path):
    runner = _load_runner()
    output = tmp_path / "results" / "baseline.jsonl"

    runner.write_jsonl_atomically(output, [{"record_type": "summary", "failed": 0}])

    assert json.loads(output.read_text()) == {"record_type": "summary", "failed": 0}
    assert not list(output.parent.glob("*.tmp"))


def test_core_v2_public_synthetic_contract_is_frozen_and_categorized():
    runner = _load_runner()

    fixtures = runner.load_fixtures(runner.CORE_V2_FIXTURE_PATH)
    records, summary = runner.evaluate(fixtures)

    assert len(fixtures) == 50
    assert summary["automated_case_count"] == 50
    assert summary["passed"] == 50
    assert summary["failed"] == 0
    assert summary["manual_review_required"] == 0
    assert {item["privacy"] for item in fixtures} == {"synthetic"}
    assert {item["source"] for item in fixtures} == {"generated"}
    assert Counter(item["track"] for item in fixtures) == runner.CORE_V2_TRACK_COUNTS
    assert set(summary["error_category_coverage"]) == runner.CORE_V2_ERROR_CATEGORIES
    assert all(count > 0 for count in summary["error_category_coverage"].values())
    assert all(
        not failures for failures in summary["failed_fixture_ids_by_error_category"].values()
    )
    assert all(record["error_categories"] for record in records)


def test_core_v2_result_header_records_fixture_and_freeze_hashes(tmp_path, capsys):
    runner = _load_runner()
    output = tmp_path / "core_v2.jsonl"
    monkeypatch_args = [
        "run_core_eval.py",
        "--fixtures",
        str(runner.CORE_V2_FIXTURE_PATH),
        "--output",
        str(output),
    ]

    import sys

    original_argv = sys.argv
    sys.argv = monkeypatch_args
    try:
        assert runner.main() == 0
    finally:
        sys.argv = original_argv

    assert capsys.readouterr().out
    header = json.loads(output.read_text().splitlines()[0])
    assert header["fixture_sha256"] == runner.file_sha256(runner.CORE_V2_FIXTURE_PATH)
    assert header["fixture_freeze_sha256"] == runner.file_sha256(runner.CORE_V2_FREEZE_PATH)


def test_core_v2_rejects_a_freeze_manifest_with_the_wrong_fixture_hash(tmp_path, monkeypatch):
    runner = _load_runner()
    fixture_path = tmp_path / "core_v2.jsonl"
    fixture_path.write_bytes(runner.CORE_V2_FIXTURE_PATH.read_bytes())
    freeze_path = tmp_path / "core_v2.freeze.json"
    manifest = json.loads(runner.CORE_V2_FREEZE_PATH.read_text())
    manifest["fixture_sha256"] = "0" * 64
    freeze_path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(runner, "CORE_V2_FIXTURE_PATH", fixture_path)
    monkeypatch.setattr(runner, "CORE_V2_FREEZE_PATH", freeze_path)

    with pytest.raises(ValueError, match="frozen SHA-256"):
        runner.load_fixtures(fixture_path)


def test_core_v2_public_card_generation_is_deterministic_and_metadata_free():
    runner = _load_runner()

    for profile in runner.CORE_V2_ASSET_PROFILES.values():
        generated = runner.image_bytes(2, profile)
        assert generated == runner.image_bytes(2, profile)
        with Image.open(io.BytesIO(generated)) as image:
            assert image.format == "JPEG"
            assert image.size == (640, 360)
            assert not image.getexif()
