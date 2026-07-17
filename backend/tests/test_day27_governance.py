import importlib.util
import sys
from pathlib import Path


def _load_audit_module():
    path = Path(__file__).resolve().parents[2] / "scripts" / "check_day27_governance.py"
    spec = importlib.util.spec_from_file_location("memolens_day27_governance", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_day27_governance_declares_mock_only_ci_and_local_upstream_preparation():
    audit_module = _load_audit_module()

    result = audit_module.audit()

    assert result["status"] == "passed"
    assert result["ci_scope"] == "public_synthetic_mock_only"
    assert result["external_upstream_action"] == "not_started"
    assert result["missing_files"] == []
    assert result["missing_ci_commands"] == []
    assert result["forbidden_ci_paths"] == []
