# MemoLens 项目问题日志

用于记录开发中已经实际发生并完成分析的问题。每个问题应关联 Issue、PR、commit、测试或 benchmark（如有），并在解决后补齐结果，避免只记录结论。

## 状态定义

- `调查中`：现象已确认，原因尚未确定。
- `方案评估`：原因基本确认，正在比较解决方案。
- `已解决`：最终方案已实施并验证。
- `已缓解`：风险已降低，但根因尚未完全消除。

## 条目模板

### ISSUE-YYYYMMDD-NNN：一句话问题标题

- **状态**：调查中 / 方案评估 / 已解决 / 已缓解
- **发现日期**：YYYY-MM-DD
- **影响范围**：功能、用户、数据或指标
- **用户遇到的问题**：从用户视角描述操作、预期结果和实际结果；附最小复现步骤。
- **原因是什么**：记录直接原因与根因；未知时写明假设和待验证证据。
- **解决方案有什么**：列出候选方案、优缺点、成本和风险。
- **最终用什么办法解决**：写明实际实施内容及关联 PR/commit。
- **为什么选择这个办法**：说明与其他方案相比的取舍依据。
- **验证结果**：测试、日志或 benchmark 结果，以及是否达到验收标准。
- **防止复发**：新增的自动化测试、监控、文档或约束。
- **关联项**：Issue / PR / commit / 日志 / 截图链接。

---

## 已记录问题

### ISSUE-20260716-023：post-release 全仓审查发现文档漂移与多处鲁棒性缺口

- **状态**：已解决
- **发现日期**：2026-07-16
- **影响范围**：开发入口、API/设置文档、Asset 上传、Event 持久化、QA 缓存、Provider 解析、iOS 请求安全和统一错误合同。
- **用户遇到的问题**：从仓库根目录按 `backend/README.md` 启动会依赖未说明的工作目录；文档导航遗漏 Day 22/23，Event/Diary/migration/第 4 周状态与当前代码不一致。代码审查同时确认：相同 hash 的并发上传可能因 SQLite unique race 返回 500；一批模型 Event 逐条提交会留下部分结果；损坏 cache 会重复制造异常；空白 ID/问题可穿过长度校验；Provider 的 2xx 非 JSON 和带 query/fragment 的 Base URL 缺少明确拒绝；未预期异常可能破坏客户端 error envelope。
- **原因是什么**：Day 1～28 以逐日交付推进，历史文档和当前入口没有自动一致性门禁；Asset 去重采用“先查再插”的非原子流程；Event Service 没有整批事务 API；输入和 Provider 校验只覆盖结构/长度，未统一做 trim 和响应顶层类型检查。
- **解决方案有什么**：只修正文档；在服务层逐点 catch；或把可确定的不变量下沉到 schema/Database/Provider 边界，并用仓库审计和 CI 防止文档再次漂移。
- **最终用什么办法解决**：新增代码库开发指南和 `check_repository_consistency.py`；修正文档导航、启动命令、v7/四风格/migration v1-v6/Week 4/tag 祖先口径；统一 Ruff format 门禁。Database 增加显式 rollback、并发 hash winner 返回和批量 Event 事务，损坏 cache 自动删除；请求 ID/文本统一 trim/去重；Provider 严格要求 JSON object 和 list catalog；后端补充内部 500 envelope；iOS Base URL 拒绝 query/fragment，multipart 文件名转义换行/引号。
- **为什么选择这个办法**：这些规则都可由程序确定，不创造视觉事实、不放宽引用，也不增加产品能力；下沉到边界比在单一路由补丁更容易复用和测试。
- **验证结果**：229 项后端 pytest 通过；Ruff format/lint 通过；50/50 `core_v2`、稳定快照与范围分离 benchmark 通过；iOS 常规 Scheme 22 passed / 4 skipped / 0 failed；Compose 三套配置、Info.plist、pip check、pip-audit、Day 20/27/28、候选源码和仓库一致性审计通过。`pip-audit` 只跳过未发布到 PyPI 的本地 `memolens-backend` 包。
- **防止复发**：Mock CI 新增 format 和 repository consistency 门禁；回归覆盖并发去重竞争、整批 rollback、损坏 cache、自愈错误合同、空白输入、Provider 非 JSON/catalog、Base URL 与 multipart header。
- **关联项**：`docs/development/codebase-guide.md`、`docs/reports/codebase-maintenance-2026-07-16.md`、`scripts/check_repository_consistency.py`、`backend/app/db.py`、`backend/app/services/media.py`、`backend/app/services/events.py`、`backend/app/main.py`、`ios/MemoLens/MemoLens/APIClient.swift`。

### ISSUE-20260716-021：兼容 Provider 省略 Diary 可选字段导致详细日记被整体拒绝

- **状态**：已解决
- **发现日期**：2026-07-16
- **影响范围**：外部 OpenAI-compatible Provider 的 Diary 生成；用户补充长度或分段要求时的可用性。
- **用户遇到的问题**：已上传多张图片并提交日记请求后，客户端显示“模型返回了无效的结构化结果”；去掉字数要求仍会失败。
- **原因是什么**：Diary 解析器要求响应同时包含 `title`、`paragraphs`、`conflicts`。部分兼容接口会返回有正文和引用、但省略 `title` 或空 `conflicts` 的 JSON，因此被严格 schema 拒绝。
- **最终用什么办法解决**：新增不记录模型原文的 Diary 解析诊断；仅将缺失 `title` 默认成 `null`、缺失 `conflicts` 默认成 `[]`，并保留正文和 `event_refs` 的严格校验。增加 `detailed` 风格，目标为约 250–450 个汉字、2–4 段，证据不足时允许更短而不编造。
- **为什么选择这个办法**：两个默认值不创建视觉事实或证据引用；为段落或引用兜底会破坏可追溯性。详细长度是写作目标而非幻觉配额。
- **验证结果**：Provider 单测覆盖省略可选字段成功、结构失败的脱敏诊断，以及 detailed Prompt/API 合同；不读取或重放用户图片。
- **防止复发**：日志只记录错误位置、类型、长度、finish reason 和 token 元数据；新增 Diary style 时须同时更新 API、持久化约束、iOS Picker 与 Prompt 合同。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/app/prompts/diary_detailed_v1.py`、`backend/tests/test_diaries.py`。

### ISSUE-20260716-022：兼容 Provider 使用零基 Diary Event 引用导致日记生成失败

- **状态**：已解决
- **发现日期**：2026-07-16
- **影响范围**：真实 Provider 的 Diary 文本写作；客户端此前将该错误泛化显示为“无效的素材引用”。
- **用户遇到的问题**：图片问答成功，但日记生成返回 502 `invalid_model_citation`。
- **原因是什么**：Diary 合同要求 `event_refs` 从 1 开始；部分兼容响应会把多张 `source_ids` 图片的序号写入唯一 Event 的 `event_refs`，例如 `[0]` 或 `[1,2,3,4]`。这不代表模型有权引用其他素材，但会被原有严格范围校验拒绝。
- **最终用什么办法解决**：新增版本化 Prompt，明确多张 `source_ids` 图片仍可能属于一个 Event，单 Event 时必须引用 `[1]`。仅当所有引用都落在 `0..N-1` 且至少包含 `0` 时，确定性映射为 `1..N`；单 Event 的其他整数图片序号也可无歧义地折叠为 `[1]`。多 Event 的越界、混合或遗漏引用保持拒绝。修复回合额外收到仅含字段路径与错误类型的反馈；通用错误文案改为“无效的证据引用”，避免将 Diary Event 编号误称为素材 ID。
- **为什么选择这个办法**：零基/一基和单 Event 的唯一目标均可验证，不会新建事实或证据关联；对多 Event 的含糊编号做猜测则会破坏证据边界。
- **验证结果**：新增单测确认 `event_refs:[0]` 与单 Event 的 `event_refs:[1,2,3,4]` 都在一次调用内映射为 `[1]`；遗漏 Event 的修复回合收到脱敏 `missing_event_ref` 元数据。
- **防止复发**：Diary 引用兼容规则必须同时验证完整覆盖、范围和不记录模型原文的诊断。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/tests/test_diaries.py`。

### ISSUE-20260716-020：Candidate Simulator 遗留媒体破坏多图 Diary UI 验收

- **状态**：已解决
- **发现日期**：2026-07-16
- **影响范围**：Day 28 最终 iOS PhotosPicker → Diary 演示和可重复 UI 回归。
- **用户遇到的问题**：旧 Candidate Simulator 运行公开合成 UI 测试时，QA 可完成但 Diary 阶段没有出现可编辑日记；`.xcresult` 为 1 个失败。
- **原因是什么**：测试从系统 PhotosPicker 语义网格选择前三项；旧设备残留媒体与新导入卡片重叠，后端按 SHA-256 去重后 Diary 请求只拥有 2 个唯一 Asset，低于 3 个素材下限。
- **解决方案有什么**：擦除旧设备；放宽 Diary 最少素材数；或新建只含公开合成素材的隔离设备。
- **最终用什么办法解决**：新建 `MemoLens-Day28-Public` Simulator，只导入三张 manifest-backed 合成 JPEG，并用 `mock-day21-ui` 重启临时回环 Mock 后端后重跑同一 UI 测试。
- **为什么选择这个办法**：既不修改产品的 3–8 图合同，也不擦除已有设备；输入集合可复现且不包含私人相册媒体。
- **验证结果**：iPhone 17 Pro / iOS 26.5 的最终 `.xcresult` 为 1 passed / 0 failed / 0 skipped，覆盖 PhotosPicker、QA、Event、Timeline 和 Diary。
- **防止复发**：最终 UI 演示必须新建或先核对专用 Simulator，并只导入 manifest-backed 公开合成素材；不能假定旧设备媒体顺序或唯一性。
- **关联项**：`ios/README.md`、`docs/reports/week-4-day-28.md`、`docs/releases/v0.1.0.md`。

