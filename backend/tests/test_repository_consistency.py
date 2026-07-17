import importlib.util
import sys
from pathlib import Path


def _load_audit_module():
    path = Path(__file__).resolve().parents[2] / "scripts" / "check_repository_consistency.py"
    spec = importlib.util.spec_from_file_location("memolens_repository_consistency", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_repository_documents_routes_and_public_settings_stay_in_sync():
    audit_module = _load_audit_module()

    result = audit_module.audit()

    assert result["status"] == "passed", result["errors"]
    assert result["api_route_count"] == 17
    assert result["documented_api_route_count"] == result["api_route_count"]
    assert result["missing_env_keys"] == []
