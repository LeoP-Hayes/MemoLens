# MemoLens 隐私、Key、图片存储与数据删除

> 适用范围：v0.1.0 post-release 本地开发 MVP。当前 API 没有认证，不应直接暴露到局域网或公网，也不适合多用户共享部署。

## 数据清单

| 数据 | 位置 | 内容与风险 |
| --- | --- | --- |
| 原始图片 | `<data_dir>/assets/originals/` | 保留上传原始字节，可能包含原始 EXIF/GPS/设备信息 |
| 派生图片 | `<data_dir>/assets/processed/` | RGB JPEG、最长边受限；供模型读取，通常不携带原始 EXIF |
| Asset 元数据 | SQLite `assets` | 文件名、hash、路径、尺寸、媒体类型、拍摄时间、状态 |
| Event/Diary | SQLite 业务表 | 可见事实、推测、用户补充、正文和证据关系 |
| 搜索派生数据 | `memory_documents`、FTS5 | Event/Diary 可检索文本和 embedding，可重建 |
| QA 缓存 | `response_cache` | 问题对应的结构化回答和引用；cache key 含问题和 Asset hash 的哈希输入 |
| 模型 usage | `model_calls` | Provider、模型、token、延迟、费用估计、错误码；不存 Key 或完整模型原文 |
| Memory 审计 | `memory_answer_runs` | 用户问题、解析过滤、候选/引用 Event、状态和延迟；不复制图片 |

Docker 默认将这些数据放在命名卷 `memolens-data`；Quick Start 用独立 project 后卷名归属于 `memolens-quickstart`。本地直接运行时，默认是仓库下 `data/`，实际位置以 `MEMOLENS_DATA_DIR` 和 `MEMOLENS_DATABASE_PATH` 为准。

## 图片和元数据边界

- iOS 上传前会规范化图片，只复制 EXIF/TIFF 拍摄时间并明确丢弃 GPS。
- 直接调用后端上传接口时，服务端会原样保留原始字节。因此服务端当前不能承诺替调用方移除原始图片中的 GPS；只有 processed JPEG 用于模型调用。
- 后端从 EXIF 读取拍摄时间，并按配置的 `MEMOLENS_APP_TIMEZONE` 解释无时区值。它不能从无时区 EXIF 证明真实时区。
- 后端没有原图或缩略图下载路由。`GET /api/v1/assets/{id}` 只返回元数据，不返回服务端路径或图片字节。
- 上传给真实 Provider 时，processed JPEG、问题或结构化上下文会离开本机；其保留与训练政策取决于所配置 Provider，MemoLens 当前无法替第三方保证删除。

## API Key

- `.env` 已在 `.gitignore` 中；`.env.example` 只包含空 Key 占位。
- Key 由后端环境读取，Pydantic 字段关闭 `repr`；不要把 Key 写进源码、文档、Issue、测试 fixture、终端截图或演示录屏。
- `GET /api/v1/providers` 只报告 Provider、模型、非敏感 Base URL 和是否配置，不返回 Key。
- iOS 当前不接收 BYOK，不把 Key 存入 `UserDefaults`。未来若支持客户端 BYOK，必须使用 Keychain 并重新设计威胁模型。
- `docker-compose.mock.yml` 强制使用 Mock、空 Key 和不可达的本机占位 Base URL，避免已有 `.env` 误触发真实模型。

## 网络与日志

- Compose 只把未认证 API 绑定到 `127.0.0.1`。不要改成 `0.0.0.0`、局域网地址或公开反向代理。
- 真实 Provider 请求可能经过开发者配置的代理。代理地址和认证信息只能以运行时环境注入，不写入仓库。
- 结构解析失败日志只记录 finish reason、token、响应长度和校验错误位置/类型，不记录完整模型回答、图片或 Key。
- 当前没有日志脱敏网关、用户认证、租户隔离、磁盘加密管理或集中审计服务；本地设备与 Docker volume 的访问控制仍由操作系统负责。

## 数据删除

### Quick Start 整体清除

先确认 project 名是 `memolens-quickstart`。以下命令不可恢复，会删除原图、派生图、SQLite、WAL、缓存、usage 和 Memory audit：

```bash
docker compose -p memolens-quickstart \
  -f docker-compose.yml -f docker-compose.mock.yml down -v
```

### 其他 Docker project

不要复制上面的 project 名去清除另一个环境。先用 `docker compose -p <project> ... down` 停止目标服务并确认备份，再显式增加 `-v`。命名卷一旦删除，应用层无法恢复。

### 本地直接运行

1. 停止 FastAPI，避免 SQLite WAL 仍有写入。
2. 确认 `MEMOLENS_DATA_DIR` 和可选 `MEMOLENS_DATABASE_PATH` 的实际值。
3. 如需保留记录，先备份整个数据目录和数据库的 `-wal/-shm` 相关文件。
4. 删除已确认的数据目录；若数据库配置在目录外，单独删除已确认的数据库文件。

本文不提供通配符或自动清理脚本，避免误删错误目录。

### 当前删除限制

当前没有以下能力：

- 单个 Asset、Event、Diary 或 Memory Answer run 的公开删除 API。
- 级联清理原图、processed 文件、关系表、cache、index 和 audit 的事务式服务。
- 自动保留期、容量上限、定期清理和“已从外部 Provider 删除”的证明。

因此目前能安全说明的是“按隔离环境整体清除”，不能声称支持 GDPR 式单条用户删除。逐条删除必须先定义外键/文件生命周期、缓存失效、索引重建和审计保留策略。

## 公开演示素材

公开演示只允许使用 [`../demo_assets/public/manifest.json`](../demo_assets/public/manifest.json) 登记的合成卡片。它们由脚本生成、无真实人物地点、无 GPS，并可通过 SHA-256 审计。`demo_assets/` 根目录的其他媒体默认忽略；未知来源文件即使“看起来无害”，也不得进入提交、录屏或模型评测。

审计命令：

```bash
.venv/bin/python scripts/check_day20_release.py
```
