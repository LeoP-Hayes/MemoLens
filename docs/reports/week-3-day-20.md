# 第三周 Day 20 验收

> 日期：2026-07-15
> 状态：完成

## 5 分钟 Mock Quick Start

根 README 现在使用独立 Docker project `memolens-quickstart`，并叠加 `docker-compose.mock.yml`。Overlay 强制：

- `MEMOLENS_PROVIDER=mock`。
- `MEMOLENS_MODEL_ID=mock-minicpm-v`。
- 空 `MEMOLENS_MODEL_API_KEY`。
- 不可达的容器本机占位 Base URL，确保 Mock 不向外请求。
- 官方 PyPI 默认构建索引，可由单独 Quick Start 运行时变量替换。

这意味着即使开发者已有包含真实 Provider 配置的 `.env`，Quick Start 也不会误调用真实模型。容器内最终检查为 `provider=mock`、`api_key_configured=false`；API 仍只绑定 `127.0.0.1`。

`scripts/verify_quickstart.py` 只依赖 Python 标准库和已提交合成 JPEG，通过 HTTP 实际执行：

```text
health → providers → 3 assets → QA → Event → Timeline → Diary
       → Memory index → keyword search → grounded answer → provider test → usage
```

在 Docker 29.6.1、空白 `memolens-day20` volume、端口 18020 的最终结果：

```json
{
  "deduplicated_assets": 0,
  "diary_paragraphs": 1,
  "extracted_events": 1,
  "indexed_documents": 1,
  "memory_citations": 1,
  "model": "mock-minicpm-v",
  "provider": "mock",
  "search_results": 1,
  "status": "passed",
  "timeline_events": 1,
  "uploaded_assets": 3,
  "usage_calls": 4,
  "usage_tokens": 0
}
```

首次直接构建时，BuildKit 无法连接清华 PyPI；改用官方 PyPI 后仍因 Docker VM 未继承系统代理而超时。读取当前系统代理状态后，将代理仅作为本次 `MEMOLENS_BUILD_PROXY_URL` 运行时变量传给 build args，构建和启动成功。具体代理地址没有写入 `.env`、Compose、日志文档或演示脚本。这是部署网络诊断，不是 Provider/Key 失败。

## 架构和 Model Gateway

新增 [`../architecture/system-architecture.md`](../architecture/system-architecture.md)，用当前代码描述：

```text
Asset → Event → Timeline → Diary → Memory Index → Grounded Answer
```

文档覆盖组件关系、四段请求数据流、`MultimodalModelClient` 五个方法、Mock 与 OpenAI-compatible/MiniCPM-V adapter、稳定错误映射，以及结构错误、时间缺失、向量降级、文件缺失和同步长调用等失败边界。Mock 成功明确只证明流程、schema、引用和持久化，不证明视觉语义质量。

## 隐私和删除边界

新增 [`../privacy-and-data.md`](../privacy-and-data.md)，逐项列出 originals、processed、SQLite 业务表、FTS/embedding、QA cache、usage 和 Memory audit。

关键结论：

- iOS 路径只保留拍摄时间并移除 GPS；直接后端上传的 original 仍保存原始字节，可能含 GPS。
- 真实 Provider 接收 processed JPEG/问题/上下文，第三方保留与训练政策不由 MemoLens 保证。
- API 无认证、无公网部署合同、无原图下载路由。
- 当前没有单 Asset/Event/Diary 删除 API、自动保留期或跨文件/数据库事务式清理；只能如实说明按隔离环境整体删除。
- 新增 `OPEN-012` 跟踪逐条删除、缓存失效、索引重建和文件补偿策略。

## 公开演示资产和录制脚本

`scripts/generate_public_demo_assets.py` 生成 8 张 1280×800 JPEG 几何卡片。每张包含固定 `DateTimeOriginal`，不含 GPS；`manifest.json` 保存当前产物的 SHA-256、尺寸、时间、生成来源和隐私声明。跨 Pillow/字体版本不承诺字节完全一致，重新生成后以新 manifest 为准。`demo_assets/` 根目录其他媒体默认忽略，未知来源文件没有被读取像素或纳入公开演示。

`scripts/check_day20_release.py` 校验 manifest/文件集合、SHA-256、JPEG 合同、EXIF 时间、空 GPS、`.env`/未知媒体忽略状态、Mock overlay 和必要文档。结果：

```text
day20_public_release=passed assets=8 unknown_media_pixels_read=false
```

[`../demo/recording-script.md`](../demo/recording-script.md) 固定 5～6 分钟分镜，每段标注“已实现”“Mock 工程验收”或“未实现”。脚本不打开 `.env`/私有 fixture，不展示个人路径，不把 Mock 输出包装成真实模型质量，并在结尾明确无认证、无逐条删除、无异步进度和 claim-level grounding 未完成。

## 验收结论

- README 的隔离 Mock 启动和 HTTP 主链路已从空卷真实运行。
- 公开演示素材完全可重建并有 SHA-256/EXIF/隐私审计，不依赖私人图片。
- 架构、Model Gateway、Key、图片落盘、网络、日志和删除限制均与当前代码一致。
- `check_day20_release.py` 与 3 项新增 Day 20 测试通过；全量 189 项 pytest 与 `ruff check backend scripts eval` 通过。唯一警告仍是 `OPEN-009` 已跟踪的 Starlette TestClient/httpx 弃用提示。
- 仓库仍没有 Git history，Day 20 不越权创建 commit/tag；安全首个基线进入已排期的 `OPEN-011`，由 Day 21 在全仓审计后处理。
