# MemoLens 代码库开发指南

> 维护基线：2026-07-16。本文描述 `v0.1.0` 之后的当前工作树，用于结构导航、接口核对和回归维护；本轮只做整理与加固，**不新增产品功能**。

## 1. 状态边界

- `v0.1.0` 是已存在的本地不可变发布标签，发布说明和其中的历史测试数量应按标签保留。
- 当前 `main` 是 post-release 工作线，包含发布后的 Diary 兼容修复与代码库维护；它不能反向改写标签证据。
- 仓库当前没有 Git remote，不能把本地 tag 描述为已 push、GitHub Release 或已部署。
- 视频、PDF、训练型 embedding、真实 FAISS、鉴权、多用户和公网部署仍属于规划或开放问题，不在当前实现范围。

## 2. 顶层目录职责

| 路径 | 单一职责 | 维护规则 |
| --- | --- | --- |
| `backend/` | FastAPI、领域模型、SQLite、Provider 适配和 Python 测试 | 业务事实与错误合同以这里为准 |
| `ios/MemoLens/` | SwiftUI 客户端、DTO、网络层和 Xcode 测试 | 不保存 Provider Key，不拼接服务端磁盘路径 |
| `eval/` | 冻结 fixture、Mock 合同、外部调用计划和脱敏聚合 | Mock、外部 Provider、人工质量必须分 scope |
| `scripts/` | 发布、治理、候选和仓库一致性审计 | 默认只读审计；生成脚本必须显式输出路径 |
| `docs/` | 架构、功能、开发、质量、报告和发布说明 | 新文档进入对应分类并更新 `docs/README.md` |
| `demo_assets/public/` | 可提交、可重建的公开合成演示卡片 | 由 manifest 和生成脚本约束 |
| `.github/` | Mock-only CI、Issue/PR 模板 | 不读取私有素材，不调用外部 Provider |

根目录只保留项目入口、贡献/安全规则、Compose 配置和两份项目规划。`data/`、`pictures/`、`.env`、私有审核和 Xcode 产物均被忽略，不是可提交项目结构的一部分。

## 3. 主数据流与事实边界

```text
Asset -> Event -> Timeline -> Diary -> Memory Index -> Grounded Answer
```

- Asset 是素材身份层：原始字节 hash、文件路径、尺寸和 EXIF 时间。
- Event 是结构化事实层：可见事实与不确定项分离，引用必须属于真实 Asset。
- Timeline 是确定性派生：排序、合并和 merge reason，不新增视觉事实。
- Diary 是表达层：每段确定性映射回 Event/Asset，不反向修改 Event。
- Memory Index 是可重建派生层：SQLite 业务表才是事实源。
- Grounded Answer 只使用检索候选，证据不足时拒答并返回稳定引用结构。

## 4. 后端模块图

| 模块 | 职责 |
| --- | --- |
| `app/main.py` | 路由、依赖、lifespan 和统一错误 envelope |
| `app/config.py` | `MEMOLENS_*` 设置、范围与安全校验 |
| `app/schemas.py` | HTTP 请求/响应 DTO；负责空白、去重和范围校验 |
| `app/domain.py` | Event/Diary/Job 领域不变量 |
| `app/db.py` | migration v1-v6、事务和关系查询 |
| `app/services/media.py` | 上传限制、解码、EXIF、去重和文件清理 |
| `app/services/events.py` | 多图抽取、引用边界和整批 Event 持久化 |
| `app/services/timeline.py` | 时间排序和可解释合并 |
| `app/services/diaries.py` | Event 引用映射、Diary 生成/编辑/重写 |
| `app/services/memory.py` | 派生索引、FTS/vector/RRF 与降级 |
| `app/services/memory_answer.py` | 问题过滤、检索候选、拒答、引用和审计 |
| `app/providers/base.py` | Provider 协议和结构化返回类型 |
| `app/providers/mock.py` | 离线确定性合同，不代表视觉质量 |
| `app/providers/openai_compatible.py` | OpenAI-compatible HTTP、修复回合和安全解析 |
| `app/prompts/` | 不可覆盖的版本化 Prompt；旧版本用于历史复现 |
| `app/retrieval/` | hashing embedder 与可降级 vector backend |

Provider 适配器较长是因为四类结构化任务共享安全解析和 repair 逻辑。维护时优先保持公开类和测试入口稳定；拆分文件必须是独立重构任务，不能与行为变化混在一起。

