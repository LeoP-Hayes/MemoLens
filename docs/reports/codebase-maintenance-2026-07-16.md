# post-release 全仓整理与鲁棒性审查（2026-07-16）

## 范围与结论

本轮从仓库根目录重新扫描后端、iOS、评测、脚本、Compose、CI、接口、设置和全部候选 Markdown。范围严格限定为结构整理、文档同步、错误修复和回归加固，没有新增视频、PDF、FAISS、鉴权、多用户、部署或其他产品能力。

当前主链路保持不变：

```text
Asset -> Event -> Timeline -> Diary -> Memory Index -> Grounded Answer
```

审查确认 `v0.1.0` 本地 annotated tag 仍固定在 `6703dc8`，且是当前 `main` 的祖先；当前工作树属于 post-release 维护，未移动标签，也没有 remote/push/GitHub Release/部署动作。

## 结构与文档整理

- 新增 [`../development/codebase-guide.md`](../development/codebase-guide.md)，集中说明顶层目录、后端/iOS 模块、17 条 API、18 个公开设置、脚本写入边界和维护不变量。
- 后端启动命令改为明确从仓库根目录运行，不再依赖隐含 `cd backend`。
- 文档导航补齐 Day 22/23、7 月 14/16 面试记录和当前维护指南。
- 当前口径改为 `event_extraction_v7`、四种 Diary style、schema migration v1-v6；历史 Day 报告和 `v0.1.0` 测试数字不被覆盖。
- 第 4 周状态从“进行中”修正为“完成”；发布脚本从“tag 必须等于 HEAD”修正为“annotated tag 必须存在且是 HEAD 祖先”，兼容正常的发布后提交。
- 对 88 个 Python 文件执行统一 Ruff format，并把 `ruff format --check` 纳入 Mock CI。

## 代码修复

| 边界 | 原风险 | 当前处理 |
| --- | --- | --- |
| Asset 并发去重 | 两个相同 hash 同时通过先查后插，竞争失败者返回 500 并残留错误语义 | SQLite insert 冲突后读取 hash winner，返回 `deduplicated=true`，删除竞争者文件 |
| Event 批量保存 | Provider 返回多个 Event 时逐条事务，后续失败会留下半批数据 | `insert_events` 使用单事务，任一失败整批 rollback |
| SQLite context | 异常依赖 close 的隐式 rollback | 显式 rollback 后重抛 |
| QA cache | 非 JSON/非 object cache 会持续触发 500 | 删除损坏派生条目并按 cache miss 重算 |
| 请求输入 | 空格问题、空白 ID、trim 后重复 ID 可穿过长度/唯一性校验 | 所有相关 DTO 先 trim，再拒绝空白和重复 |
| Provider 2xx | 非 JSON或 JSON array 被后续解析误分类 | `_post` 只接受 JSON object；catalog `data` 必须为 list |
| Base URL | query/fragment 与路径拼接后形成错误或含敏感参数的 endpoint | Python/iOS 同时拒绝 query、fragment 和嵌入凭据 |
| multipart 文件名 | 换行、引号或编码后的控制字符可破坏 header/存储名称 | iOS 转义 header；后端解码、取 basename、移除控制字符并限长 |
| 500 合同 | 未预期异常可能返回非统一响应 | 返回稳定 `internal_error/message/retryable`，响应不含 traceback/内部详情 |
| Diary 错误归因 | 本地保存异常会被误报成 Provider 失败 | Provider 调用与本地转换/持久化分开归因 |

## 自动一致性门禁

新增 `scripts/check_repository_consistency.py`，验证：

- 所有候选 Markdown 的本地链接都位于仓库内且目标存在；
- 分类目录下的文档都进入 `docs/README.md`；
- `backend/app/main.py` 的 17 条路由都进入代码库指南；
- `.env.example` 包含 18 个公开运行设置，且 API Key 保持为空；
- 第 4 周完成状态和 post-release/不新增功能边界没有漂移。

该脚本有 pytest 回归，并已进入 GitHub Mock-only CI 和贡献者本地命令。

## 最终验证

| 验证 | 结果 |
| --- | --- |
| Ruff format | 88 个 Python 文件满足统一格式，check 通过 |
| Ruff lint | 通过 |
| backend pytest | 229 passed；仅保留已知 Starlette TestClient/httpx deprecation warning |
| `core_v2` | 50/50 passed；schema/citation/refusal 1.0；不代表真实视觉质量 |
| 可复现快照 | passed，SHA-256 `85691d5838c57b3ce6acd1a6dd3eaf171befb1b8d67f0218bf8f4e1cda4a5394` |
| Day 26 benchmark contract | 3 个 scope、5 个 failure case，范围分离通过 |
| iOS 常规 Scheme | 22 passed / 4 skipped / 0 failed，`TEST SUCCEEDED` |
| Compose | development/mock/eval 三套 `config -q` 通过 |
| Info.plist | `plutil -lint` 通过 |
| Python 依赖 | `pip check` 无 broken requirement；`pip-audit` 无已知漏洞，本地包因不在 PyPI 跳过 |
| 发布/治理 | Day 20、Day 27、Day 28、候选源码、仓库一致性审计均通过 |

常规 iOS Scheme 的四条 skip 都有显式环境门禁：三条需要本地 FastAPI 的 Live Integration，一条需要只含公开合成媒体的 Candidate Demo；本轮没有把 skip 计为通过，也没有调用真实外部 Provider或读取私有图片。

## 保留边界

- Starlette 当前提示 TestClient/httpx deprecation warning，已由既有 `OPEN-009` 跟踪；当前锁定依赖仍兼容，不在本轮进行依赖迁移。
- `openai_compatible.py` 仍是较大的共享适配器；强行拆分会同时触及四类模型任务和历史复现，本轮只补安全边界，不做高风险结构迁移。
- 逐条数据删除、受控缩略图、训练型 embedding/真实 FAISS、异步进度、鉴权和多用户仍保持在开放问题或规划中，没有被实现。
