import importlib.util
from pathlib import Path

import httpx
import pytest


def load_private_plan_or_skip(module):
    try:
        return module.load_plan()
    except ValueError as exc:
        if str(exc).startswith("invalid asset references:"):
            pytest.skip(
                "private evaluation assets are intentionally absent from the public candidate"
            )
        raise


def test_real_eval_plan_is_private_and_references_registered_assets():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_real_core_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_real_eval", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    plan, manifest = load_private_plan_or_skip(module)

    assert len(plan) == 25
    assert all(path.is_file() for path in manifest.values())
    assert {item["operation"] for item in plan} == {
        "qa",
        "extract",
        "timeline",
        "diary",
        "search",
        "answer",
    }

    with pytest.raises(ValueError, match="must stay under pictures"):
        module.resolve_manifest_asset_path(".env")


def test_real_eval_can_select_a_single_case_without_mutating_plan():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_real_core_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_real_eval_selected", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    plan, _ = load_private_plan_or_skip(module)
    selected = module.select_plan_cases(plan, ["VQA-002"])

    assert [item["id"] for item in selected] == ["VQA-002"]
    assert len(plan) == 25
    with pytest.raises(ValueError, match="unknown fixture IDs"):
        module.select_plan_cases(plan, ["MISSING-001"])


def test_private_review_output_is_confined_and_starts_with_pending_verdicts(tmp_path):
    path = Path(__file__).resolve().parents[2] / "eval" / "run_real_core_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_real_eval_private", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    allowed = module.PRIVATE_REVIEW_ROOT / "batch-a.jsonl"
    assert module.validate_private_review_path(allowed) == allowed.resolve()
    with pytest.raises(ValueError, match="must be under"):
        module.validate_private_review_path(tmp_path / "review.jsonl")
    with pytest.raises(ValueError, match=".jsonl suffix"):
        module.validate_private_review_path(module.PRIVATE_REVIEW_ROOT / "review.md")

    review = module.private_review_record(
        {"id": "VQA-001", "operation": "qa", "review_focus": "objects_only"},
        status="contract_passed_manual_review_required",
        detail={"operation": "qa", "citation_count": 1},
        response={"answer": "private response", "citations": []},
    )
    assert review["response"]["answer"] == "private response"
    assert review["manual_review"]["review_status"] == "pending"
    assert review["manual_review"]["claim_reviews"] == []


def test_real_eval_checkpoint_is_atomic_and_marks_incomplete_run(tmp_path):
    path = Path(__file__).resolve().parents[2] / "eval" / "run_real_core_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_real_eval_checkpoint", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.PRIVATE_REVIEW_ROOT = tmp_path / "private"

    public_output = tmp_path / "results.jsonl"
    private_output = module.validate_private_review_path(
        module.PRIVATE_REVIEW_ROOT / "review.jsonl"
    )
    module.write_checkpoint(
        public_output=public_output,
        public_records=[{"record_type": "case", "fixture_id": "VQA-001"}],
        private_review_path=private_output,
        private_review_records=[
            {
                "record_type": "private_review",
                "fixture_id": "VQA-001",
                "manual_review": {"review_status": "pending"},
            }
        ],
    )

    public_rows = [line for line in public_output.read_text().splitlines() if line]
    private_rows = [line for line in private_output.read_text().splitlines() if line]
    assert '"incomplete_run_checkpoint"' in public_rows[-1]
    assert '"complete": false' in private_rows[0]
    assert not list(tmp_path.glob("*.tmp"))


def test_real_eval_propagates_event_dependencies_to_search_and_answer():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_real_core_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_real_eval_dependencies", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    plan, _ = load_private_plan_or_skip(module)
    cases = {item["id"]: item for item in plan}

    assert module.required_event_aliases(cases["SRH-002"]) == ["unrelated_hiking"]
    assert module.required_event_aliases(cases["ANS-001"]) == ["latte"]
    assert module.required_event_aliases(cases["ANS-003"]) == ["latte"]
    assert module.required_event_aliases(cases["TML-003"]) == [
        "unrelated_coffee",
        "unrelated_hiking",
        "unrelated_reading",
        "unrelated_pets",
    ]


def test_real_eval_search_assertions_require_the_expected_event():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_real_core_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_real_eval_assertions", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    case = {
        "operation": "search",
        "expected": {"min_result_count": 1, "event_alias": "unrelated"},
    }

    failed = module.evaluate_semantic_assertions(case, {"results": []}, {"unrelated": "evt_1"})
    passed = module.evaluate_semantic_assertions(
        case,
        {"results": [{"event": {"id": "evt_1"}}]},
        {"unrelated": "evt_1"},
    )

    assert failed == {"min_result_count": False, "expected_event_present": False}
    assert module.success_status(failed).startswith("contract_passed_semantic_assertion_failed")
    assert passed == {"min_result_count": True, "expected_event_present": True}
    assert module.success_status(passed) == "contract_passed_manual_review_required"


def test_real_eval_answer_assertions_distinguish_refusal_and_grounded_answer():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_real_core_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_real_eval_answer", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    refusal = module.evaluate_semantic_assertions(
        {
            "operation": "answer",
            "expected": {"insufficient_evidence": True, "max_citation_count": 0},
        },
        {"insufficient_evidence": True, "citations": []},
        {},
    )
    grounded = module.evaluate_semantic_assertions(
        {
            "operation": "answer",
            "expected": {"insufficient_evidence": False, "event_alias": "latte"},
        },
        {"insufficient_evidence": False, "citations": [{"event_id": "evt_latte"}]},
        {"latte": "evt_latte"},
    )

    assert refusal == {"max_citation_count": True, "insufficient_evidence": True}
    assert all(refusal.values())
    assert grounded == {"insufficient_evidence": True, "expected_event_present": True}
    assert all(grounded.values())


def test_real_eval_retries_only_transport_or_app_declared_retryable_errors():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_real_core_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_real_eval_retry", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    request = httpx.Request("POST", "http://memolens/api/v1/qa")

    assert module.response_is_retryable(
        httpx.Response(502, request=request, json={"retryable": True})
    )
    assert module.response_is_retryable(httpx.Response(503, request=request))
    assert not module.response_is_retryable(
        httpx.Response(502, request=request, json={"retryable": False})
    )
    assert not module.response_is_retryable(httpx.Response(400, request=request))


def test_real_eval_binds_multi_event_aliases_by_cited_source_asset():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_real_core_eval.py"
    spec = importlib.util.spec_from_file_location("memolens_real_eval_aliases", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    aliases = {}
    case = {
        "event_alias": "unrelated",
        "event_aliases_by_asset": {
            "unrelated_coffee": "unrelated_001",
            "unrelated_hiking": "unrelated_002",
        },
    }
    body = {
        "events": [
            {"id": "evt_coffee", "source_ids": ["asset_a"]},
            {"id": "evt_hiking", "source_ids": ["asset_b"]},
        ]
    }

    module.bind_extracted_event_aliases(
        case,
        body,
        {"unrelated_001": "asset_a", "unrelated_002": "asset_b"},
        aliases,
    )

    assert aliases == {
        "unrelated": "evt_coffee",
        "unrelated_coffee": "evt_coffee",
        "unrelated_hiking": "evt_hiking",
    }