## 5. HTTP 接口清单

以下 17 条路由由 `backend/app/main.py` 定义；`scripts/check_repository_consistency.py` 会阻止代码新增/删除路由后遗漏本文。

| 方法与路径 | 输入/输出 | 主要失败边界 |
| --- | --- | --- |
| `GET /health` | 环境与健康状态 | 启动/数据库初始化错误 |
| `POST /api/v1/assets` | multipart 图片 -> Asset | 空文件、大小/像素、格式、处理失败 |
| `GET /api/v1/assets/{asset_id}` | Asset 元数据 | `asset_not_found` |
| `POST /api/v1/qa` | 问题 + 1-12 Asset -> 引用回答 | 文件缺失、Provider、引用、缓存 |
| `POST /api/v1/events/extract` | 3-8 Asset -> Event 列表 | Provider 结构/引用、整批保存 |
| `POST /api/v1/events/timeline` | Event ID -> 排序/合并结果 | Event/Asset 引用缺失 |
| `POST /api/v1/diaries/generate` | Event ID + 风格 -> Diary | Event 缺失、模型引用、保存失败 |
| `GET /api/v1/diaries/{diary_id}` | Diary | `diary_not_found` |
| `PATCH /api/v1/diaries/{diary_id}` | 标题/段落编辑 | 段落数量和空白文本 |
| `POST /api/v1/diaries/{diary_id}/rewrite` | 风格/补充 -> 新 Diary | 原 Diary/Event 缺失、Provider |
| `POST /api/v1/memory/index/rebuild` | 重建派生索引 | 业务引用或本地存储错误 |
| `GET /api/v1/memory/events` | 最近 100 个 Event | 仅浏览事实表，不依赖索引 |
| `POST /api/v1/memory/search` | 查询/过滤 -> RRF 结果 | vector 不可用时显式 degraded |
| `POST /api/v1/memory/answer` | 历史问题 -> grounded answer | 日期冲突、无证据、模型引用 |
| `GET /api/v1/providers` | 当前 Provider 摘要 | 不返回 API Key |
| `POST /api/v1/providers/test` | Provider catalog 健康检查 | 鉴权、超时、模型不存在 |
| `GET /api/v1/usage/summary` | 调用/缓存/token/成本聚合 | 只统计已记录调用 |

正常业务错误和校验错误统一返回：

```json
{"code": "stable_code", "message": "面向用户的中性消息", "retryable": false}
```

Provider 原文、Key、traceback 和请求内容不得进入响应；未预期异常也必须保留同一结构。

## 6. 设置与安全默认值

| 设置 | 默认/示例 | 说明 |
| --- | --- | --- |
| `MEMOLENS_ENVIRONMENT` | `development` | 健康响应环境标识 |
| `MEMOLENS_PROVIDER` | `mock` | `mock/openai_compatible/minicpm_v` |
| `MEMOLENS_MODEL_ID` | `mock-minicpm-v` | 非空模型 ID |
| `MEMOLENS_MODEL_BASE_URL` | OpenAI-compatible `/v1` | 仅绝对 HTTP(S)，禁止凭据、query、fragment |
| `MEMOLENS_MODEL_API_KEY` | 空 | 只从服务端环境读取，示例不得填值 |
| `MEMOLENS_MODEL_TIMEOUT_SECONDS` | `90` | 单次上游调用超时，不是整条请求上限 |
| `MEMOLENS_MODEL_MAX_OUTPUT_TOKENS` | `800` | Provider 输出上限 |
| `MEMOLENS_MODEL_*_COST_PER_MILLION_USD` | `0` | 只用于 usage 估算 |
| `MEMOLENS_PROMPT_VERSION` | `visual_qa_v4` | QA/cache 合同版本 |
| `MEMOLENS_EVENT_EXTRACTION_PROMPT_VERSION` | `event_extraction_v7` | Event 当前版本 |
| `MEMOLENS_SEARCH_EMBEDDING_DIMENSIONS` | `256` | hashing embedding 维度 |
| `MEMOLENS_SEARCH_VECTOR_BACKEND` | `auto` | `auto/faiss/python/disabled`；不可用时降级 |
| `MEMOLENS_SEARCH_RRF_K` | `60` | keyword/vector rank 融合参数 |
| `MEMOLENS_APP_TIMEZONE` | `Asia/Shanghai` | 无时区 EXIF 的解释时区 |
| `MEMOLENS_MAX_UPLOAD_BYTES` | `20971520` | 上传字节上限 |
| `MEMOLENS_MAX_IMAGE_PIXELS` | `40000000` | 解码前像素门禁 |
| `MEMOLENS_IMAGE_MAX_EDGE` | `1280` | processed JPEG 最长边 |

