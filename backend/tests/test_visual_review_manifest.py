import json
from pathlib import Path


def test_visual_review_covers_every_registered_candidate_asset():
    root = Path(__file__).resolve().parents[2]
    assets_path = root / "eval" / "fixtures" / "assets_manifest_v1.jsonl"
    review_path = root / "eval" / "annotations" / "review-manifest-v1.json"
    assets = [json.loads(line)["asset_id"] for line in assets_path.read_text().splitlines() if line]
    review = json.loads(review_path.read_text())

    assert set(review["reviewed_asset_ids"]) == set(assets)
    assert review["remote_provider_allowed_by_owner"] is True
    assert review["public_release_allowed"] is False