### ISSUE-20260716-019：发布候选缺少可执行的 Mock CI 与开源治理门禁

- **状态**：已解决
- **发现日期**：2026-07-16
- **影响范围**：公开复现、凭据/私有媒体防护、贡献评审和 Day 27 发布准备。
- **用户遇到的问题**：仓库已有本地源码候选审计、公开合成 fixture 与隐私文档，但没有远端 CI 固定执行这些边界，也没有 Issue/PR 模板、贡献说明、安全披露入口或许可证；贡献者难以知道哪些素材和部署路线可接受。
- **原因是什么**：前期工作聚焦主链路、评测和 MVP 候选，治理文件与 CI 没有随代码合同一并落库。
- **解决方案有什么**：仅补充 README 文字；引入会调用真实 Provider 的全量 CI；或建立公开合成、Mock-only 的最小 CI 与可自动检查的治理合同。
- **最终用什么办法解决**：新增 `.github/workflows/mock-ci.yml`、Issue/PR 模板、`CONTRIBUTING.md`、`SECURITY.md`、MIT `LICENSE` 和 `scripts/check_day27_governance.py`。CI 只运行 Ruff、pytest、`core_v2` Mock 合同、稳定快照、benchmark 输入检查与候选源码/治理审计；上游贡献仅写成本地提案，未发起外部动作。
- **为什么选择这个办法**：公开合成 Mock 门禁可在无 Key、无私有图片、无 Provider 网络下复现；治理脚本把“不得新增本地部署/不得泄露敏感数据”的口径从人工说明变为可验证约束。
- **验证结果**：Day 27 治理审计、候选源码审计、Ruff、pytest、`core_v2` Mock 集成、稳定快照与 Day 26 合同检查均在本地执行；GitHub Actions 配置使用同一组命令。
- **防止复发**：所有 PR 走 Mock CI 和模板检查；发布前持续运行 `check_mvp_candidate.py --require-git-head` 与 `check_day27_governance.py`；涉及外部 Provider、私有素材或部署范围的变更必须另行声明与批准。
- **关联项**：`.github/workflows/mock-ci.yml`、`CONTRIBUTING.md`、`SECURITY.md`、`LICENSE`、`scripts/check_day27_governance.py`、`docs/governance/upstream-pr-proposal.md`、`OPEN-015`。

### ISSUE-20260716-018：不同评测范围缺少统一但安全的 benchmark 汇总

- **状态**：已解决
- **发现日期**：2026-07-16
- **影响范围**：Day 26 benchmark 的可信度、简历/面试指标表述和后续回归判断。
- **用户遇到的问题**：已有 Mock 合同、公开合成外部调用和脱敏人工质量三类结果，但它们的输入、网络、模型和人工审核范围不同；直接并列成一个总分或单轴性能图会形成错误比较。
- **原因是什么**：此前结果按 Day 19/24/25 分别落盘，缺少校验来源指纹、范围语义和失败案例状态的统一构建器。
- **解决方案有什么**：手工复制数字；只保留 Mock；或建立读取安全产物、校验状态/SHA-256、明确 scope 的 benchmark 构建器。
- **最终用什么办法解决**：新增 `eval/build_day26_benchmark.py`，输出 JSONL 与 Markdown；固定三类范围、单模型不排名、成本/延迟边界和 5 个失败案例。构建器拒绝不完整输入，结果记录当前 Git revision 与所有源 SHA-256。
- **为什么选择这个办法**：可复现构建比手工表格更可审计；范围分离避免把合成合同、外部调用和历史人工质量误称为同一指标。
- **验证结果**：Day 26 单测验证 3 个 scope、5 个失败案例和无跨范围排名；Ruff、pytest 与 `--check-contract` 均通过。
- **防止复发**：后续 benchmark 必须通过同一构建器；新增模型或数据集前先声明独立 scope，不得覆盖或稀释已有结论。
- **关联项**：`eval/build_day26_benchmark.py`、`eval/results/day26_benchmark.jsonl`、`docs/benchmark.md`、`OPEN-013`、`OPEN-014`。

### ISSUE-20260716-017：Day 25 运行器的脚本同级导入不满足静态检查

- **状态**：已解决
- **发现日期**：2026-07-16
- **影响范围**：Day 25 独立运行器无法同时支持直接脚本执行与 pytest 动态加载。
- **用户遇到的问题**：运行器从 `eval/` 中复用冻结 fixture 与稳定快照工具时，直接脚本执行需要将同级目录加入导入路径；初始实现因此触发 Ruff `E402`。
- **原因是什么**：该脚本既不是安装包模块，也要被 `importlib` 动态加载，常规顶层 import 顺序无法同时满足两个入口。
- **解决方案有什么**：复制已有评测逻辑；只支持命令行；或在最小范围内显式加入 `eval/` 目录并为两个同级导入标注 `E402`。
- **最终用什么办法解决**：保留单一实现来源，在导入前只加入当前 `eval/` 目录，并对两条同级模块导入添加局部 `# noqa: E402`；其余文件仍遵守全局 Ruff 规则。
- **为什么选择这个办法**：避免复制 `core_v2` 合同或快照归一化逻辑，同时保持命令行与单元测试读取同一实现。
- **验证结果**：Day 25 的 2 项单测、全量 Ruff 与 200 项后端 pytest 均通过；正式五轮观察成功写入结果。
- **防止复发**：保留动态加载单测；后续 eval 脚本若需复用同级模块，必须使用相同的最小路径边界并只对必要导入豁免 E402。
- **关联项**：`eval/run_day25_mock_observation.py`、`backend/tests/test_day25_mock_observation.py`、`docs/reports/week-4-day-25.md`。

### ISSUE-20260716-016：受限执行网络无法访问已配置的外部 Provider

- **状态**：已解决
- **发现日期**：2026-07-16
- **影响范围**：Day 24 外部 Provider 基线的健康检查与公开合成卡片调用。
- **用户遇到的问题**：首次运行 Day 24 时，健康检查返回 `provider_unavailable`；结果为 0 个探针、0 次模型调用和 0 token，无法判断模型合同或延迟。
- **原因是什么**：受限执行网络不能到达已配置的外部 Provider；该结果发生在图片上传前，不是模型、凭据、卡片或应用代码故障。
- **解决方案有什么**：切换 Provider；启动本地模型替代；或保持同一 Provider，在允许外部网络的环境复测并分别记录路由边界。
- **最终用什么办法解决**：保持配置不变，在允许外部网络的环境重跑相同公开合成探针；健康检查与 3 个冷调用、1 个缓存复用均通过。
- **为什么选择这个办法**：符合 Day 24 的外部 Provider 路线，不把环境路由故障伪装成模型能力问题，也不引入本地部署。
- **验证结果**：成功运行冷调用 P50/P95 为 `1923.294/2051.523 ms`，累计 `1755/325` 输入/输出 token，结果只含安全元数据。
- **防止复发**：运行器先做 Provider 健康检查；失败时仅记录稳定错误码与 0 调用边界，结果报告区分受限网络与外部网络。
- **关联项**：`eval/run_day24_external_provider.py`、`eval/results/day24_external_provider_external_network.jsonl`、`docs/reports/week-4-day-24.md`。

### ISSUE-20260716-015：Day 24 运行器重复传入隔离数据库配置

- **状态**：已解决
- **发现日期**：2026-07-16
- **影响范围**：Day 24 首次执行在 Provider 健康检查前中止。
- **用户遇到的问题**：运行器尝试创建临时 SQLite 环境时抛出 `TypeError`，未能进入外部调用。
- **原因是什么**：从 Pydantic `Settings.model_dump()` 展开参数时已经包含 `data_dir` 与 `database_path`，随后又显式传入隔离路径，导致重复关键字参数。
- **解决方案有什么**：不使用隔离路径；在构造前手工删键；或在 `model_dump` 时显式排除这两个路径字段。
- **最终用什么办法解决**：`make_isolated_settings()` 使用 `model_dump(exclude={"data_dir", "database_path"})`，再注入临时数据目录和 SQLite 路径。
- **为什么选择这个办法**：其余 Provider、模型、提示词和成本设置保持不变，同时确保每次 Day 24 运行不会污染开发数据库。
- **验证结果**：新增隔离配置单测；Day 24 运行器单测 4 项通过，外部实际运行完成。
- **防止复发**：保留 `test_day24_isolates_database_without_duplicate_settings`；新增 Settings 字段时通过 `model_dump` 的显式排除保持隔离构造可审计。
- **关联项**：`eval/run_day24_external_provider.py`、`backend/tests/test_day24_external_provider.py`。

### ISSUE-20260716-014：公开候选的干净检出仍要求私有评测图片

