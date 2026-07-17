import importlib.util
import json
import sys
from pathlib import Path

import pytest


def _load_runner():
    path = Path(__file__).resolve().parents[2] / "eval" / "run_day24_external_provider.py"
    spec = importlib.util.spec_from_file_location("memolens_day24_provider", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_day24_rejects_local_provider_endpoints():
    runner = _load_runner()

    assert runner.is_external_base_url("https://provider.example/v1") is True
    assert runner.is_external_base_url("http://127.0.0.1:8001/v1") is False
    assert runner.is_external_base_url("http://host.docker.internal:8001/v1") is False


def test_day24_run_header_does_not_store_credentials_or_provider_url():
    runner = _load_runner()
    settings = runner.Settings(
        provider="openai_compatible",
        model_id="example-model",
        model_base_url="https://provider.example/v1",
        model_api_key="secret-value-must-not-be-recorded",
    )

    # The actual network execution is intentionally not part of unit tests.
    serialized = json.dumps(runner.build_run_header(settings), sort_keys=True)
    assert "secret-value-must-not-be-recorded" not in serialized
    assert "provider.example" not in serialized
    assert runner.PUBLIC_SYNTHETIC_GENERATOR_VERSION.startswith("day24_")


def test_day24_rejects_mock_even_when_a_key_is_present():
    runner = _load_runner()
    settings = runner.Settings(
        provider="mock",
        model_id="mock-model",
        model_base_url="https://provider.example/v1",
        model_api_key="configured-but-invalid-for-mock",
    )

    with pytest.raises(ValueError, match="external Provider"):
        runner.validate_external_settings(settings)


def test_day24_isolates_database_without_duplicate_settings(tmp_path):
    runner = _load_runner()
    settings = runner.Settings(
        provider="openai_compatible",
        model_id="example-model",
        model_base_url="https://provider.example/v1",
        model_api_key="configured",
    )

    isolated = runner.make_isolated_settings(settings, tmp_path)

    assert isolated.provider == "openai_compatible"
    assert isolated.data_dir == tmp_path / "data"
    assert isolated.database_path == tmp_path / "day24.db"
