# MemoLens 最终演示录制脚本

> Day 20 只确定脚本和素材边界；录制不把 Mock 输出包装成真实模型质量。建议成片 5～6 分钟。

## 录制前门禁

1. 只使用 `demo_assets/public/manifest.json` 中的 8 张合成卡片；画面中不出现 `.env`、终端环境变量、私人图片、个人路径或真实数据库内容。
2. 使用独立 Docker project 和端口：

   ```bash
   cp -n .env.example .env
   MEMOLENS_PORT=18020 docker compose -p memolens-demo \
     -f docker-compose.yml -f docker-compose.mock.yml up -d --build
   python3 scripts/verify_quickstart.py --base-url http://127.0.0.1:18020
   ```

3. 录制前运行 `scripts/check_day20_release.py`、后端 pytest/Ruff。终端只展示测试汇总，不展示 `.env` 内容。
4. 开场口播明确：演示用 Mock 验证产品链路；真实模型语义质量引用版本化 eval，不通过本次画面证明。

## 分镜与口播

### 0:00～0:35：问题和架构

画面：README 的主链路或架构文档。

口播：

> MemoLens 不是让模型直接看一堆照片写一段不可追溯的文字。中间引入 Event 事实层：Asset 提供证据身份，Event 区分可见事实和推测，Timeline 做确定性排序，Diary 每段保留 Event/Asset 引用，Memory Answer 也返回可回看的引用。

能力标签：**已实现**。

### 0:35～1:15：5 分钟无 Key 启动

画面：执行独立 Mock Compose 和 `verify_quickstart.py`，展示 `status=passed`、`provider=mock`、`usage_tokens=0`。

口播：

> 默认路径不需要 API Key、GPU或外部网络。Compose overlay 即使面对已有开发环境，也会强制使用 Mock 和空 Key；API 只绑定本机回环地址。

能力标签：**已实现；Mock 工程验收**。

### 1:15～2:10：Asset 与隐私

画面：公开合成卡片、manifest 的 SHA-256/EXIF 时间、上传后的 Asset 元数据。

口播：

> 演示素材全部由脚本重建，不来自用户相册。Asset 用原始字节 hash 去重，数据库不存图片二进制，但文件系统会同时保存原始和规范化 JPEG。iOS 会移除 GPS；直接后端上传的原始字节仍可能含 GPS，所以当前隐私文档明确限制了这条边界。

能力标签：**已实现；直接 API 原图清洗未实现**。

### 2:10～3:15：Event、Timeline、Diary

画面：Swagger 或 iOS 中展示 3～8 图流程、Event 来源、Timeline 时间状态、Diary 段落引用。

口播：

> Event 的 source_ids 必须来自输入 Asset，时间优先使用 Event 显式值，否则回退 EXIF。Diary Provider 只返回短引用，服务端再确定性映射到真实 Event 和 Asset，避免让模型编造数据库 ID。

能力标签：**schema、引用、持久化已实现；Mock 不执行视觉理解**。

### 3:15～4:15：Memory 检索与引用回答

画面：索引重建、关键词搜索、Memory Answer 的 citations；指出候选 Event 与最终引用。

口播：

> Memory Index 是可重建派生层，业务事实仍在 Event/Diary。回答前先做过滤和检索，且模型上下文移除了 created_at 等存储元数据，避免把入库时间误认为经历时间。证据不足时有拒答合同。

能力标签：**已实现；claim-level grounding 仍有 OPEN-008**。

### 4:15～5:00：Model Gateway 与评测

画面：`MultimodalModelClient` 接口、Day 19 报告的评测合同/指标，不打开私有 fixture 媒体。

口播：

> Mock 和 OpenAI-compatible/MiniCPM-V 共享统一 Gateway，业务层不依赖供应商格式。真实质量不靠演示挑样证明，而是由带源码和 fixture 指纹的 25 条评测记录 schema、引用、拒答、延迟、usage 和失败模式。

能力标签：**Gateway 与评测已实现；真实质量只按报告版本陈述**。

### 5:00～5:40：失败边界与收尾

画面：隐私文档的删除限制和开放问题。

口播：

> 当前仍是本地 MVP：API 无认证，没有逐条数据删除，没有异步进度，也不能证明所有自然语言 claim 都完全有依据。Quick Start 的隔离卷可以整体清除。下一阶段会在这些边界上继续，而不是把它们包装成已完成能力。

能力标签：**明确未实现**。

## 录制后清理

```bash
MEMOLENS_PORT=18020 docker compose -p memolens-demo \
  -f docker-compose.yml -f docker-compose.mock.yml down -v
```

确认录屏中没有 Key、代理地址、私人媒体、真实用户问题或未脱敏绝对路径。发布前再跑一次 secret/大文件/ignored 边界审计；Day 20 的 `check_day20_release.py` 只覆盖公开演示素材和必要文档，不替代 Day 21 的全仓首个 Git baseline 审计。
