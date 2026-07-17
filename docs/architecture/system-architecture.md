# MemoLens 系统架构与数据流

> 当前实现边界：v0.1.0 post-release / 本地开发 MVP。本文描述仓库现状，不把候选功能写成已完成能力。

## 一条可追溯的记忆链

```mermaid
flowchart LR
    A["Asset<br/>原图、派生图、hash、EXIF 时间"] --> E["Event<br/>事实、不确定项、来源引用"]
    E --> T["Timeline<br/>时间排序、可解释合并"]
    T --> D["Diary<br/>段落到 Event/Asset 的引用"]
    E --> I["Memory Index<br/>FTS5 + 可选向量 + RRF"]
    D --> I
    I --> Q["Grounded Answer<br/>过滤、检索、拒答、引用"]
```

这一中间层设计把模型生成与事实身份分开：

- Asset 用 SHA-256 去重，保存处理状态、拍摄时间和文件路径，是证据的稳定身份。
- Event 是视觉事实层；`visible_facts` 与 `uncertain_claims` 分开，`source_ids` 必须引用真实 Asset。
- Timeline 确定性地优先使用 Event 时间，再回退到 Asset EXIF；合并时保留原因和来源并集。
- Diary 是表达层，不反向修改 Event。每个段落通过关系表映射到 Event 和 Asset。
- Memory Index 是可重建派生层，Event/Diary 业务表仍是事实源。
- Grounded Answer 先解析时间等过滤条件，再检索 Event；回答返回 Event、Asset、Diary/Paragraph 引用，证据不足时拒答。

字段级关系和 SQLite 约束见 [`domain-models.md`](domain-models.md)。

## 运行组件

```mermaid
flowchart TB
    IOS["SwiftUI iOS Client"] -->|"HTTP JSON / multipart<br/>127.0.0.1 dev API"| API["FastAPI API"]
    API --> MEDIA["Media Service<br/>校验、去重、规范化"]
    API --> EVENT["Event / Timeline / Diary / Memory Services"]
    EVENT --> GATEWAY["MultimodalModelClient"]
    GATEWAY --> MOCK["MockClient<br/>离线流程验证"]
    GATEWAY --> OAI["OpenAICompatibleClient<br/>openai_compatible / minicpm_v"]
    MEDIA --> FILES["originals/ + processed/"]
    EVENT --> DB["SQLite WAL<br/>业务表、缓存、usage、audit"]
    FILES --> VOL["Docker named volume or local data_dir"]
    DB --> VOL
```

FastAPI 当前是同步请求模型的本地开发 API。Compose 只绑定 `127.0.0.1`；没有用户认证、租户隔离、异步 Job 查询或公网部署合同。

## 请求数据流

### 1. 图片进入 Asset

1. `POST /api/v1/assets` 限制字节数、像素数和 JPEG/PNG/WEBP 格式。
2. 对原始字节计算 SHA-256；相同内容返回已有 Asset。
3. 原始字节写入 `assets/originals/`；旋转并缩放后的 RGB JPEG 写入 `assets/processed/`。
4. SQLite 保存路径、hash、尺寸、媒体类型、拍摄时间和处理状态，不保存图片二进制。
5. 后续模型调用只读取 processed JPEG；原始文件不直接发送给 Provider。

### 2. Asset 变成 Event 与 Timeline

`POST /api/v1/events/extract` 读取 3～8 个已存在 Asset，通过 Model Gateway 请求结构化 Event。Pydantic 和服务层验证来源引用、时间范围和字段合同；模型不能引用输入集合之外的 Asset。若直接 Event 输出失败，当前实现可进入 grounded fallback。`POST /api/v1/events/timeline` 不调用模型，确定性排序并可解释去重。

### 3. Event 变成 Diary

`POST /api/v1/diaries/generate` 把 Event 转换为短 `event_ref` 后交给 Provider。Provider 只能返回这些短引用；服务再映射回真实 Event/Asset，并把段落关系持久化。用户补充与 Event 冲突时保留 conflict，不篡改视觉事实。

### 4. Event/Diary 进入 Memory

`POST /api/v1/memory/index/rebuild` 生成 Event 检索文档、FTS5 内容和 embedding。搜索使用 keyword、可选 vector 与 RRF；向量不可用时显式返回 degraded 状态。`POST /api/v1/memory/answer` 不把数据库 `created_at/updated_at` 当作经历证据，只把受控 Event 上下文发送给 Provider，并在返回后校验引用。

## Model Gateway

`backend/app/providers/base.py` 定义 `MultimodalModelClient` 协议：

- `answer`：多图视觉问答。
- `extract_events`：结构化 Event 抽取。
- `write_diary`：基于已有 Event 写作。
- `answer_memory`：基于检索上下文回答历史问题。
- `healthcheck`：Provider 可用性检测。

`create_provider` 当前有两类实现：

| 配置 | 实现 | 外部网络 | 能否说明视觉质量 |
| --- | --- | --- | --- |
| `mock` | `MockClient` | 否 | 否，只证明链路、schema、引用和持久化 |
| `openai_compatible` | `OpenAICompatibleClient` | 是 | 只能引用对应版本的真实评测 |
| `minicpm_v` | 同一 OpenAI-compatible adapter，Provider 名称不同 | 是 | 只能引用对应版本的真实评测 |

统一 Gateway 的价值是业务服务不依赖供应商响应格式；切换 Provider 不改变 Asset/Event/Diary 合同。Key 只由服务端环境注入，Provider 原始错误被映射成稳定错误码，客户端不会收到 Key、上游原文或 traceback。

## 失败边界

| 边界 | 当前行为 | 尚未解决 |
| --- | --- | --- |
| 非法/过大图片 | 上传前返回稳定 4xx，失败文件清理 | HEIC 不在后端直接上传合同中 |
| Provider 超时/鉴权/限流 | 映射为稳定错误码和 retryable 标记 | 同步长调用缺少 Job/SSE 进度 |
| 模型结构错误 | 有限修复后继续严格 Pydantic/引用校验 | 不能证明每个自然语言 claim 都完全 grounded |
| 时间缺失 | Event 时间回退 EXIF，否则标记 unknown | 无时区 EXIF 不能推断真实时区 |
| Vector 不可用 | keyword 可继续，返回 degraded | FAISS 并非默认必需路径 |
| 文件或 DB 缺失 | 返回稳定冲突/不存在错误 | 当前没有自动修复或逐条数据删除 API |
| Mock 成功 | 证明 HTTP 到持久化的工程闭环 | 不证明真实视觉语义、延迟或成本 |

接口细节和已发生问题分别见 [`../features/`](../features/) 与 [`../quality/project-issue-log.md`](../quality/project-issue-log.md)。
