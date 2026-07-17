import json
from pathlib import Path

import pytest


def test_day14_asset_manifest_tracks_current_candidate_images_without_visual_labels():
    root = Path(__file__).resolve().parents[2]
    manifest = root / "eval" / "fixtures" / "assets_manifest_v1.jsonl"
    records = [json.loads(line) for line in manifest.read_text().splitlines() if line.strip()]

    assert len(records) == 27
    assert len({record["asset_id"] for record in records}) == 27
    assert all(record["annotation_status"] == "pending_human_review" for record in records)
    assert all(
        record["visual_status"] in {"not_inspected", "approved_receipt_redaction_only"}
        for record in records
    )

    missing_private_assets = [
        record["path"] for record in records if not (root / record["path"]).is_file()
    ]
    if missing_private_assets:
        pytest.skip("private evaluation assets are intentionally absent from the public candidate")
