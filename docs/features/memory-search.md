# Day 12：Event 混合检索与索引一致性

> 状态：Day 12 已完成；自动化与真实 Docker 默认检索通过，真实 FAISS runtime 由 OPEN-007 跟踪
> 搜索 API：`POST /api/v1/memory/search`
> 重建 API：`POST /api/v1/memory/index/rebuild`
> 浏览 API：`GET /api/v1/memory/events`

## 最小浏览接口

Day 18 为 iOS 日期列表新增 `GET /api/v1/memory/events`。它读取持久化 Event 事实源，按 `start_time`（缺失时使用 `created_at`）倒序返回最近 100 条，并保留完整 `source_ids`。该接口不读取向量索引，因此即使索引尚未建立，用户仍可浏览历史 Event；搜索前的增量同步和显式重建合同保持不变。

## 检索对象

Day 12 只索引结构化 Event，不直接向量化原始图片。每个 Event 生成一份确定性的可检索文档：

```text
时间
活动
可见事实
结束时间（如有）
地点（如有）
人物（如有）
不确定信息（明确标记）
标签
关联 Diary 段落
```

Event 没有显式 `start_time` 时，索引时间回退到关联 Asset 最早 EXIF；完全无时间则保留 `unknown`。Diary 的不同风格段落可以补充用户可搜索的自然语言表达，但不会修改 Event 事实。

## schema migration v3

- `memory_documents`：保存可读文本、FTS token 文本、embedding、模型 ID、content hash、时间、标签和 Asset 引用。
- `memory_documents_fts`：SQLite FTS5 虚拟表，保存 `event_id -> fts_text` 映射。
- Event 仍是业务事实源；索引表可安全清空并重建。

## 多语言文本与 embedding

当前默认 `hashing_multilingual_v1`：

- 英文使用小写 word token。
- 中文同时使用单字和双字 token。
- token 通过稳定 SHA-256 映射到固定维度，并进行 L2 归一化。
- 默认维度为 256；相同输入在不同进程中得到相同向量。

这是零下载、可复现的多语言词法向量基线，不应表述为已经部署训练型 semantic embedding。它适合先验证索引、融合、过滤、降级和一致性；后续可在相同接口替换为轻量训练模型。

## 向量后端

`MEMOLENS_SEARCH_VECTOR_BACKEND` 支持：

| 值 | 行为 |
| --- | --- |
| `auto` | FAISS 可用时使用 `IndexFlatIP`，否则使用精确 Python cosine |
| `faiss` | 强制 FAISS；依赖不可用时降级为 FTS5 |
| `python` | 使用零依赖精确 cosine，适合测试和小数据集 |
| `disabled` | 关闭向量分支，只运行 FTS5 |

FAISS 使用按 Event ID 排序的稳定映射表，SQLite 中的 embedding 是可重建来源；MVP 不把 `.faiss` 文件作为唯一事实源。可选依赖：

```bash
pip install -e 'backend[search-faiss]'
```

Docker 默认保持轻量安装。需要构建 FAISS 版本时使用跨 shell 的环境传参：

```bash
env MEMOLENS_INSTALL_TARGET='.[search-faiss]' docker compose up -d --build backend
```

并在 `.env` 中设置：

```text
MEMOLENS_SEARCH_VECTOR_BACKEND=faiss
```

当前开发环境未安装 FAISS/NumPy，自动化实际运行 `python_cosine`。因此代码已实现 FAISS adapter，但真实 FAISS 后端仍待单独验收。

## FTS5 与 RRF

中文原文先转换为单字/双字 token，避免 SQLite `unicode61` 将整段中文视为一个长 token。查询使用相同 tokenizer，并对 token 加引号，避免用户输入 FTS 运算符造成语法错误。

关键词和向量结果使用 Reciprocal Rank Fusion：

```text
score(event) = sum(1 / (rrf_k + rank))
```

默认 `rrf_k=60`。最终只依赖排名，不直接混合 BM25 与 cosine 的不同分数尺度；同分时按最佳子排名和 Event ID 稳定排序。

## 搜索请求

```json
{
  "query": "咖啡拉花",
  "top_k": 5,
  "start_time": "2026-07-12T00:00:00Z",
  "end_time": "2026-07-13T00:00:00Z",
  "tags": ["咖啡"],
  "source_ids": [],
  "use_vector": true
}
```

- `tags` 使用全部匹配语义。
- `source_ids` 使用任一匹配语义。
- 有日期过滤时，无时间 Event 不进入结果。
- 返回完整 Event、可检索文本、RRF score、keyword/vector rank 和实际向量后端。
- 向量后端故障时 `degraded=true`、`vector_backend=unavailable`，FTS5 结果仍正常返回。

## 增量同步与重建

每次搜索前执行轻量同步：

1. 从 Event 和关联 Diary 段落重新生成规范文档。
2. 比较 `content_hash`；未变化的不重算写入。
3. 新 Event 新增索引，Event/Diary 更新刷新索引。
4. 已删除 Event 的文档和孤立 FTS row 一并删除。
5. 从按 Event ID 排序的 `event_id:content_hash` manifest 生成 `index_version`。

重建 API 会清空派生索引并从业务表重新生成。相同数据库状态的多次重建得到相同 `index_version`。

## 自动化验收

- 固定咖啡、徒步、论文 fixture 能召回正确 Event。
- Diary 中的“拉花”可以召回其引用的咖啡 Event。
- 时间、标签和 Asset 元数据过滤正确。
- 无时间 Event 在日期过滤时被排除。
- 关键词与向量排名通过 RRF 合并。
- 向量故障时自动降级到 FTS5。
- Event 更新后旧索引内容消失，新内容可检索。
- Event 删除后业务文档和孤立 FTS row 被清理。
- 相同数据库状态的重建版本稳定。

## 真实 Docker 验收

2026-07-12 使用两个真实咖啡 Event 重建索引：

- `indexed_document_count=2`、`added=2`。
- `embedding_model=hashing_multilingual_v1`。
- 重建和随后搜索均返回 `index_version=a8075b233b949f86`，证明同一业务状态的索引 manifest 一致。

查询“咖啡 拉花”得到：

- 综合五张素材和 natural/minimal/english Diary 片段的 `evt_40a4cb42acb2439b889718fab245d9db` 同时获得 `keyword_rank=1`、`vector_rank=1`，RRF score 为 `0.03278688524590164`，即 `1/61 + 1/61`。
- `evt_87703b8cd0f347189949b0e31e6dbe92` 仅获得 `vector_rank=2`，RRF score 为 `1/62`。
- 实际后端为 `python_cosine`，`vector_used=true`、`degraded=false`。
- 可检索文本包含 EXIF 回退时间、Event 事实和四种已持久化 Diary 段落。

第二个纯英文 Event 被中文查询的 hashing 向量召回不能证明跨语言语义能力，可能包含哈希碰撞和共享词法结构影响。训练型 embedding 与真实 FAISS 质量/运行验收继续保留在 `OPEN-007`。
