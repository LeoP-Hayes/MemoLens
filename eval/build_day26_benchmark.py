#!/usr/bin/env python3
"""Build the Day 26 benchmark from scope-separated public artifacts only."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EVAL_ROOT = ROOT / "eval"
CORE_V2_PATH = EVAL_ROOT / "results" / "core_v2_mock.jsonl"
DAY24_PATH = EVAL_ROOT / "results" / "day24_external_provider_external_network.jsonl"
DAY25_PATH = EVAL_ROOT / "results" / "day25_core_v2_mock_observation.jsonl"
DAY19_PATH = EVAL_ROOT / "results" / "day19_core_v1.jsonl"
DEFAULT_OUTPUT = EVAL_ROOT / "results" / "day26_benchmark.jsonl"
DEFAULT_MARKDOWN = ROOT / "docs" / "benchmark.md"


FAILURE_CASES = (
    {
        "case_id": "VQA-PARTIAL-SPECIFICITY",
        "scope": "current_v7_remaining_quality_boundary",
        "status": "open_partial_support",
        "observation": "可见物体会被描述为过度具体的内容物、年龄、服装或小包装用途。",
        "root_cause": "Visual QA 的自然语言答案没有逐 claim 绑定类别置信度或证据 span。",
        "mitigation": "保留 visible evidence 边界，将 partial support 与 fully supported 分开统计。",
        "tracking": "OPEN-004",
        "source_refs": [
            "eval/results/day19_core_v1.jsonl",
            "docs/quality/open-questions.md#OPEN-004",
        ],
    },
    {
        "case_id": "EVT-001-SEQUENCE-UNDERRECALL",
        "scope": "current_v7_remaining_quality_boundary",
        "status": "open_partial_support",
        "observation": "拿铁局部状态转换未被可靠召回，安全结果只能保留顺序未知。",
        "root_cause": "严格 sequence edge 需要同一对象可验证的前后状态，当前感知输出没有给出足够证据。",
        "mitigation": "不降低 sequence 证据门槛；保留 uncertainty，未来增加 fact-to-source 对齐或独立状态转换抽取。",
        "tracking": "OPEN-005",
        "source_refs": [
            "eval/results/day19_core_v1.jsonl",
            "docs/quality/open-questions.md#OPEN-005",
        ],
    },
    {
        "case_id": "EVT-004-CITRUS-MERGE",
        "scope": "historical_o45_failure_fixed_by_v7",
        "status": "fixed_regression_retained",
        "observation": "四张仅物类相同的柑橘图曾被合并为一次 Event。",
        "root_cause": "旧抽取合同没有要求全输入覆盖或可审计的跨图 grouping 依据。",
        "mitigation": "event_extraction_v6/v7 增加 source coverage、主题聚合拆分和不确定 activity 降级；定向复测已变为四个单来源 Event。",
        "tracking": "ISSUE-20260715-004",
        "source_refs": [
            "docs/reports/week-2-report.md",
            "docs/quality/project-issue-log.md#ISSUE-20260715-004",
        ],
    },
    {
        "case_id": "OCR-002-REPAIR-LEAK",
        "scope": "historical_o45_failure_fixed_by_v2_plus",
        "status": "fixed_regression_retained",
        "observation": "合法 JSON 与 citation 曾把内部 repair 指令作为用户答案返回 HTTP 200。",
        "root_cause": "修复回合只校验 schema 与引用，没有检测 answer 是否复述内部指令。",
        "mitigation": "增加 repair-leak 检测与版本化 Prompt/cache；计划是否已发生仍需按证据边界回答。",
        "tracking": "ISSUE-20260714-001",
        "source_refs": [
            "docs/quality/project-issue-log.md#ISSUE-20260714-001",
            "eval/README.md",
        ],
    },
    {
        "case_id": "ANS-003-REFUSAL-STATE",
        "scope": "historical_o45_failure_fixed_by_memory_answer_v2",
        "status": "fixed_regression_retained",
        "observation": "文本虽拒答，结构却曾声明证据充分并继续引用 Event。",
        "root_cause": "拒答文本、insufficient_evidence 和 citations 没有被作为同一一致性合同校验。",
        "mitigation": "memory_answer_v2 令拒答状态与空 citations/low confidence 一致，并对程序性顺序问题增加动作证据门槛。",
        "tracking": "ISSUE-20260715-004",
        "source_refs": [
            "docs/quality/project-issue-log.md#ISSUE-20260715-004",
            "docs/quality/open-questions.md#OPEN-008",
        ],
    },
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_record(rows: list[dict[str, Any]], record_type: str) -> dict[str, Any]:
    matches = [row for row in rows if row.get("record_type") == record_type]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one {record_type} record")
    return matches[0]


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def git_head() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT, text=True
    ).strip()


def validate_sources() -> dict[str, list[dict[str, Any]]]:
    sources = {
        "core_v2": load_jsonl(CORE_V2_PATH),
        "day24": load_jsonl(DAY24_PATH),
        "day25": load_jsonl(DAY25_PATH),
        "day19": load_jsonl(DAY19_PATH),
    }
    core_summary = find_record(sources["core_v2"], "summary")
    day24_summary = find_record(sources["day24"], "summary")
    day25_summary = find_record(sources["day25"], "summary")
    day19_quality = find_record(sources["day19"], "quality_baseline")
    if core_summary.get("fixture_count") != 50 or core_summary.get("failed") != 0:
        raise ValueError("core_v2 source is not the expected passing 50-case baseline")
    if day24_summary.get("status") != "completed_external_provider_contract_baseline":
        raise ValueError("Day 24 source is not a completed external-provider baseline")
    if day25_summary.get("status") != "passed" or not day25_summary.get(
        "stable_snapshot_match"
    ):
        raise ValueError("Day 25 source is not a stable Mock observation")
    if day19_quality.get("status") != "complete_manual_review_baseline":
        raise ValueError("Day 19 source lacks complete sanitized quality review")
    return sources


def build_records() -> list[dict[str, Any]]:
    sources = validate_sources()
    core_header = find_record(sources["core_v2"], "run")
    core_summary = find_record(sources["core_v2"], "summary")
    day24_header = find_record(sources["day24"], "run")
    day24_summary = find_record(sources["day24"], "summary")
    day24_cases = [row for row in sources["day24"] if row.get("record_type") == "case"]
    day25_summary = find_record(sources["day25"], "summary")
    day19_run = find_record(sources["day19"], "run")
    day19_quality = find_record(sources["day19"], "quality_baseline")
    day19_summary = find_record(sources["day19"], "summary")
    cold_cases = [row for row in day24_cases if row.get("attempt") == "cold"]
    source_hashes = {
        relative(path): file_sha256(path)
        for path in (CORE_V2_PATH, DAY24_PATH, DAY25_PATH, DAY19_PATH)
    }
    run = {
        "record_type": "run",
        "benchmark_schema_version": "memolens_day26_benchmark_v1",
        "git_head": git_head(),
        "source_artifact_sha256": source_hashes,
        "privacy": "public_synthetic_plus_sanitized_aggregate_only",
        "scope_separation_required": True,
        "model_comparison_status": "single_configured_external_provider_no_cross_model_ranking",
        "local_model_or_service": "not_used",
    }
    mock = {
        "record_type": "benchmark_scope",
        "scope_id": "mock_core_v2_contract_observation",
        "provider": "mock",
        "model": "mock-eval-v1",
        "prompt_versions": core_header["prompt_versions"],
        "fixture_count": core_summary["fixture_count"],
        "contract": {
            "schema_pass_rate": core_summary["schema_pass_rate"],
            "citation_correctness_rate": core_summary["citation_correctness_rate"],
            "refusal_correctness_rate": core_summary["refusal_correctness_rate"],
            "failed": core_summary["failed"],
        },
        "reproducibility": {
            "observation_runs": day25_summary["run_count"],
            "stable_snapshot_sha256": day25_summary["stable_snapshot_sha256"],
            "cache_hits_per_run": day25_summary["cache_hits_per_run"],
        },
        "latency_boundary": day25_summary["scope"],
        "semantic_quality": "not_evaluated",
        "sources": [relative(CORE_V2_PATH), relative(DAY25_PATH)],
    }
    external = {
        "record_type": "benchmark_scope",
        "scope_id": "external_provider_public_synthetic_contract",
        "provider": day24_header["provider"],
        "model": day24_header["model"],
        "prompt_version": day24_header["prompt_version"],
        "cold_case_count": len(cold_cases),
        "contract": {
            "healthcheck_passed": day24_summary["healthcheck_passed"],
            "case_passed": sum(case["status"] == "passed" for case in day24_cases),
            "case_failed": sum(case["status"] == "failed" for case in day24_cases),
            "cold_provider_latency_ms": day24_summary["cold_provider_latency_ms"],
            "cache_hits": day24_summary["model_usage"]["cache_hits"],
        },
        "usage": day24_summary["model_usage"],
        "semantic_quality": "not_evaluated_public_cards_are_contract_probes",
        "cost_boundary": "configured_unit_prices_are_zero_not_a_free_call_claim",
        "sources": [relative(DAY24_PATH)],
    }
    real_quality = {
        "record_type": "benchmark_scope",
        "scope_id": "historical_real_provider_v7_sanitized_quality",
        "provider": day19_quality["provider"],
        "model": day19_quality["model"],
        "prompt_versions": day19_run["prompt_versions"],
        "case_grounding": day19_quality["case_grounding"],
        "claim_support": day19_quality["claim_support"],
        "citation": day19_quality["citation"],
        "historical_latency_ms": day19_summary["latency_ms"]["real_provider"],
        "token_cost_boundary": day19_summary["real_provider_token_boundary"],
        "sources": [relative(DAY19_PATH)],
    }
    summary = {
        "record_type": "summary",
        "benchmark_scope_count": 3,
        "failure_case_count": len(FAILURE_CASES),
        "scope_separation_verified": True,
        "cross_model_ranking": "not_available_only_one_external_model_is_configured",
        "current_external_model": external["model"],
        "status": "complete_scope_separated_benchmark",
    }
    failures = [{"record_type": "failure_case", **item} for item in FAILURE_CASES]
    return [run, mock, external, real_quality, *failures, summary]


def render_markdown(records: list[dict[str, Any]]) -> str:
    scopes = [row for row in records if row["record_type"] == "benchmark_scope"]
    failures = [row for row in records if row["record_type"] == "failure_case"]
    summary = find_record(records, "summary")
    mock, external, real_quality = scopes
    return "\n".join(
        [
            "# MemoLens Benchmark",
            "",
            "> 生成于 Day 26。所有数字都按评测范围保存；禁止把 Mock、公开合成外部调用和历史脱敏人工质量合并为单一分数。",
            "",
            "## 可比性边界",
            "",
            "| 范围 | Provider / Model | 输入 | 能说明什么 | 不能说明什么 |",
            "| --- | --- | --- | --- | --- |",
            f"| Mock 合同观察 | {mock['provider']} / {mock['model']} | 50 条公开合成 `core_v2` | schema、引用、拒答、缓存与稳定快照 | 真实视觉/OCR/grounding、线上性能 |",
            f"| 外部调用合同 | {external['provider']} / {external['model']} | 3 个公开合成冷调用 + 1 个缓存复用 | 外部调用、引用合同、缓存、token、延迟 | 真实语义质量或跨模型优劣 |",
            f"| 脱敏人工质量 | {real_quality['provider']} / {real_quality['model']} | 历史 25-case v7 人工审核聚合 | grounding、claim support、citation 正确性 | 当前外部网络延迟、token 或成本 |",
            "",
            "当前只配置一个外部模型，因此没有跨模型排名。",
            f"Prompt 版本：Mock 使用 `{mock['prompt_versions']['visual_qa']}` / `{mock['prompt_versions']['event_extraction']}`；公开外部调用使用 `{external['prompt_version']}`；脱敏人工质量使用 v7 记录的 Prompt 合同。",
            "",
            "## 指标",
            "",
            f"- Mock：50/50 合同通过；schema/citation/refusal 均为 {mock['contract']['schema_pass_rate']:.0%}；Day 25 的 {mock['reproducibility']['observation_runs']} 轮稳定快照为 `{mock['reproducibility']['stable_snapshot_sha256']}`。",
            f"- 外部 Provider：{external['cold_case_count']} 个冷调用；P50/P95 为 {external['contract']['cold_provider_latency_ms']['p50']:.3f}/{external['contract']['cold_provider_latency_ms']['p95']:.3f} ms；输入/输出 token 为 {external['usage']['input_tokens']}/{external['usage']['output_tokens']}；缓存命中 {external['usage']['cache_hits']} 次。单价配置为 0，不能表述为免费。",
            f"- 脱敏人工质量：case fully-supported {real_quality['case_grounding']['fully_supported_rate']:.2%}；claim fully-supported {real_quality['claim_support']['fully_supported_rate']:.2%}；citation correctness {real_quality['citation']['correctness_rate']:.2%}。历史真实批次 P50/P95 为 {real_quality['historical_latency_ms']['p50']:.3f}/{real_quality['historical_latency_ms']['p95']:.3f} ms，仅用于历史失败归因。",
            "",
            "不生成将三类范围放在同一坐标轴的性能图：那会误导为可直接比较的部署或模型排名。",
            "",
            "## 代表性失败案例",
            "",
            "| Case | 当前状态 | 根因 | 当前防线 |",
            "| --- | --- | --- | --- |",
            *[
                f"| `{item['case_id']}` | {item['status']} | {item['root_cause']} | {item['mitigation']} |"
                for item in failures
            ],
            "",
            "## 复现",
            "",
            "```bash",
            ".venv/bin/python eval/build_day26_benchmark.py",
            "```",
            "运行器只读取公开合成结果和脱敏聚合，不读取 `pictures/`、私有 review、模型回答、Provider URL 或凭据。",
            "",
            f"结果状态：`{summary['status']}`；失败案例：{summary['failure_case_count']} 条。",
            "",
        ]
    )


def write_text_atomically(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    parser.add_argument("--check-contract", action="store_true")
    args = parser.parse_args()
    records = build_records()
    if args.check_contract:
        summary = find_record(records, "summary")
        print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
        return 0
    if args.output.exists() or args.markdown.exists():
        raise ValueError("refusing to overwrite an existing Day 26 artifact")
    write_text_atomically(
        args.output,
        "\n".join(
            json.dumps(record, ensure_ascii=False, sort_keys=True) for record in records
        )
        + "\n",
    )
    write_text_atomically(args.markdown, render_markdown(records))
    print(
        json.dumps(find_record(records, "summary"), ensure_ascii=False, sort_keys=True)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
