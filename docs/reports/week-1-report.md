# 第一周里程碑报告

> 完成日期：2026-07-11
> 范围：后端与视觉问答闭环

## 已完成

- FastAPI 应用、配置系统、SQLite 初始化和 `/health`。
- JPEG/PNG/WebP 上传、按文件内容校验、20 MB 限制、EXIF 拍摄时间读取、方向校正、最长边 1280 px 派生图和 SHA-256 去重。
- `MockClient`、`OpenAICompatibleClient` 和 MiniCPM-V compatible 配置。
- 单图/多图视觉问答，输出 answer、confidence、citations、uncertainty。
- Pydantic schema 校验、未知引用拒绝、结构化输出失败后最多一次修复重试。
- 缓存键包含 provider、model、提示词版本、问题、素材哈希和生成参数。
- `model_calls` 记录模型、素材数、token、延迟、缓存命中、估算费用、状态和错误类型。
- `/api/v1/providers`、`/api/v1/providers/test` 和 `/api/v1/usage/summary`。
- Dockerfile、Compose、`.env.example`、本地开发说明和 Mock Quick Start。

## 验收结果

| 验收项 | 结果 | 证据 |
| --- | --- | --- |
| 上传图片并获得带引用回答 | 通过（Mock 自动化测试 + 官方 API 实测） | `tests/test_api.py`、Swagger 实测 |
| Mock 与真实兼容 endpoint 可配置切换 | 通过（适配器测试 + 官方 API 实测） | `tests/test_provider.py`、Swagger 实测 |
| 测试不需要 API Key、网络或 GPU | 通过 | 默认 `MEMOLENS_PROVIDER=mock` |
| 相同请求命中缓存 | 通过 | cache hit 集成测试 |
| 损坏图片返回明确错误 | 通过 | HTTP 415 集成测试 |
| 结构化响应失败修复一次 | 通过 | provider 单元测试 |
| 官方 API 四图问答 | 通过 | 4 个素材均被引用，`asset_count=4` |
| 模型超时映射 | 通过 | HTTP 504 + `provider_timeout` |
| 网络/服务不可用映射 | 通过 | HTTP 503 + `provider_unavailable` |
| 鉴权失败映射 | 通过 | HTTP 502 + `provider_auth_failed` |
| 免费 API 限流映射 | 通过 | HTTP 429 + `provider_rate_limited` |
| 非法输出/引用映射 | 通过 | HTTP 502 + 独立错误码 |
| 错误信息安全 | 通过 | 响应不包含原始异常内容和 traceback |
| 多图自动化测试 | 通过 | 两张不同图片、完整引用、`asset_count=2` |
| 费用计算测试 | 通过 | 1000 输入 + 500 输出按配置单价得到 `$0.002` |
| 重试 token 累加测试 | 通过 | 两次请求累计为 250 输入、30 输出 token |
| 模型输出包装兼容 | 通过 | 纯 JSON、Markdown、`<think>` 与解释文字 |
| Python 测试 | 24 项通过 | `pytest -v` |
| Ruff 静态检查 | 通过 | `ruff check backend` |
| Docker 镜像实际构建 | 通过 | `memolens-backend:latest`，完整 14 步构建成功 |
| Docker Compose 启动 | 通过 | 容器 `memolens-backend-1` 状态为 `Up` |
| Docker 端口映射 | 通过 | `0.0.0.0:8000->8000/tcp` |
| Docker 健康检查 | 通过 | `/health` 返回 `status=ok` |
| 真实 MiniCPM-V 推理 | 通过（官方免费 API） | `MiniCPM-V-4.6-Instruct` 单图问答，实测约 1506 ms |

## 已知边界

- 当前仅支持图片；视频属于后续范围。
- HEIC 尚未承诺支持，已记录为第二周结束前需要解决的 P1 技术债。
- 费用估算依赖 `.env` 中配置的每百万 token 单价；本地/免费模型默认单价为 0。
- SQLite 适合当前单用户 MVP；多进程写入和任务队列在出现真实需求后再升级。
- 本地自动化测试使用 Python 3.13；Docker 镜像使用 Python 3.11，已经完成实际构建和启动验证。

## 官方 API 实测记录

- Provider：`minicpm_v`
- Model：`MiniCPM-V-4.6-Instruct`
- 输入：单张蛋糕图片；原始本地验收素材不进入公开仓库。
- 结果：正确识别蛋糕、切片、水果装饰和背景键盘；返回合法的结构化引用对象。
- 延迟：约 1506 ms。
- 缓存：首次请求为 `false`，仍需用相同请求复验第二次命中。
- 质量观察：模型从背景键盘进一步推断“工作或学习环境”，超出了可直接确认的视觉事实；已登记为 grounding 问题。