- **状态**：已解决
- **发现日期**：2026-07-16
- **影响范围**：首次 Git baseline 的公开可复现性和发布前 pytest 门禁。
- **用户遇到的问题**：从公开 Git worktree 运行后端 pytest 时，4 个测试要求 `pictures/` 下的 27 张私有评测图片存在；这些图片本应被 `.gitignore` 排除，导致公开候选无法独立通过。
- **原因是什么**：测试把私有真实评测运行的“素材存在”前置条件和公开候选应验证的“manifest 结构/路径边界”混在同一门禁中。
- **解决方案有什么**：把私有图片提交进仓库；在公开候选中无条件跳过全部真实评测测试；或只在私有图片缺失时，对相关存在性断言显式 skip。
- **最终用什么办法解决**：保留 manifest、路径约束和计划结构校验；仅当 `pictures/` 缺失时，4 个依赖真实私有素材的断言以固定原因显式 skip。私有本地评测环境仍会执行这些断言。
- **为什么选择这个办法**：不重新分发未授权素材，也不会把私有真实评测伪装成公开自动化；公开代码仍能验证可运行的 Mock 合同和私有资产边界。
- **验证结果**：含私有素材的开发工作区后端 pytest 全量通过；独立 clean worktree 为 `188 passed / 4 skipped`，Ruff 通过，Day 19 的 22/22 自动项通过。
- **防止复发**：`docs/releases/v0.1.0-mvp-checklist.md` 将干净检出结果与私有素材 skip 原因分开记录；后续新增私有素材测试必须使用同一显式边界。
- **关联项**：`c6bd32e`、`backend/tests/test_asset_manifest.py`、`backend/tests/test_real_eval_plan.py`、`docs/releases/v0.1.0-mvp-checklist.md`。

### ISSUE-20260715-013：PhotosPicker UI test 误选宿主 SwiftUI Cell

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：Day 21 系统 PhotosPicker 候选烟测与主流程录屏。
- **用户遇到的问题**：`MemoLensCandidateDemo` 已打开系统 PhotosPicker，但选择第一张合成图时失败：`Failed to not hittable: Cell, {{16.0, 168.0}, {370.0, 40.3}}`。
- **原因是什么**：测试使用 `app.collectionViews.cells` 查询照片；跨进程 sheet 的 accessibility tree 同时暴露宿主 SwiftUI Form，索引 0 实际是背后“图片”分组 Cell，而不是照片缩略图。iOS 26 PhotosPicker 把网格项暴露为 identifier `PXGGridLayout-Info` 的 Image，完成按钮为本地化的 `完成`。
- **解决方案有什么**：按坐标点击；按日期 label 查询；或使用 PhotosPicker 稳定语义 identifier。坐标和日期都依赖设备/语言/媒体元数据，不适合作为可复现门禁。
- **最终用什么办法解决**：从失败 `.xcresult` 导出纯文本 accessibility hierarchy，不读取图片或视频帧；将选择器收窄为 `app.images.matching(identifier: "PXGGridLayout-Info")`，完成按钮兼容 `Done/完成/Add/添加`。iOS 26 仍会将该 Image 标记为不可点击，因此用其运行时 frame 的中心点在当前 application 内点击，而非依赖固定坐标；结果区在验证 Event 后滚动到惰性 `List` 的可编辑日记。新增独立 `MemoLensCandidateDemo` Scheme，常规测试默认显式 skip。
- **为什么选择这个办法**：系统控件 identifier 仍是唯一稳定的语义定位；由该元素实时 frame 推导点击点避免依赖屏幕常量、照片日期或私人媒体标签，同时让测试覆盖真实跨进程 UI。
- **验证结果**：隔离 Simulator 只导入 3 张公开合成 JPEG 后，`MemoLensCandidateDemo` 实际 1 passed / 0 skipped / 0 failed（35.332 秒）；覆盖单图 QA 与三图 Diary。同步录制的主流程候选视频只核验大小和 SHA-256，未读取视频帧。
- **防止复发**：Candidate test 必须在仅含公开合成图的隔离 Simulator 上实际通过，并以 xcresult 的测试状态而不是 `xcodebuild` 编译退出码作为验收依据；继续保留网格 frame、可编辑日记和模型标识断言。
- **关联项**：`MemoLensUITests.swift`、`MemoLensCandidateDemo.xcscheme`、`docs/reports/week-3-day-21.md`。

### ISSUE-20260715-012：私有评测图片和真实重试产物处于首次 Git 候选范围

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：Day 21 首次 Git baseline、候选标签隐私和开源复现边界。
- **用户遇到的问题**：仓库没有历史，所有文件均为 untracked；若直接执行 `git add -A`，`pictures/` 中的私有/未授权图片和多份真实 Provider 重试 JSONL 会进入首个 commit。
- **原因是什么**：此前 `.gitignore` 已保护 `.env`、数据库和 private review，但真实图片目录与 raw retry artifact 仍用于本地评测，没有建立首次发布 allowlist。
- **解决方案有什么**：直接提交后再删除；迁移到新仓库手工挑选；或先收紧 ignore，再对所有未忽略候选做大小、二进制、Key 和个人路径审计。
- **最终用什么办法解决**：忽略整个 `pictures/` 和 `eval/results/real_core*.jsonl`，只反向保留 Day 19 所需、已确认只含合同状态与延迟的 v7 checkpoint；新增 `scripts/check_mvp_candidate.py` 和 3 项 Day 21 测试，并把内部录屏、xcresult 纳入本地 artifact 边界。
- **为什么选择这个办法**：私有数据从版本控制入口处默认拒绝，比依赖每次人工选择更稳；同时保留公开合成素材、脱敏人工汇总和可复现延迟证据。
- **验证结果**：候选审计无未分类二进制、无超过 5 MiB 文件、无疑似 Key/Bearer/private key、无个人绝对路径；私有图片、review 和 raw retry 路径全部命中 ignore，Day 19 eval 仍可重跑。
- **防止复发**：首次 commit 和后续 tag 前运行 `scripts/check_mvp_candidate.py`；存在 HEAD 后必须增加 `--require-git-head`，clean checkout 复验后才能打 tag。
- **关联项**：`.gitignore`、`scripts/check_mvp_candidate.py`、`docs/releases/v0.1.0-mvp-checklist.md`、`OPEN-011`。

### ISSUE-20260715-011：核心评测缺少 revision、缓存和 token 运行证据

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：Day 19 可复现性、性能/成本解释和失败案例审计。
- **用户遇到的问题**：原 `core_v1_mock.jsonl` 只有模型名、case 延迟和三个自动比率，没有 fixture/source 指纹、Prompt/采样参数、缓存命中或 token；三个人工入口为空时，读者也需要跨多个文件才能找到当前真实质量边界。
- **原因是什么**：Day 14 优先建立 fixture 和隐私安全的最小基线，Mock runner 按 case 使用独立数据库后直接销毁，没有汇总 `model_calls`；真实人工审核为了隐私独立聚合，没有 Day 19 统一运行合同。
- **解决方案有什么**：重新运行私有真实图片；把人工指标硬写进 Mock summary；或建立一个只读取公开脱敏 aggregate 的 Day 19 orchestrator，并保留不同 scope。
- **最终用什么办法解决**：每个 Mock case 在临时数据库销毁前读取 usage；`QA-001` 增加同请求缓存探针；新增 Day 19 runner，固定 fixture/source SHA-256、模型、Prompt 和采样边界，合并公开 v7 aggregate 与历史脱敏延迟，并输出两类 failure mode。
- **为什么选择这个办法**：当前运行完全可复现且不触发私有图片/网络；Mock 合同、历史真实性能和人工语义质量保持分层，避免把零 token 或毫秒延迟包装成真实 Provider 能力。
- **验证结果**：25 条 fixture 运行成功，22/22 自动项通过；15 次调用中缓存命中 1 次；第二次独立重跑的 source/fixture 指纹、质量指标和 usage 一致。新增 Day 19 runner/JSONL 自动化测试通过。
- **防止复发**：保留 fixture 数量/唯一性、缓存命中、公开 aggregate 完整性、源码指纹、JSONL 原子写入和 failure-mode 测试；每次发布评测都必须输出 scope boundary。
- **关联项**：`eval/run_core_eval.py`、`eval/run_day19_eval.py`、`eval/results/day19_core_v1.jsonl`、`backend/tests/test_core_eval.py`、`backend/tests/test_day19_eval.py`。

### ISSUE-20260715-010：最小记忆页没有可用的历史 Event 浏览合同

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：Day 18 iOS 记忆页日期列表、空索引时的历史浏览和来源跳转。
- **用户遇到的问题**：后端已有关键词/向量搜索，但搜索请求要求非空 query；iOS 无法在用户输入关键词前展示历史日期列表，只能保留 Mock 条目或伪造通配查询。
- **原因是什么**：Day 12 以检索质量为目标，只实现了 search/rebuild；当时没有客户端浏览用例，业务层缺少一个直接读取 Event 事实源的有界列表接口。
- **解决方案有什么**：客户端发送固定关键词；放宽搜索为通配符；缓存本次会话 Event；或增加只读、有数量上限的 Event 浏览 API。
- **最终用什么办法解决**：新增 `GET /api/v1/memory/events`，从 SQLite Event 事实源按业务时间或创建时间倒序返回最近 100 条，并保留 source IDs；iOS 按日期分组，搜索仍走原混合检索合同。
- **为什么选择这个办法**：浏览和检索语义分离，不依赖派生索引是否已建立，也不制造会污染排序指标的假 query；100 条上限控制响应规模。
- **验证结果**：后端新增排序与来源回归；Day 18 Unit test 覆盖浏览/重建/搜索状态，Live Integration 从 3 张合成图生成 Event 后成功浏览、搜索并读取来源 Asset。
- **防止复发**：保留 `test_memory_events_browse_returns_latest_first_with_sources` 和 Day 18 live test；未来分页扩展不得移除时间排序与来源合同。
- **关联项**：`backend/app/main.py`、`backend/tests/test_memory_search.py`、`Day18View.swift`、`docs/reports/week-3-day-18.md`。

