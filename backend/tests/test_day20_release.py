import hashlib
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image


def test_public_demo_assets_are_reproducible_and_private_metadata_free(tmp_path):
    root = Path(__file__).resolve().parents[2]
    output_dir = tmp_path / "public"
    result = subprocess.run(
        [
            sys.executable,
            str(root / "scripts" / "generate_public_demo_assets.py"),
            "--output-dir",
            str(output_dir),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "generated=8" in result.stdout

    manifest = json.loads((output_dir / "manifest.json").read_text())
    assert manifest["schema_version"] == "1.0"
    assert len(manifest["assets"]) == 8
    for item in manifest["assets"]:
        path = output_dir / item["filename"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
        assert item["synthetic"] is True
        assert item["contains_private_data"] is False
        with Image.open(path) as image:
            assert image.size == (1280, 800)
            assert image.getexif().get(36867)
            assert not image.getexif().get_ifd(34853)


def test_mock_quickstart_override_clears_external_provider_configuration():
    root = Path(__file__).resolve().parents[2]
    overlay = (root / "docker-compose.mock.yml").read_text()

    assert "MEMOLENS_QUICKSTART_PIP_INDEX_URL:-https://pypi.org/simple" in overlay
    assert "MEMOLENS_PROVIDER: mock" in overlay
    assert "MEMOLENS_MODEL_ID: mock-minicpm-v" in overlay
    assert "MEMOLENS_MODEL_BASE_URL: http://127.0.0.1:1/v1" in overlay
    assert 'MEMOLENS_MODEL_API_KEY: ""' in overlay


def test_quickstart_multipart_contains_only_named_file(tmp_path):
    root = Path(__file__).resolve().parents[2]
    image = tmp_path / "card.jpg"
    image.write_bytes(b"synthetic-image-bytes")
    probe = (
        "import importlib.util, pathlib; "
        f"p=pathlib.Path({str(root / 'scripts' / 'verify_quickstart.py')!r}); "
        "s=importlib.util.spec_from_file_location('quickstart', p); "
        "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
        f"body, content_type=m.build_multipart(pathlib.Path({str(image)!r})); "
        "assert b'synthetic-image-bytes' in body; "
        "assert b'filename=\"card.jpg\"' in body; "
        "assert content_type.endswith(m.BOUNDARY)"
    )
    subprocess.run([sys.executable, "-c", probe], check=True)
