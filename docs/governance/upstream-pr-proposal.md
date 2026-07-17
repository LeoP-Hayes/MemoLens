# Day 27 上游贡献提案（仅准备，未提交）

## 状态

- **状态**：本地提案已准备；未创建 Issue、Fork、分支或 Pull Request。
- **外部动作**：无。提交前需要项目所有者明确授权，并以目标仓库当时的贡献指南、许可证、Issue 模板和维护者反馈为准。
- **隐私边界**：不携带 MemoLens 私有图片、评测输出、Provider URL、凭据、代理配置、个人路径或内部录制素材。

## 候选方向

**暂定目标类别：** 维护通用 OpenAI-compatible multimodal 调用适配器或评测工具的开源项目（目标项目尚未锁定）。

**拟议小型改动：** 补充一段可复制的“多模态消息 schema + 本地 Mock 断言”文档/测试示例：使用生成的占位图和假 URL，验证 image/text content 的结构、错误映射和无网络单测入口。该改动不捆绑 MemoLens 业务模型，不声称任何真实模型质量或性能。

## 价值与可审查性

| 项目 | 说明 |
| --- | --- |
| 用户价值 | 让使用 OpenAI-compatible 多模态接口的贡献者有一个无凭据、无远程调用的最小验证样例。 |
| 变更规模 | 文档加一项孤立 Mock 测试；不改核心推理、模型注册或发布流程。 |
| 可测试性 | 构造消息后只断言 JSON schema、媒体 MIME 和稳定错误码；测试显式禁网。 |
| 风险控制 | 不复制 MemoLens 代码或测试资产；先确认上游是否已有等价示例，避免重复贡献。 |
| 非目标 | 不提交模型 benchmark、不接入真实 Provider、不添加部署代码、不承诺支持某一模型。 |

## 提交前门禁

1. 获得所有者对外部协作的明确授权。
2. 读取目标仓库最新 `CONTRIBUTING`、`SECURITY`、许可证、测试命令和开放 Issue。
3. 用上游当前主分支验证是否已有等价示例；若已有，转为修复其最小缺口或放弃该提案。
4. 在独立工作目录完成一个小提交，执行上游要求的测试，并准备不含 MemoLens 专有信息的说明。
5. 仅在维护者接受贡献范围后创建 PR；拒绝或超出范围时把结果记录在 `OPEN-015`，不强行提交。

## 拟定 PR 描述骨架

```text
Title: docs/tests: add a network-free multimodal message schema example

Summary:
- add a public placeholder media fixture and a Mock-only schema assertion;
- document the expected image/text message shape and stable invalid-input behavior;
- make no Provider request and add no model-specific benchmark or deployment path.

Validation:
- <upstream documented test command>
```