### ISSUE-20260715-009：iOS 图片规范化与后端 EXIF 解析共同丢失拍摄时间

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：Day 17 素材时间线、Event sequence edge、Diary 顺序表达和图片隐私。
- **用户遇到的问题**：8 图 Live Integration 能完成上传、Event、Diary 和保存，但所有 `AssetResponse.captured_at` 都为空，Timeline 只能显示 `unknown`，无法兑现素材时间线。
- **原因是什么**：UIImage 重绘并导出 JPEG 会移除原图 EXIF；随后即使 iOS 用 ImageIO 保留标准 `DateTimeOriginal`，它位于 nested EXIF IFD，后端 `_captured_at` 仍只查询顶层 36867/306。
- **解决方案有什么**：停止客户端规范化；给 `/assets` 增加单独的 captured_at 字段；复制全部元数据；或只保留拍摄时间并让后端兼容标准 nested IFD。
- **最终用什么办法解决**：客户端继续规范化尺寸和格式，但只复制 EXIF/TIFF 拍摄时间字段，明确丢弃 GPS；后端增加 `ExifTags.IFD.Exif` 的 36867/36868 读取。
- **为什么选择这个办法**：继续兼容 HEIC/大图和后端 JPEG 合同，同时保留时间证据，不把精确位置等不必要隐私复制到服务端。
- **验证结果**：iOS Unit test 确认 DateTimeOriginal 保留且 GPS 不存在；后端 nested EXIF API 回归通过；最终 8 图 Live Integration 的 8 个 Asset 均有 capturedAt，Timeline 为 `asset_exif`，完整生成与 PATCH 保存通过。
- **防止复发**：保留客户端元数据白名单测试、后端标准 nested IFD 测试和 Day 17 Live Integration 的 capturedAt/timeStatus 断言。
- **关联项**：`PhotoSelection.swift`、`backend/app/services/media.py`、`DiaryViewModelTests.swift`、`docs/reports/week-3-day-17.md`。

### ISSUE-20260715-008：xcodebuild 成功退出但 live integration 实际被跳过

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：Day 16 iOS multipart 上传与 `/qa` 真实本地联调证据。
- **用户遇到的问题**：首次用 shell 环境变量启用 live test 时，`xcodebuild` 返回 0，看似验收通过，但 `.xcresult` 显示 0 passed / 1 skipped，FastAPI 也没有收到请求。
- **原因是什么**：`xcodebuild` 进程的临时 shell 环境没有自动成为 Simulator 中 XCTest runner 的 TestAction 环境；只看命令退出码会把“全部选中测试被跳过”误判为成功。
- **解决方案有什么**：让常规 Scheme 永久依赖本地服务；在代码中移除 skip；或建立独立 live-integration Scheme，显式注入仅本地回环的测试环境。
- **最终用什么办法解决**：保留常规 `MemoLens` Scheme 的离线可重复性，新增共享 `MemoLensLiveIntegration` Scheme，TestAction 使用自己的环境变量并只运行显式 live test。
- **为什么选择这个办法**：CI/日常测试不应依赖常驻服务，但真实传输证据也不能用 URLProtocol Mock 替代；独立 Scheme 把两类合同明确分开。
- **验证结果**：最终 `.xcresult` 为 1 passed / 0 skipped；FastAPI 日志记录 2 次 `POST /api/v1/assets` 201 和 2 次 `POST /api/v1/qa` 200，分别覆盖单图与多图。
- **防止复发**：验收报告同时记录 passed/skipped 数量和服务器 access log；`ios/README.md` 固化 live Scheme 复现命令。
- **关联项**：`MemoLensLiveIntegration.xcscheme`、`APIClientTests.swift`、`docs/reports/week-3-day-16.md`。

### ISSUE-20260715-007：Day 1～15 基线存在暴露面、资源耗尽和跨层时间错误

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：本地 API 隐私、图片上传稳定性、Event/Memory 时间过滤、SQLite 并发、iOS 联调和依赖供应链。
- **用户遇到的问题**：进入 Day 16 前整理已完成工作时，发现 Compose 将无认证 API 发布到所有网卡；超大像素图片可在限制前完整解码；混合 aware/naive 时间会抛出 500；iOS 设置页地址未参与启动配置；测试工具链存在已知漏洞。
- **原因是什么**：此前验收主要覆盖主链路功能与模型 grounding，没有建立统一的安全/资源/跨平台时间审计门；Docker 与 iOS 配置也分别通过局部测试，缺少端到端边界复核。
- **解决方案有什么**：增加认证并开放 LAN；或维持本地 MVP 边界并限制回环，同时补资源上限、稳定错误合同、时区规范、并发参数、Provider 二次校验和依赖审计。
- **最终用什么办法解决**：开发端口限制到 `127.0.0.1`；上传在解码前检查像素并清理失败文件；EXIF 保存 IANA 时区偏移；混合时间返回 422；SQLite 启用 WAL/busy timeout；iOS 增加 local networking 和 URL 安全校验；升级 pip/pytest 并加入 pip-audit；评测路径限制和结果原子写入同步补齐。
- **为什么选择这个办法**：符合单用户本地 MVP 的既定范围，能够在不虚构公网安全能力的前提下消除 Day 16 的确定性阻塞；每项修复都有自动化或真实工具链证据。
- **验证结果**：181 项 pytest、Ruff、pip check、pip-audit、25 条 fixture 合同、Compose config、Docker build/health/non-root/loopback、7 个 iOS Unit tests 和 1 个 UI test 全部通过。
- **防止复发**：新增 hardening、上传、时间、Provider、Compose、eval 和 iOS 回归；详细审计矩阵见 `docs/reports/pre-week3-audit-2026-07-15.md`。
- **关联项**：`backend/tests/test_hardening.py`、`backend/tests/test_api.py`、`docker-compose.yml`、`ios/MemoLens`、审计报告。

### ISSUE-20260715-006：自动生成 Info.plist 丢失 API Base URL 导致 iOS 测试宿主崩溃

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：Day 15 App 启动、Unit/UI Test host、环境配置。
- **用户遇到的问题**：Swift 编译成功，但测试 runner 在建立连接前崩溃，所有测试无法执行。
- **原因是什么**：工程使用 `GENERATE_INFOPLIST_FILE=YES` 时，自定义 `MEMOLENS_API_BASE_URL` 没有进入最终 Info.plist；`AppEnvironment.current()` 按设计对缺失配置 fail-fast。
- **解决方案有什么**：在代码中增加 localhost fallback；运行时允许空配置；或使用显式 Info.plist 并继续由 build setting 注入不同环境地址。
- **最终用什么办法解决**：使用显式 `MemoLens/Info.plist`，其中只引用 `$(MEMOLENS_API_BASE_URL)`；Debug/Release target 分别提供构建设置，业务 View 和 APIClient 不保存环境常量。
- **为什么选择这个办法**：既保留缺失配置早失败，又允许未来用 xcconfig/CI 覆盖不同服务地址，不把本地 URL 混入业务逻辑。
- **验证结果**：修复后 iPhone 17 Pro / iOS 26.5 上 7/7 Unit/UI tests 通过；App 经 `simctl install/launch` 成功启动。
- **防止复发**：保留 `AppEnvironment` fail-fast；Day 15 报告记录最终 Info.plist 结构，后续环境拆分必须运行模拟器测试。
- **关联项**：`ios/MemoLens/MemoLens/Info.plist`、`AppEnvironment.swift`、`docs/reports/week-3-day-15.md`。

### ISSUE-20260715-005：本机缺少完整 Xcode，第三周模拟器入口不可用

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：Day 15 SwiftUI 工程启动、iOS Simulator、后续 UI 与网络 Mock 测试。
- **用户遇到的问题**：第二周出口已通过，但执行 `xcodebuild -version` 提示 active developer directory 只是 Command Line Tools；`xcrun simctl` 不存在，无法满足 Day 15“模拟器可启动”的验收。
- **原因是什么**：`xcode-select -p` 当前为 `/Library/Developer/CommandLineTools`，`/Applications` 下没有可选择的 Xcode 应用。Swift CLI 可用不等于 iOS SDK 和 Simulator 可用。
- **解决方案有什么**：安装完整 Xcode 后切换 developer directory 并完成 first-launch；仅用 Swift Package 可以提前实现纯 DTO，但不能替代 iOS UI 和模拟器验收。
- **最终用什么办法解决**：安装 Xcode 26.6、选择 `/Applications/Xcode.app/Contents/Developer` 并安装 iOS 26.5 Simulator；项目保留 `scripts/check_week3_prereqs.py` 作为可重复入口门禁。
- **为什么选择这个办法**：第三周出口明确要求 iPhone/模拟器主流程，伪造 Xcode 工程文件或只跑 macOS Swift CLI 都不能证明该能力。
- **验证结果**：门禁返回 `ready_for_week3=true`；iPhone 17 Pro / iOS 26.5 上 App 构建、7 项测试、安装和启动全部通过。
- **防止复发**：Day 15 开始和 Day 21 回归前都运行同一工具链检查，报告保留真实 SDK/Simulator 状态。
- **关联项**：`scripts/check_week3_prereqs.py`、`docs/reports/week-2-exit.md`、Day 15。

### ISSUE-20260715-004：Day 14 真实输出把主题聚合、推测动作和拒答矛盾传播到下游