### 公开复现素材

历史实测图片因隐私边界不公开。仓库提供独立生成、可审计的
[`demo_assets/public/`](../../demo_assets/README.md) 合成素材，用于 Mock、CI 和公开演示复现；
它们不冒充上述真实 Provider 质量样例。

## 官方 API 多图实测记录

- 输入：`橘子.jpg`、`剥皮橘子.jpg`、`一盘橘子.jpg`、`青橘子.jpg`。
- 问题：分别描述四张图片，并比较相同点和不同点。
- Provider：`minicpm_v`。
- Model：`MiniCPM-V-4.6-Instruct`。
- 结果：模型分别识别完整橘子、剥皮橘子、一盘橘子和带叶青橘子，并完成跨图比较。
- 引用完整性：4 个输入 `asset_id` 均有对应结构化引用，没有引用输入之外的素材。
- 首次请求：`cached=false`、`asset_count=4`、`status=succeeded`、`error_code=null`。
- 实测延迟：约 2668 ms。
- 结论：Day 5 的真实多图问答与结构化输出已验收通过；缓存命中仍需使用完全相同请求复验。

## Day 5 超时与错误映射验收

采用自动化故障注入，不通过轰炸免费 API 制造异常。测试覆盖：

| 故障 | HTTP | 对外错误码 | 可重试 |
| --- | ---: | --- | --- |
| 请求超时 | 504 | `provider_timeout` | 是 |
| 连接失败 | 503 | `provider_unavailable` | 是 |
| API Key 无效 | 502 | `provider_auth_failed` | 否 |
| API 限流 | 429 | `provider_rate_limited` | 是 |
| 供应商 5xx | 503 | `provider_unavailable` | 是 |
| 非法结构化结果 | 502 | `invalid_model_response` | 是 |
| 非法素材引用 | 502 | `invalid_model_citation` | 是 |

每次模型侧失败都会在 `model_calls` 中记录 `status=failed` 和对应 `error_code`。客户端响应统一为 `code/message/retryable`，不返回 API Key、供应商原始错误或 Python traceback。

结论：Day 5 的多图问答、结构化输出、超时和细分错误映射均已完成验收。

## Day 6 缓存、Usage 与费用验收

- 请求缓存：API 集成测试验证相同请求第二次 `cached=true`、`latency_ms=0`，usage 中 `cache_hits` 增加。
- 多图 usage：自动化测试上传两张不同图片，验证两条引用和数据库 `asset_count=2`。
- 费用公式：固定输入 1000 token、输出 500 token，按输入 `$1/1M`、输出 `$2/1M` 验证结果为 `$0.002`。
- 重试统计：模拟首次非法 JSON、第二次修复成功，验证两次请求累计 250 输入 token 和 30 输出 token。
- 免费 API：当前 `.env` 单价为 0，因此真实调用 `estimated_cost_usd=0` 符合预期；BYOK 可配置实际单价。

结论：Day 6 的基础请求缓存、usage 记录、费用估算和结构化修复重试 token 累加均已完成自动化验收。

## Day 7 Docker 实测记录

- Docker：`29.6.1`。
- Docker Compose：`v5.2.0`。
- 镜像：`memolens-backend:latest`，构建耗时约 71 秒。
- Compose 资源：创建 `memolens_default` 网络和 `memolens_memolens-data` 数据卷。
- 容器：`memolens-backend-1`，状态 `Up`。
- 端口：宿主机 8000 映射到容器 8000。
- 启动日志：`Application startup complete`。
- 健康检查：`GET /health` 返回 `{"status":"ok","environment":"development"}`。

Docker 端到端验收结果：

- 容器环境已成功上传图片，并通过官方 MiniCPM-V 真实单图问答；结构化引用合法，实测延迟约 1596 ms。
- 数据持久化已通过：`docker compose restart backend` 后素材仍可查询，相同问答命中重启前缓存，`cached=true`、`latency_ms=0`。

Docker Volume 持久化验收覆盖：

- SQLite 中素材元数据仍存在。
- 处理后的图片文件仍可被 QA 服务加载。
- `response_cache` 在容器重启后仍存在。
- 缓存命中不会重复调用模型，也不会重复产生 token 和费用。

演示决策：不录制面向面试官的第一周 Swagger 后端视频。当前成果以自动化测试、真实 API 响应、Docker 日志和本报告作为验收证据；正式公开视频推迟到 iOS 端到端产品闭环完成后统一制作。

结论：Day 7 的测试、Docker 构建、容器启动、真实问答和数据持久化均已完成；第一周里程碑正式完成。

## 启动与复验

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e 'backend[dev]'
cd backend
pytest
cd ..
ruff check backend
cp .env.example .env
docker compose up --build
```
