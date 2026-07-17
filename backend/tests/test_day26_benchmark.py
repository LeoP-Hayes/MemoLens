import importlib.util
import sys
from pathlib import Path


def _load_builder():
    path = Path(__file__).resolve().parents[2] / "eval" / "build_day26_benchmark.py"
    spec = importlib.util.spec_from_file_location("memolens_day26_benchmark", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_day26_build_keeps_three_scopes_and_five_failure_cases_separate():
    builder = _load_builder()

    records = builder.build_records()
    scopes = [item for item in records if item["record_type"] == "benchmark_scope"]
    failures = [item for item in records if item["record_type"] == "failure_case"]
    summary = builder.find_record(records, "summary")

    assert len(scopes) == 3
    assert len(failures) == 5
    assert summary["scope_separation_verified"] is True
    assert summary["cross_model_ranking"].startswith("not_available")
    assert scopes[1]["prompt_version"] == "visual_qa_v4"


def test_day26_markdown_has_no_false_cross_scope_comparison():
    builder = _load_builder()

    markdown = builder.render_markdown(builder.build_records())

    assert "当前只配置一个外部模型，因此没有跨模型排名。" in markdown
    assert "不生成将三类范围放在同一坐标轴的性能图" in markdown
    assert "VQA-PARTIAL-SPECIFICITY" in markdown