- **状态**：已解决（顺序召回另列优化）
- **发现日期**：2026-07-15
- **影响范围**：Visual QA、Asset -> Event -> Diary/Memory Index -> Grounded Answer 证据链。
- **用户遇到的问题**：完整人工基线中，`EVT-004` 把四张仅物类相同的柑橘图合为一次经历；`EVT-002` 把菜单/饮品/舞台脑补为点餐、饮酒和享受演出；`ANS-003` 文字拒答但结构仍引用 Event；`ANS-001` 传播错误步骤顺序。
- **原因是什么**：原合同只校验 JSON、引用合法性和字段存在性，没有验证全输入 coverage、跨图 grouping 依据、activity 与 visible/uncertain 的一致性，也没有约束拒答语言和顺序 claim 的结构状态。
- **解决方案有什么**：只强化 Prompt；增加判别模型；扩展 Event schema；或先增加可审计的确定性安全门，并保留结构化 sequence evidence 为下一步。
- **最终用什么办法解决**：最终发布 `visual_qa_v4`、`event_extraction_v7`、`diary_*_v2`、`memory_answer_v2`。v7 在 v6 安全门之上增加结构化 `sequence_edges` 和严格证据准入；Diary v2 同时拒绝伪顺序与缺失顺序不确定性；Memory 服务层对主观状态、无关查询和程序性步骤分别增加确定性拒答、语义锚点和动作证据门槛。
- **为什么选择这个办法**：规则只删除或降级未经证据支持的语义，不创造图片事实或引用；版本化 Prompt 保留 v1～v5/v1 的历史复现能力。
- **验证结果**：完整 25-case 加隔离复测全部进入最终合同通过状态；人工 verdict 为 21 supported / 4 partially supported / 0 unsupported，49 条 claim 为 45 supported / 4 partial / 0 unsupported，25/25 citation 正确。公开结果为 `eval/results/manual_review_day14_v7_full.jsonl`。
- **防止复发**：当前 157 个测试覆盖计划状态、topic aggregation、source coverage、uncertain activity、sequence edge 引用/环/证据准入、8 图时间排序、Diary/Answer 顺序边界、主观拒答、查询锚点和程序性动作筛选；私有逐条审核继续由 Git 忽略目录隔离。
- **关联项**：`backend/app/prompts/event_extraction_v7.py`、`backend/app/prompts/diary_*_v2.py`、`backend/app/prompts/memory_answer_v2.py`、`backend/app/providers/openai_compatible.py`、`eval/results/manual_review_day14_v7_full.jsonl`、`OPEN-004/005/008`。

### ISSUE-20260715-001：更换 Wi-Fi 后 Docker Proxy 路径漂移导致真实评测不可用

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：Docker 镜像构建、隔离 eval 容器访问 MiniCPM Provider、Day 14 真实复测。
- **用户遇到的问题**：Docker Desktop 曾使用 manual proxy，换 Wi-Fi 后未同步调整。构建基础镜像时出现 `HTTP CONNECT unexpected EOF`；容器无 Proxy 时返回 `provider_unavailable`。后续确认 `lis_route_denied` 另由已退出 catalog 的模型 ID 造成，不再归因于 Proxy。
- **原因是什么**：已确认 Docker daemon 与旧 eval 容器曾使用旧网络 Proxy。切换 Docker Desktop 为 System Proxy、Containers Proxy same as host 后，macOS 的 `scutil --proxy` 仍为空，BuildKit 也没有收到可用 `HTTP_PROXY/HTTPS_PROXY`；因此换网后 GUI 配置不足以保证构建和容器继承新路径。
- **解决方案有什么**：只依赖 Desktop GUI；把具体 Proxy 写入 `.env`；或让 Compose 接受 shell 中的临时 build/runtime Proxy 变量，并保持默认 Mock/无代理路径可用。
- **最终用什么办法解决**：基础 Compose 增加 `MEMOLENS_BUILD_PROXY_URL` 到 BuildKit `HTTP_PROXY/HTTPS_PROXY` 的临时映射；eval override 增加 `MEMOLENS_EVAL_PROXY_URL` 的运行时映射。具体地址只在命令环境中提供，不写入仓库；PIP 镜像源也改为可配置。
- **为什么选择这个办法**：Proxy 地址会随 Wi-Fi 变化，不属于项目配置；显式临时注入既可复现，又避免把网络拓扑或潜在凭据持久化。
- **验证结果**：无显式 build proxy 时，容器内访问官方源和镜像源均超时；注入当前网络 Proxy 后，pip 与全部运行时依赖下载成功，`memolens-backend:latest` 完整构建。临时容器 `/health` 返回 200，以 UID 10001 运行，端口只绑定 `127.0.0.1`。
- **防止复发**：README 记录换网后的临时构建命令；Compose 测试检查 build/eval Proxy 接口但不保存具体地址；真实评测前继续执行 Provider health/route smoke test。
- **关联项**：`docker-compose.eval.yml`、`eval/results/real_core_v1_p1_fix_retry1.jsonl`、`eval/results/real_core_v1_p1_fix_direct_retry2.jsonl`。

### ISSUE-20260715-003：多 Event 抽取只绑定首项 alias 导致 Timeline/Search 误评

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：`EVT-003 -> TML-003/SRH-002` 评测依赖、真实 Search 语义断言。
- **用户遇到的问题**：`EVT-003` 正确输出咖啡、徒步、阅读、宠物四个 Event，但 runner 将 `unrelated` alias 固定绑定到第一项咖啡 Event；`TML-003` 实际只收到一个 Event，`SRH-002` 虽检索到徒步 Event 仍被错误判为目标缺失。
- **原因是什么**：runner 的 alias 数据结构假设每个 extract case 只产生一个 Event，并直接使用 `events[0].id`。
- **解决方案有什么**：按 activity 文本猜测；按输出位置绑定；或按 fixture asset 与 Event `source_ids` 的确定性关系绑定。
- **最终用什么办法解决**：fixture 新增 `event_aliases_by_asset`，runner 只按被引用 source asset 绑定多 Event alias；`TML-003` 显式依赖四个 alias，`SRH-002` 依赖 `unrelated_hiking`。
- **为什么选择这个办法**：source citation 是稳定证据，不依赖模型措辞、语言或输出顺序。
- **验证结果**：真实复测 `EVT-003` 输出 4 个独立 Event；`TML-003` 为 input=4/output=4/merge=0；`SRH-002` 将徒步 Event 排名第 1，自动语义断言通过。
- **防止复发**：新增多 Event source alias 单元测试，并校验 alias 只能引用 extract case 的输入素材。
- **关联项**：`eval/run_real_core_eval.py`、`eval/fixtures/real_core_v1.jsonl`、`eval/results/real_core_v1_minicpmo45_alias_retry6.jsonl`。

### ISSUE-20260715-002：Provider healthcheck 未发现配置模型已退出 catalog

