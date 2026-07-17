# MemoLens Backend

FastAPI 后端承载当前完整证据链：Asset → Event → Timeline → Diary → Memory Index → Grounded Answer。模块职责、17 条路由、设置表和维护不变量见 [`../docs/development/codebase-guide.md`](../docs/development/codebase-guide.md)。

## 从仓库根目录启动

```bash
python -m venv .venv
.venv/bin/python -m pip install -e "./backend[dev]"
.venv/bin/uvicorn app.main:app \
  --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

打开 `http://127.0.0.1:8000/docs` 完成 Mock 链路验证。Mock 不读取外部图片服务、不需要 API Key，也不证明真实视觉质量。外部 Provider 只有在服务所有者明确配置并授权公开输入后才可调用；`.env.example` 的 Key 必须保持为空。

如果已进入 `backend/`，等价命令为 `../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`。不要依赖未说明的工作目录。

## API 导航

多图事件抽取使用 `POST /api/v1/events/extract`，接收 3～8 个已经上传且不重复的 `asset_id`。完整请求、响应、证据不足和引用校验规则见 [`../docs/features/event-extraction.md`](../docs/features/event-extraction.md)。

已持久化 Event 可通过 `POST /api/v1/events/timeline` 排序和可解释去重，规则见 [`../docs/features/event-timeline.md`](../docs/features/event-timeline.md)。

Diary 使用 `POST /api/v1/diaries/generate` 从持久化 Event 生成；查询、编辑和风格重写规则见 [`../docs/features/diary-generation.md`](../docs/features/diary-generation.md)。

最近 Event 浏览使用 `GET /api/v1/memory/events`，Event 混合检索使用 `POST /api/v1/memory/search`；索引重建、FTS5、向量后端和降级规则见 [`../docs/features/memory-search.md`](../docs/features/memory-search.md)。

历史记忆问答使用 `POST /api/v1/memory/answer`，只基于检索候选回答并返回 Event/Asset/Diary 引用，详见 [`../docs/features/memory-answer.md`](../docs/features/memory-answer.md)。

## 统一错误响应

模型侧失败不会透传供应商原始内容，而是返回稳定结构：

```json
{
  "code": "provider_timeout",
  "message": "模型响应超时，请稍后重试",
  "retryable": true
}
```

已覆盖 `provider_timeout`、`provider_unavailable`、`provider_auth_failed`、`provider_rate_limited`、`invalid_model_response` 和 `invalid_model_citation`。运行 `pytest -v` 可执行全部故障注入验收。

## 测试覆盖

当前自动化测试还覆盖多图引用和 `asset_count`、请求缓存、按 token 单价估算费用，以及结构化修复重试的 token 累加。运行：

```bash
.venv/bin/ruff format --check backend eval scripts
.venv/bin/ruff check backend eval scripts
.venv/bin/pytest -q backend
.venv/bin/python scripts/check_repository_consistency.py
```

发布后的当前回归数量以命令输出为准；[`../docs/releases/v0.1.0.md`](../docs/releases/v0.1.0.md) 中的数量是不可变 tag 的历史证据，不随 `main` 改写。
