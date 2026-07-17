import importlib.util
import json
from pathlib import Path

import pytest


def _load_aggregator():
    path = Path(__file__).resolve().parents[2] / "eval" / "aggregate_manual_reviews.py"
    spec = importlib.util.spec_from_file_location("memolens_manual_review_metrics", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _review(
    fixture_id: str,
    *,
    grounding: str,
    citation: str,
    claims: list[str],
    status: str = "reviewed",
    evaluation_status: str = "contract_passed",
) -> dict:
    return {
        "fixture_id": fixture_id,
        "evaluation_status": evaluation_status,
        "source_review_file": "private-source.jsonl",
        "manual_review": {
            "review_status": status,
            "grounding_verdict": grounding,
            "citation_verdict": citation,
            "claim_reviews": [
                {
                    "claim": "private claim",
                    "reason": "private reason",
                    "supporting_asset_ids": ["private_asset"],
                    "verdict": verdict,
                }
                for verdict in claims
            ],
            "reviewer_notes": "private note",
        },
    }


def _records(*reviews: dict) -> list[dict]:
    return [
        {
            "record_type": "manual_grounding_review_meta",
            "case_count": len(reviews),
            "complete": True,
            "source_runs": ["private-source.jsonl"],
        },
        *reviews,
    ]


def test_manual_review_aggregation_has_explicit_denominators_and_rates():
    aggregator = _load_aggregator()
    records = _records(
        _review("CASE-001", grounding="supported", citation="correct", claims=["supported"]),
        _review(
            "CASE-002",
            grounding="partially_supported",
            citation="correct",
            claims=["partially_supported", "supported"],
        ),
        _review(
            "CASE-003",
            grounding="unsupported",
            citation="incorrect",
            claims=["unsupported"],
        ),
    )

    reviews = aggregator.validate_review_source(records, source_name="synthetic.jsonl")
    summary = aggregator.aggregate_reviews([reviews])

    assert summary["reviewed_case_count"] == 3
    assert summary["reviewed_claim_count"] == 4
    assert summary["case_grounding"]["applicable_count"] == 3
    assert summary["case_grounding"]["fully_supported_rate"] == 0.3333
    assert summary["case_grounding"]["at_least_partially_supported_rate"] == 0.6667
    assert summary["case_grounding"]["unsupported_rate"] == 0.3333
    assert summary["citation"]["correctness_rate"] == 0.6667
    assert summary["claim_support"]["fully_supported_rate"] == 0.5
    assert summary["claim_support"]["unsupported_rate"] == 0.25


def test_public_summary_contains_no_private_text_or_fixture_ids(tmp_path):
    aggregator = _load_aggregator()
    reviews = aggregator.validate_review_source(
        _records(
            _review(
                "SENSITIVE-001",
                grounding="supported",
                citation="correct",
                claims=["supported"],
            )
        ),
        source_name="synthetic.jsonl",
    )
    summary = aggregator.aggregate_reviews([reviews])
    output = tmp_path / "public.jsonl"

    aggregator.write_public_summary(
        output,
        summary,
        source_file_count=1,
        run_metadata={"provider": "minicpm_v", "model": "MiniCPM-o-4.5"},
    )

    public_text = output.read_text()
    assert "SENSITIVE-001" not in public_text
    assert "private claim" not in public_text
    assert "private reason" not in public_text
    assert "private note" not in public_text
    assert "private_asset" not in public_text
    assert "sanitized_aggregate_only" in public_text
    assert "MiniCPM-o-4.5" in public_text


def test_complete_scope_distinguishes_contract_failures_from_semantic_reviews():
    aggregator = _load_aggregator()
    records = _records(
        _review(
            "CASE-001",
            grounding="supported",
            citation="correct",
            claims=["supported"],
        ),
        _review(
            "CASE-002",
            grounding="not_applicable",
            citation="not_applicable",
            claims=[],
            evaluation_status="contract_failed",
        ),
    )

    reviews = aggregator.validate_review_source(records, source_name="synthetic.jsonl")
    summary = aggregator.aggregate_reviews([reviews], expected_case_count=2)

    assert summary["review_scope"] == {
        "expected_case_count": 2,
        "coverage_rate": 1.0,
        "complete": True,
    }
    assert summary["evaluation_outcomes"]["contract_passed"] == 1
    assert summary["evaluation_outcomes"]["contract_failed"] == 1
    assert summary["status"] == "complete_case_accounting_with_contract_failures"


def test_committed_manual_review_baseline_is_aggregate_only():
    root = Path(__file__).resolve().parents[2]
    path = root / "eval" / "results" / "manual_review_v1.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines() if line]

    assert len(records) == 2
    assert records[0]["privacy"] == "sanitized_aggregate_only"
    assert records[1]["reviewed_case_count"] == 25
    assert records[1]["reviewed_claim_count"] == 41
    assert records[1]["review_scope"]["coverage_rate"] == 1.0
    assert records[1]["status"] == "complete_case_accounting_with_contract_failures"
    assert not ({"fixture_id", "response", "claim", "reviewer_notes"} & records[1].keys())


def test_minicpmo45_manual_review_baseline_is_complete_and_self_describing():
    root = Path(__file__).resolve().parents[2]
    path = root / "eval" / "results" / "manual_review_minicpmo45_v1.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines() if line]

    assert len(records) == 2
    assert records[0]["provider"] == "minicpm_v"
    assert records[0]["model"] == "MiniCPM-o-4.5"
    assert records[0]["privacy"] == "sanitized_aggregate_only"
    assert records[1]["reviewed_case_count"] == 25
    assert records[1]["review_scope"]["complete"] is True
    assert records[1]["evaluation_outcomes"]["contract_passed"] == 25
    assert records[1]["status"] == "complete_manual_review_baseline"
    assert not ({"fixture_id", "response", "claim", "reviewer_notes"} & records[1].keys())


def test_day14_p1_manual_review_is_a_complete_targeted_regression():
    root = Path(__file__).resolve().parents[2]
    path = root / "eval" / "results" / "manual_review_day14_p1_v6.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines() if line]

    assert len(records) == 2
    assert records[0]["provider"] == "minicpm_v"
    assert records[0]["model"] == "MiniCPM-o-4.5"
    assert records[0]["privacy"] == "sanitized_aggregate_only"
    assert records[1]["reviewed_case_count"] == 8
    assert records[1]["reviewed_claim_count"] == 20
    assert records[1]["case_grounding"]["counts"] == {
        "not_applicable": 0,
        "partially_supported": 3,
        "supported": 5,
        "unsupported": 0,
    }
    assert records[1]["review_scope"]["complete"] is True
    assert records[1]["evaluation_outcomes"]["contract_passed"] == 8
    assert not ({"fixture_id", "response", "claim", "reviewer_notes"} & records[1].keys())


def test_strict_jsonl_loader_rejects_multiline_objects(tmp_path):
    aggregator = _load_aggregator()
    source = tmp_path / "invalid.jsonl"
    source.write_text(
        '{"record_type":"manual_grounding_review_meta"}\n{\n"fixture_id":"CASE-001"\n}\n'
    )

    with pytest.raises(ValueError, match="invalid.jsonl:2"):
        aggregator.load_jsonl_strict(source)


@pytest.mark.parametrize(
    ("records", "message"),
    [
        (
            _records(
                _review(
                    "CASE-001",
                    grounding="supported",
                    citation="correct",
                    claims=["supported"],
                    status="pending",
                )
            ),
            "not fully reviewed",
        ),
        (
            _records(
                _review(
                    "CASE-001",
                    grounding="invented",
                    citation="correct",
                    claims=["supported"],
                )
            ),
            "invalid grounding_verdict",
        ),
        (
            _records(
                _review(
                    "CASE-001",
                    grounding="supported",
                    citation="correct",
                    claims=["supported"],
                ),
                _review(
                    "CASE-001",
                    grounding="supported",
                    citation="correct",
                    claims=["supported"],
                ),
            ),
            "duplicate fixture_id",
        ),
    ],
)
def test_review_validation_rejects_incomplete_invalid_or_duplicate_records(records, message):
    aggregator = _load_aggregator()

    with pytest.raises(ValueError, match=message):
        aggregator.validate_review_source(records, source_name="synthetic.jsonl")


def test_duplicate_fixtures_across_sources_are_rejected():
    aggregator = _load_aggregator()
    review = _review(
        "CASE-001",
        grounding="supported",
        citation="correct",
        claims=["supported"],
    )

    with pytest.raises(ValueError, match="duplicate fixture IDs"):
        aggregator.aggregate_reviews([[review], [review]])