- **状态**：已解决
- **发现日期**：2026-07-15
- **影响范围**：Provider 自检、真实评测模型选择、`lis_route_denied` 归因。
- **用户遇到的问题**：`POST /api/v1/providers/test` 返回 connection ok，但所有使用 `MiniCPM-V-4.6-Instruct` 的 chat 请求被 `lis_route_denied` 拒绝。
- **原因是什么**：旧 healthcheck 只检查 `/models` HTTP 200，没有验证配置的 model ID 是否存在。认证 catalog 实际只返回 `MiniCPM-o-4.5`。
- **解决方案有什么**：继续把首次 chat 失败当健康检查；在启动时强制请求 catalog；或让现有 healthcheck 校验 model ID 并返回稳定配置错误。
- **最终用什么办法解决**：healthcheck 解析认证后的 catalog，目标缺失时返回 `409 provider_model_unavailable` 且不可重试；本地 `.env` 模型更新为已验证的 `MiniCPM-o-4.5`，历史 V4.6 结果不改写。
- **为什么选择这个办法**：在上传图片和消耗生成调用前发现配置漂移，同时不暴露 API Key 或完整 catalog。
- **验证结果**：真实 catalog healthcheck 对 `MiniCPM-o-4.5` 通过；无私有数据 chat smoke test HTTP 200；随后两个真实批次 26/26 合同通过，其中 25 个唯一 core case 全部具备语义输出。
- **防止复发**：Provider healthcheck 单测覆盖目标存在与目标缺失；公开评测聚合写入 provider/model 元数据。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/app/errors.py`、`backend/tests/test_provider.py`、`eval/results/manual_review_minicpmo45_v1.jsonl`。

### ISSUE-20260714-002：真实 Search 只按 HTTP 200 被误计为语义通过

- **状态**：已解决
- **发现日期**：2026-07-14
- **影响范围**：Day 14 真实检索评测、公开通过率和失败归因。
- **用户遇到的问题**：`SRH-002` 查询“徒步 山地”返回 HTTP 200 但 `results=[]`。上游 `EVT-003` 合同失败，没有徒步 Event 可被索引；运行器仍将该 case 标记为 `contract_passed_manual_review_required`。
- **原因是什么**：真实运行器对 Search 只执行 `response.status_code == 200`，没有声明预期 result count、目标 Event/Asset 或上游依赖。HTTP 合同成功被错误等价为检索语义成功。
- **解决方案有什么**：只在报告中人工纠正；为 Search fixture 增加 expected target/source；或让 Search case 显式依赖 Event alias，并在上游失败时标为 `skipped_upstream_failure`。
- **最终用什么办法解决**：真实 fixture 为 `SRH-001/002` 声明 `requires_event_aliases`、最小结果数和目标 Event alias；runner 分离 HTTP contract 与 semantic assertions，并新增 `semantic_assertion_applicable/passed/failed` 汇总。上游 Event 缺失时直接标为 `skipped_upstream_failure`。
- **为什么选择这个办法**：保留 HTTP 成功事实，同时让语义目标和失败传播可机器验证；不通过改写历史结果隐藏旧缺口。
- **验证结果**：新增 Search 正负语义断言、Answer 拒答/引用、依赖传播测试。真实直连复测中 `EVT-001/003` 失败后，`SRH-001/002` 均为 `skipped_upstream_failure`，没有再发出误导性的 Search 通过结果；全量 pytest 与 Ruff 通过。
- **防止复发**：真实 Search fixture 必须声明预期目标或预期空结果；评测汇总分别报告 HTTP contract 和 semantic verdict。
- **关联项**：`eval/run_real_core_eval.py`、`eval/fixtures/real_core_v1.jsonl`、`eval/results/manual_review_v1.jsonl`。

### ISSUE-20260714-001：QA repair 指令泄漏被合法 schema 接受为回答

- **状态**：已解决
- **发现日期**：2026-07-14
- **影响范围**：真实 OCR/VQA 回答质量、用户可见输出和 Day 14 grounding 指标。
- **用户遇到的问题**：`OCR-002` 应回答日历计划及是否已发生，却返回“上一次输出未通过 schema 或引用校验……”的 repair 指令文本；响应仍具备合法 answer/confidence/citations/uncertainty 并返回 HTTP 200。
- **原因是什么**：repair 回合只验证 JSON schema、citation ID 和字段完整性，没有检测回答是否复述系统修复指令，也没有验证 answer 是否回应用户问题。citation evidence 正确不能证明 answer 本身有效。
- **解决方案有什么**：在 prompt 中加入禁止复述指令；对已知 repair 模板做确定性泄漏检测；增加 question-answer relevance 规则或判别步骤；泄漏时拒答而不是返回 200。
- **最终用什么办法解决**：repair prompt 明确禁止复述内部指令；Provider 在 schema/citation 校验后增加确定性 repair-leak 检测，命中时返回无效模型响应而不是 HTTP 200；QA Prompt 版本升级为 `visual_qa_v2`，通过缓存键自然隔离 `visual_qa_v1` 的历史坏响应。
- **为什么选择这个办法**：拒绝坏答案比猜测正确答案更符合 grounding 边界；版本化缓存保留历史审计且无需破坏性删除数据库记录。
- **验证结果**：新增合法 JSON、合法 citation 但 answer 复述 repair 模板的回归测试，确认第二次模型输出被拒绝；真实 `OCR-002` 在 `visual_qa_v2 / MiniCPM-o-4.5` 下返回正常日历回答且 `cached=false`，不再泄漏 repair 指令。回答仍把计划状态写成“尚未发生”，该 grounding 问题继续由 `OPEN-004` 跟踪。
- **防止复发**：新增包含 repair 模板泄漏的 Provider 单元测试；公开报告分离 schema pass 与 manual grounding。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/tests/test_provider.py`、`eval/results/manual_review_v1.jsonl`。

### ISSUE-20260713-001：QA 修复回合遗漏 confidence 导致合法证据回答整体失败

- **状态**：已解决
- **发现日期**：2026-07-13
- **影响范围**：Day 14 私有真实 VQA 评测；模型已经给出可校验引用时，`/api/v1/qa` 仍可能返回 `502 invalid_model_response`。
- **用户遇到的问题**：`VQA-002` 首次输出将 citation 元素写成非对象；一次自动修复后引用变为合法对象，却遗漏必填 `confidence`，因此整个请求仍失败，用户无法得到回答。
- **原因是什么**：MiniCPM-V 对多字段 JSON 合同的遵循不稳定。QA 路径此前既没有字段级的脱敏诊断，也没有像 Event 一样对不涉及视觉语义的缺失置信度采取保守兼容处理。
- **解决方案有什么**：放宽 citation schema；在本地从字符串猜测 evidence；为缺失字段统一填充；或仅为已验证的非事实字段提供窄默认值，同时继续严格校验证据结构。
- **最终用什么办法解决**：新增不记录模型原文的 QA 诊断（字段路径、错误类型、输出长度、finish reason、token 数）；修复 prompt 显式要求四个顶层字段；仅在 `confidence` 缺失时默认 `low`。citation 仍必须是含有效 asset_id 与 evidence 的对象，无法从字符串补造。
- **为什么选择这个办法**：`low` 表示模型未提供置信度，不新增任何视觉事实；而放宽或猜测 citation 会破坏 evidence 边界。该策略与 Event 对缺失数值 confidence 使用保守哨兵值一致。
- **验证结果**：新增 Provider 单元测试覆盖安全诊断、修复提示和“首次引用非法、修复回合仅缺 confidence”的真实形态；全量 105 项 pytest 与 Ruff 通过。重建 Docker 后，同一私有 `VQA-002` 复测结果 `real_core_v1_vqa002_retry3.jsonl` 为 1/1 HTTP 合同通过，仍需人工 grounding 审核。
- **防止复发**：真实评测支持 `--case-id` 隔离复现；所有结构兼容规则必须说明不会创建事实或引用，并附对应单元测试。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/tests/test_provider.py`、`eval/run_real_core_eval.py`、`eval/results/real_core_v1_vqa002_retry3.jsonl`。

### ISSUE-20260712-006：Memory answer 把数据库创建时间当成事件发生时间

- **状态**：已解决
- **发现日期**：2026-07-12
- **影响范围**：Day 13 真实历史记忆问答的时间准确性和 grounded answer 可信度。
- **用户遇到的问题**：询问“我在 2026-07-12 什么时候练习制作咖啡”时，模型回答时间范围为 `08:29:38Z–09:57:22`；但 Event 没有显式 start/end，真实素材 EXIF 回退范围为 `09:56:33–09:57:22`。`08:29:38Z` 实际是 Event 入库的 `created_at`。
- **原因是什么**：回答 Provider 将完整 `EventRecord` 发送给模型，其中包含业务证据之外的 `id/created_at/updated_at`。虽然 searchable text 已提供正确 EXIF 时间，模型仍把数据库创建时间误解为经历开始时间。
- **解决方案有什么**：只强化 Prompt；在回答后用规则替换时间；完全移除 Event JSON；或从模型上下文中删除存储元数据，同时保留事实字段和明确的事件/EXIF 时间。
- **最终用什么办法解决**：Provider 发送 Event 时排除 `id/created_at/updated_at`；`memory_answer_v1` 和 repair prompt 明确时间只能来自 Event `start_time/end_time` 或 searchable text 的“时间/结束时间”，不得使用数据库或 Diary 创建时间。真实 ID 继续由 `event_ref` 确定性映射。
- **为什么选择这个办法**：存储时间对回答用户经历没有证据价值，最安全的边界是根本不让模型看到；相比生成后字符串替换，它不会掩盖其他时间幻觉，也保留了合法 EXIF/事件时间。
- **验证结果**：Day 13 定向 11 项测试通过；payload 回归确认不包含 `created_at/updated_at` 或图片。真实容器重建后，咖啡问题正确回答 EXIF 时间 `2026-07-12 09:56:33`，只引用支持答案的综合 Event，并保留五个 Asset、四个 Diary/Paragraph 引用；延迟约 854 ms，未再出现数据库创建时间。
- **防止复发**：所有 RAG context DTO 必须区分业务证据和存储元数据；Day 14 增加时间来源正确率与 storage-metadata leakage 反例。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/app/prompts/memory_answer_v1.py`、`backend/tests/test_memory_answer.py`、`docs/features/memory-answer.md`。

### ISSUE-20260712-005：极简中文 Diary 返回英文 Event 原文

