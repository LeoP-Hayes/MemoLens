import importlib.util
import json
from pathlib import Path


def _load_runner():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_day19_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_day19_eval", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_day19_eval_contract_is_complete_and_privacy_scoped():
    runner = _load_runner()

    records = runner.build_records()
    run, summary = records[0], records[-1]

    assert run["fixture_count"] == 25
    assert run["network"] == "disabled"
    assert run["privacy"] == "synthetic_plus_sanitized_aggregate_only"
    assert len(run["source_fingerprint_sha256"]) == 64
    assert len(run["fixture_sha256"]) == 64
    assert run["prompt_versions"]["event_extraction"] == "event_extraction_v7"
    assert run["generation_parameters"]["sampling"].startswith("not_applicable")
    assert summary["automated_failed"] == 0
    assert summary["schema_pass_rate"] == 1.0
    assert summary["citation_correctness_rate"] == 1.0
    assert summary["refusal_correctness_rate"] == 1.0
    assert summary["unsubstantiated_assertion_rate"] == 0.0
    assert summary["partially_supported_claim_rate"] == 0.0816
    assert summary["model_usage"]["cache_hits"] == 1
    assert summary["status"].startswith("complete_reproducible")


def test_day19_eval_output_is_jsonl_and_contains_failure_modes(tmp_path):
    runner = _load_runner()
    output = tmp_path / "day19.jsonl"
    records = runner.build_records()

    runner.write_jsonl_atomically(output, records)

    decoded = [json.loads(line) for line in output.read_text().splitlines()]
    assert decoded == records
    failure_modes = [item for item in decoded if item["record_type"] == "failure_mode"]
    assert {item["id"] for item in failure_modes} == {
        "QUALITY-VQA-OVER-SPECIFIC",
        "QUALITY-EVENT-SEQUENCE-UNDERRECALL",
    }
    assert not list(output.parent.glob("*.tmp"))