`MEMOLENS_DATA_DIR` 和 `MEMOLENS_DATABASE_PATH` 是本地/容器路径覆盖项；默认分别为 `data` 和 `<data_dir>/memolens.db`。`MEMOLENS_PIP_INDEX_URL` 只供 Docker build 使用，不进入运行时 `Settings`。

## 7. iOS 结构

| 文件 | 职责 |
| --- | --- |
| `AppEnvironment.swift` | 构建配置/UserDefaults Base URL 安全校验 |
| `APIModels.swift` | FastAPI snake_case/date DTO |
| `APIClient.swift` | JSON 请求、multipart 上传与统一错误解码 |
| `APIError.swift` | transport/decoding/server/cancelled 错误语义 |
| `PhotoSelection.swift` | 图片规范化、EXIF 时间保留、GPS 移除 |
| `QuestionView.swift` | 多图 QA 状态机与引用回看 |
| `DiaryView.swift` | Asset -> Event -> Timeline -> Diary 状态机 |
| `Day18View.swift` | Provider/usage、记忆浏览、检索与来源元数据 |
| `RootView.swift` | 五页导航 |

常规 Scheme 保持离线可跑；`MemoLensLiveIntegration` 和 `MemoLensCandidateDemo` 只在显式环境与公开合成 Simulator 下执行。

## 8. 脚本与验证顺序

| 脚本 | 用途 | 是否写入 |
| --- | --- | --- |
| `check_repository_consistency.py` | 全部 tracked Markdown 链接、导航、API、设置、进度边界 | 否 |
| `check_day20_release.py` | 公开演示素材和隐私边界 | 否 |
| `check_mvp_candidate.py` | tracked 文件、secret/大小/ignored 边界 | 否 |
| `verify_mvp_candidate.py` | Docker Mock 候选闭环 | 写临时运行数据 |
| `check_day27_governance.py` | Mock-only CI 和治理文件 | 否 |
| `check_day28_release.py` | 发布文档、P0 和本地 tag 祖先关系 | 否 |
| `generate_public_demo_assets.py` | 重建公开卡片 | 仅显式输出目录 |
| `verify_quickstart.py` | 已运行 Mock API 的 Quick Start 合同 | 写服务对应数据卷 |

从仓库根目录运行日常维护门禁：

```bash
.venv/bin/ruff format --check backend eval scripts
.venv/bin/ruff check backend eval scripts
.venv/bin/pytest -q backend
.venv/bin/python scripts/check_repository_consistency.py
.venv/bin/python eval/run_core_eval.py \
  --fixtures eval/fixtures/core_v2.jsonl \
  --output /tmp/core_v2_mock.jsonl
.venv/bin/python eval/verify_core_v2_reproducibility.py
.venv/bin/python eval/build_day26_benchmark.py --check-contract
.venv/bin/python scripts/check_mvp_candidate.py --require-git-head
.venv/bin/python scripts/check_day27_governance.py
.venv/bin/python scripts/check_day28_release.py --require-tag
```

生成评测产物时使用新的 `/tmp` 或显式新文件；多数脚本会拒绝覆盖冻结结果。外部 Provider、私有素材和人工审核不属于日常门禁。

## 9. 维护不变量

1. DB context 异常必须 rollback；一组 Event 要么全部保存，要么全部失败。
2. 相同 Asset hash 在并发竞争下仍返回既有记录，并清理竞争者的临时文件。
3. response cache 是派生数据；损坏条目应删除并重新计算，不能持续制造 500。
4. 所有 ID 列表先 trim，再检查空白与重复。
5. Model Gateway 的 2xx 响应也必须是 JSON object；catalog 的 `data` 必须是 list。
6. Diary/Event 的模型引用只允许指向本次输入，并在落库前映射为真实 ID。
7. 向量分支失败不能阻塞 keyword 搜索，必须暴露 `degraded`。
8. 文档中的“当前”与历史 Day 报告分开；历史数字不随 HEAD 回归结果改写。

已发生故障与未解决边界分别写入 [`../quality/project-issue-log.md`](../quality/project-issue-log.md) 和 [`../quality/open-questions.md`](../quality/open-questions.md)。