- **状态**：已解决
- **发现日期**：2026-07-12
- **影响范围**：Day 11 三种 Diary 风格的真实 MiniCPM 验收。
- **用户遇到的问题**：natural 风格真实生成成功后，将同一 Diary 重写为 `minimal`；响应结构、Event/Asset 引用和持久化均正确，但正文直接复制了英文 Event activity，没有满足极简中文要求。
- **原因是什么**：Provider 只校验 Diary JSON、短 `event_refs` 和输入 Event 覆盖率；错误语言仍是合法字符串，因此不会触发现有结构修复重试。上游 Event activity 为英文，MiniCPM 在极简写作时选择了直接复制。
- **解决方案有什么**：只强化 Prompt；接受混合语言；在 Service 硬编码翻译；或在 Provider 合同增加与 style 对应的语言校验，失败时复用一次有界修复。
- **最终用什么办法解决**：保留模型写作职责，在 Provider 增加输出语言合同：natural/minimal 段落必须包含中文，english 段落必须包含英文且不能包含中文；不满足时按既有 repair prompt 完整重写一次。三套 repair prompt 同时明确目标语言。
- **为什么选择这个办法**：语言属于可确定验证的风格属性，不需要本地创造正文语义；复用已有一次修复上限，既避免接受错误风格，也不引入无限重试。
- **验证结果**：新增“结构合法但语言错误”的 Provider 回归测试，确认首次英文 minimal 输出触发第二次调用，中文修复成功且 token usage 累计。真实容器重建后，minimal 重写返回中文正文、完整 Event/五个 Asset 引用和新 Diary `diary_bcce6e44c7764eceb49b8de0d20d6ab9`，延迟约 318 ms，真实回归通过。
- **防止复发**：所有新增 Diary style 必须声明可机器验证的语言边界；真实三风格验收同时检查 schema、引用和正文语言。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/app/prompts/diary_*_v1.py`、`backend/tests/test_diaries.py`、`docs/features/diary-generation.md`。

### ISSUE-20260712-004：小型 MLLM 直接生成复杂 Event JSON 不稳定

- **状态**：已解决
- **发现日期**：2026-07-12
- **影响范围**：真实 MiniCPM-V 多图 Event 正向召回、结构可靠性和 Day 9 验收。
- **用户遇到的问题**：五张清晰咖啡流程图在 v1～v4 中依次暴露字段缺失、错误类型、长 ID 引用和过度拒答；单图 QA 却能稳定识别咖啡设备和动作，说明瓶颈是“视觉理解 + 复杂领域 JSON”同时完成，而不是纯感知能力。
- **原因是什么**：MiniCPM-V 作为小型 MLLM，能完成视觉描述，但直接承担多图分组、事实/推测拆分、引用、置信度和完整 Event schema 时合同遵循不稳定；继续堆叠 prompt 和局部归一化无法根治耦合。
- **解决方案有什么**：继续发布更强 prompt；放宽 Event schema；完全放弃直接抽取；或保留快速直接路径，并在失败时降级为简单 Grounded VisualAnswer，再由确定性 Adapter 构造 Event。
- **最终用什么办法解决**：新增 `event_extraction_v5`。首次直接 Event 输出合法时立即返回；结构非法、引用非法或明确证据不足时，第二次使用独立简单合同提取 `answer/confidence/citations/uncertainty`，不再要求模型生成 Event。Adapter 将 citations 映射为真实 `source_ids`、evidence 转成 `visible_facts`、uncertainty 转成 `uncertain_claims`，并将 high/medium/low 固定映射为 0.9/0.6/0.3。整个业务请求最多两次模型调用。
- **为什么选择这个办法**：模型负责其擅长的视觉感知，Python/Pydantic 负责类型、引用和持久化；不在本地创造视觉事实，同时显著降低模型结构化负担。Grounded DTO 只存在于 Provider 内部，不改变 `Asset -> Event -> Diary` 领域模型。
- **验证结果**：新增 direct 主路径、非法 Event fallback、明确拒答 fallback、VisualAnswer 转 Event、usage 累计、未知引用和两次调用上限测试；全量 63 项 pytest 与 Ruff 通过。真实五图咖啡 v5 回归通过，`grounded_fallback` 返回并持久化 Event，解决了用户可见的 502/空结果阻塞。fallback grounding 质量作为独立 `OPEN-005` 继续跟踪。
- **防止复发**：API 返回 `extraction_strategy=direct_event|grounded_fallback`；模型调用记录累计两次 token；Day 14 分别评测直接路径成功率、fallback 成功率、引用正确率和无依据断言率。
- **关联项**：`backend/app/prompts/event_extraction_v5.py`、`backend/app/providers/openai_compatible.py`、`backend/app/providers/base.py`、`backend/app/services/events.py`、`backend/tests/test_event_extraction.py`。

### ISSUE-20260712-003：模型缩写长 Asset ID 导致合法 Event 引用失败

- **状态**：已解决
- **发现日期**：2026-07-12
- **影响范围**：真实五图 Event 的证据引用、持久化和 Day 9 正向验收。
- **用户遇到的问题**：v3 已将修复输出归一化为一个结构合法 Event，但模型没有逐字复制输入中的长随机 Asset ID，最终返回 502 `invalid_model_citation`。
- **原因是什么**：长且无语义的 Asset ID 不适合作为模型生成 token；模型倾向输出 `asset_1` 等短别名。原 Provider 只接受完全相等的真实 ID，无法区分可确定映射的序号别名与真正未知引用。
- **解决方案有什么**：继续强化长 ID 复制；接受任意未知引用；按图片内容猜来源；或在模型边界使用短 source ref，再确定性映射到领域 Asset ID。
- **最终用什么办法解决**：新增 `event_extraction_v4`。每张输入提供 `src_1...src_n`，模型在 `source_ids` 中只生成短引用；Provider 按请求顺序映射回真实 Asset ID，并兼容已观察到的 `asset_1/image_1/img_1/position_0` 等受限序号格式。映射后去重并恢复输入顺序。无法映射的引用只有在同一 Event 仍有合法来源时才会被移除；全部引用未知时仍失败，不猜测图片证据。
- **为什么选择这个办法**：模型只处理短、稳定 token，领域层仍保存真实 Asset ID；映射由输入顺序决定，可解释、可测试，不依赖图片语义猜测。
- **验证结果**：新增 v4 source-ref 合同、别名映射、顺序恢复、部分未知引用清理和全部未知引用拒绝测试；真实 v5 fallback 返回输入集合内完整 Asset ID，未再出现 `invalid_model_citation`。
- **防止复发**：Prompt 中显式展示 `src_1/src_2` 示例；Provider 日志只记录映射/丢弃数量，不记录模型全文；新增 Provider 时必须复用同一 source-ref 边界。
- **关联项**：`backend/app/prompts/event_extraction_v4.py`、`backend/app/providers/openai_compatible.py`、`backend/tests/test_event_extraction.py`、`docs/features/event-extraction.md`。

### ISSUE-20260712-002：清晰咖啡流程图片被模型过度判定为证据不足

- **状态**：已解决
- **发现日期**：2026-07-12
- **影响范围**：真实 MiniCPM-V Event 正向召回率、Day 9 验收和后续 Diary 可用性。
- **用户遇到的问题**：五张清晰展示咖啡设备操作、倒奶、打奶泡和拉花的图片通过 v2 结构校验，但模型返回 `events=[]`、`insufficient_evidence=true` 和“画面无法确认场景”。
- **原因是什么**：schema 只能验证拒答状态自洽，不能判断拒答理由是否与图片相符；模型把“无法确认多图属于同一事件”错误扩大为“无法描述任何场景”。同一输入此前曾生成三个 Event，也证明存在真实模型输出不稳定性。
- **解决方案有什么**：盲目重试；禁止所有拒答；在本地虚构 Event；要求用户提供文字提示；或在合法拒答后执行一次有边界的独立证据重检。
- **最终用什么办法解决**：新增 `event_extraction_v3`。首次输出结构合法且明确拒答时，追加一次证据重检；首次输出 schema 非法时，则把相同的逐图证据规则并入原有修复提示。两条路径都要求可辨认但无法合并时拆成多个 Event，只有所有图片都不可辨认时才能继续拒答。每个业务请求最多两次模型调用；独立重检非法时保留首次合法拒答，不把恢复失败升级为 502；两次 usage 正确累计。
- **为什么选择这个办法**：提高正向召回而不取消安全拒答，也不在本地猜测图片内容；版本升级保留 v2 真实结果的可复现性，固定一次重检限制延迟和成本。
- **验证结果**：新增重检与 v5 fallback 回归；真实五图 v5 最终返回 `insufficient_evidence=false` 和持久化 Event，用户可见的过度拒答阻塞已解决。
- **防止复发**：记录 `events_recovered/still_insufficient/invalid_fallback` 脱敏结果；Day 14 评测同时统计不当拒答率和无依据断言率。
- **关联项**：`backend/app/prompts/event_extraction_v3.py`、`backend/app/providers/openai_compatible.py`、`backend/tests/test_event_extraction.py`、`docs/features/event-extraction.md`。

### ISSUE-20260712-001：真实五图 Event 输出连续两次未通过结构化校验

- **状态**：已缓解
- **发现日期**：2026-07-12
- **影响范围**：官方 MiniCPM-V 五图 Event 正向抽取与 Day 9 真实 Provider 验收。
- **用户遇到的问题**：五张依次表示磨咖啡、萃取、两次打奶泡和拉花的素材上传成功，但 `/api/v1/events/extract` 在首次生成和一次自动修复后仍返回 502 `invalid_model_response`。
- **原因是什么**：新增脱敏诊断确认首次输出正常结束（`finish_reason=stop`，355 completion tokens），三个结构完整的 Event 仅缺少 `confidence`；通用修复随后把 `events` 写成字符串数组，触发 `model_type`。因此根因不是截断，而是 MiniCPM-V 对字段合同的两种不稳定遵循。
- **解决方案有什么**：盲目重试；放宽 Event schema；记录完整模型原文；或保留严格 schema，同时增加脱敏诊断、版本化精确提示和合理输出空间。
- **最终用什么办法解决**：保留脱敏诊断和版本化提示；Provider 对三类已确认且不需要猜测语义的偏差做窄归一化：缺失 confidence 使用保守哨兵值 `0.0`；字符串形式的列表字段包装为单元素列表；当同一输出至少存在一个完整合法 Event 时丢弃缺少核心字段的伪 Event 项。随后仍执行完整 Pydantic 与引用校验；所有项都非法时仍失败。修复提示会附带仅含字段路径/错误类型的具体校验结果。确认没有截断后，输出上限恢复为 800。完整模型文本、图片和 API Key 均不进入日志。
- **为什么选择这个办法**：不放宽未知结构、不猜测人物或事实，也不继续消耗第二次模型调用来补一个非证据字段；`0.0` 明确表示模型未提供置信度。错误驱动修复则提高其他 schema 偏差的可恢复性。
- **验证结果**：真实 v3 日志进一步捕获 `visible_facts` 字符串和不完整 Event sibling；新增对应窄归一化回归测试。v5 真实五图回归已通过 Grounded fallback 返回并持久化 Event；直接 Event 结构输出本身仍不稳定，因此该问题保留“已缓解”，用户主流程阻塞则由 v5 fallback 解决。
- **防止复发**：保留日志不包含模型原文的测试；Prompt 行为变更必须升级版本；真实失败先检查脱敏结构诊断，再决定是否调整 token 或 schema。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/app/prompts/event_extraction_v2.py`、`backend/tests/test_event_extraction.py`、`docs/features/event-extraction.md`。

### ISSUE-20260711-006：容器内模型返回包装文本导致结构化解析失败

- **状态**：已解决
- **发现日期**：2026-07-11
- **影响范围**：Docker 环境中的官方 MiniCPM-V 单图问答。
- **用户遇到的问题**：容器成功上传图片，但 `/api/v1/qa` 返回 `invalid_model_response`，即使系统已经进行一次结构化修复重试。
- **原因是什么**：解析器只接受纯 JSON；模型可能在合法 JSON 外增加 Markdown 代码块、`<think>` 分析或解释文字，导致 `json.loads` 对完整字符串失败。
- **解决方案有什么**：继续强化提示；删除所有非 JSON 文本；或使用 `JSONDecoder.raw_decode` 定位包含必需字段的 JSON 对象，再执行严格 Pydantic 和引用校验。
- **最终用什么办法解决**：增加安全 JSON 对象提取，只接受同时包含 `answer/confidence/citations` 的对象；提取后仍执行原有严格 schema 和素材引用检查。
- **为什么选择这个办法**：兼容常见模型包装格式，但不放宽业务字段和引用约束，也不会用正则猜测字段值。
- **验证结果**：新增纯 JSON、Markdown、`<think>` 和解释文字包装测试，24 项测试全部通过；重建 Docker 镜像后，官方 API 单图真实回归成功，结构化引用合法，延迟约 1596 ms。
- **防止复发**：保留三类包装格式参数化测试；若再次失败，先记录脱敏的响应形态再增加最小兼容规则。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/tests/test_provider.py`。

### ISSUE-20260711-005：结构化修复重试只记录最后一次 token

- **状态**：已解决
- **发现日期**：2026-07-11
- **影响范围**：usage、成本估算和模型调用分析。
- **用户遇到的问题**：模型第一次返回非法结构、第二次修复成功时，数据库只记录最后一次响应的 token，导致实际消耗被低估。
- **原因是什么**：Provider 在重试后覆盖了第一次响应对象，最终只从第二次响应读取 `usage`。
- **解决方案有什么**：每次请求单独写一条 `model_calls`；在 Provider 内累计两次 token；或引入 request/attempt 两级数据表。
- **最终用什么办法解决**：当前 MVP 在 Provider 内分别读取两次 usage，并将输入、输出 token 累加后作为一次业务调用写入数据库。
- **为什么选择这个办法**：改动小，能修复成本低估，同时保留“一个业务请求对应一条 model_calls”的简单数据模型；attempt 级明细留待需要更细观测时引入。
- **验证结果**：新增测试模拟首次 100/10、重试 150/20，最终断言累计为 250 输入、30 输出 token；全部 21 项测试通过。
- **防止复发**：保留重试 token 累加测试；新增任何模型重试路径时必须验证 usage 合计。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/tests/test_provider.py`。

### ISSUE-20260711-004：所有模型故障统一返回 502，客户端无法决定是否重试

- **状态**：已解决
- **发现日期**：2026-07-11
- **影响范围**：视觉问答失败体验、iOS 错误提示、重试策略和可观测性。
- **用户遇到的问题**：超时、断网、限流、鉴权失败和非法模型输出都只返回 `model provider request failed`，用户无法判断原因，客户端也无法选择正确处理方式。
- **原因是什么**：`QAService` 使用一个宽泛的 `except Exception`，统一抛出 HTTP 502，只在数据库记录 Python 异常类名。
- **解决方案有什么**：直接透传供应商错误；只区分超时和其他错误；或建立统一安全错误模型并细分常见供应商异常。
- **最终用什么办法解决**：新增 `AppError` 和集中映射函数，将异常转换为稳定的 HTTP 状态与 `code/message/retryable`；SQLite 记录对外稳定错误码。
- **为什么选择这个办法**：既能让客户端采取正确动作，又不会泄漏 API Key、供应商原始响应或 traceback；错误码也适合后续统计。
- **验证结果**：18 项测试通过，覆盖超时、连接失败、401、429、503、非法结构和非法引用；同时断言响应不包含 `secret` 或 traceback。
- **防止复发**：新增参数化故障注入测试；以后增加 Provider 必须复用统一错误映射合同。
- **关联项**：`backend/app/errors.py`、`backend/app/services/qa.py`、`backend/tests/test_api.py`。

### ISSUE-20260711-003：视觉问答把可见物体扩展为未经证实的场景判断

- **状态**：已缓解
- **发现日期**：2026-07-11
- **影响范围**：视觉问答事实可靠性、日记事件抽取和后续记忆入库。
- **用户遇到的问题**：模型正确看到背景中的键盘，但进一步回答“表明场景可能是在工作或学习环境中”；图片本身不能确认用户正在工作或学习。
- **原因是什么**：当前提示虽然要求只回答可确认事实，但 schema 没有强制拆分可见事实和推测；模型仍倾向根据常识补全场景语义。
- **解决方案有什么**：强化禁止推断的提示；在回答 schema 中拆分 `visible_facts` 与 `inferences`；对“可能、表明、看起来”等推测词做检测与重试；用反例评测衡量无依据断言率。
- **最终用什么办法解决**：Day 9 的 Event 抽取新增版本化提示词和结构化 `visible_facts/uncertain_claims`；Pydantic 要求事实非空、推测单独保存，并拒绝完全相同的陈述同时进入两个字段。证据不足时允许返回空 Event，而不是强行生成经历。
- **为什么选择这个办法**：保留有价值但不确定的信息，同时让下游 Diary 明确知道哪些内容不能作为事实陈述；相比删除所有推测，更适合个人记忆场景，也便于分别评测事实错误与推测质量。
- **验证结果**：Mock 3/8 图、字段分离、重叠拒绝、非法结构修复和证据不足测试通过。真实单图 QA 再次出现“另一个人在指导或协助”的无依据人物关系推断，同时返回 `confidence=high`、`uncertainty=null`；证明原 `/api/v1/qa` 的 VisualAnswer schema 仍不能可靠拆分事实和推测，因此继续保持“已缓解”。
- **防止复发**：保留字段重叠与证据不足测试；真实输出加入 Day 14 grounding 回归集，统计无依据断言率后再决定是否修改视觉问答 schema。
- **关联项**：`backend/app/domain.py`、`backend/app/prompts/event_extraction_v1.py`、`backend/tests/test_event_extraction.py`、`docs/features/event-extraction.md`。

### ISSUE-20260711-002：官方 MiniCPM-V API 引用结构不符合本地 schema

- **状态**：已解决
- **发现日期**：2026-07-11
- **影响范围**：官方免费 API 单图问答；用户收到 HTTP 502 `model provider request failed`。
- **用户遇到的问题**：图片上传成功，但调用 `/api/v1/qa` 时失败，无法看到模型已经生成的真实答案。
- **原因是什么**：官方模型返回了有效 JSON 和正确图片描述，但把 `citations` 生成为字符串数组；本地 schema 要求每项为含 `asset_id`、`evidence` 的对象。首次修复提示没有向模型展示错误输出和精确结构，第二次仍未通过。
- **解决方案有什么**：放宽 schema 接受字符串；在本地猜测解析字符串；或强化 schema 示例，并将错误输出放入一次修复对话中要求模型完整重写。
- **最终用什么办法解决**：保留严格 schema，强化系统提示的完整 JSON 示例；校验失败时附上原始输出，并明确要求 `citations` 对象数组后重试一次。
- **为什么选择这个办法**：字符串引用缺乏可靠结构，本地猜测拆分可能把错误素材作为证据；保留严格对象格式更利于引用校验和后续 UI 展示。
- **验证结果**：新增字符串引用失败后修复为对象引用的自动化回归测试；官方 API Swagger 真实回归成功，返回合法引用对象，延迟约 1506 ms。
- **防止复发**：保留 provider 合同测试；任何官方响应差异都必须转化为 fixture 或单元测试。
- **关联项**：`backend/app/providers/openai_compatible.py`、`backend/tests/test_provider.py`。

### ISSUE-20260711-001：图片格式声明与实际解码能力不一致

- **状态**：已解决
- **发现日期**：2026-07-11
- **影响范围**：素材上传；HEIC 用户会看到“支持”声明，但标准 Pillow 环境未必能够解码。
- **用户遇到的问题**：如果上传 iPhone 常见 HEIC 图片，接口可能返回损坏或不支持，而代码最初把 HEIC 列在允许格式中。
- **原因是什么**：实现只依赖 Pillow，没有安装并初始化 `pillow-heif`，却在格式白名单中提前声明 HEIC。
- **解决方案有什么**：引入 `pillow-heif`；调用系统转换工具；或第一周只承诺 JPEG/PNG/WebP，将 HEIC 纳入后续 iOS 联调。
- **最终用什么办法解决**：移除首周后端对 HEIC 的虚假声明，接口明确只接受 JPEG、PNG 和 WebP。
- **为什么选择这个办法**：当前目标是先保证可复现的图片问答闭环；引入新解码依赖但没有 HEIC fixture 和跨平台测试，会扩大未经验证的范围。
- **验证结果**：JPEG 上传、压缩、去重测试通过；损坏图片会稳定返回 HTTP 415。
- **防止复发**：以后新增媒体格式时必须同时提交 fixture、解码依赖和 API 测试。
- **关联项**：`backend/app/services/media.py`、`backend/tests/test_api.py`。
