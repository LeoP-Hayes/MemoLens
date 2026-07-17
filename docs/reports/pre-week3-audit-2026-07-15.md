# Day 1～15 开发基线审计（2026-07-15）

## 结论

已按完成日的交付物检查后端、评测脚本、Docker/Compose 和 iOS 工程，并修复本轮确认的问题。当前 `Asset → Event → Diary → Memory` 主链路、Day 14 可重复评测合同和 Day 15 iOS 骨架均通过回归，可以继续 Day 16。

本结论只适用于本地单用户 MVP：API 没有认证，因此 Compose 现在强制只监听宿主机 `127.0.0.1`。如果后续为了真机联调开放到局域网，必须先设计认证、传输加密和设备配对，不能直接改回 `0.0.0.0`。

## 审查范围

- Day 1～7：配置、SQLite、上传、Provider、QA、缓存/usage、Docker。
- Day 8～14：领域模型、Event、Timeline、Diary、Memory Search/Answer、评测与人工审核聚合脚本。
- Day 15：SwiftUI 导航、DTO、URLSession、错误模型、Info.plist 和 Unit/UI tests。
- 仓库内全部 Python/Swift 可执行源文件、Dockerfile、Compose、plist、Xcode project 配置和环境模板。

## 已修复问题

1. **未认证 API 暴露到局域网**：开发和评测端口改为回环地址绑定；增加 Compose 回归断言。
2. **图片解压缩炸弹与孤儿文件**：增加独立像素上限，在完整解码前检查；捕获 Pillow bomb/damaged image；处理或入库失败时删除原图和派生图。
3. **上传/422 错误协议不一致**：上传、资源不存在和请求校验统一返回 `code/message/retryable`，与 iOS `APIError` 对齐。
4. **配置漂移导致启动或费用异常**：Provider、URL、时区、上传/像素、timeout、token 和价格配置增加范围校验；URL 禁止内嵌凭据。
5. **EXIF 时区歧义与混合时间 500**：EXIF 按配置的 IANA 时区保存偏移；Event/Search 对带时区与不带时区混用返回稳定 422，不再触发 `TypeError`。
6. **SQLite 并发写入易锁库**：启用 30 秒 busy timeout、WAL 和 `synchronous=NORMAL`。
7. **自定义 Provider 可越界引用**：Event 和 Memory service 边界再次校验引用；Memory Provider 失败和非法引用均写入模型调用失败审计。
8. **评测脚本路径与中断风险**：真实素材 manifest 只能解析到 `pictures/`；Mock 结果采用临时文件原子替换；私有审核输出继续限制在 Git 忽略目录。
9. **Python 工具链已知漏洞**：`pip` 升级到 `26.1.2`，`pytest` 约束升级到修复分支；`pip-audit` 纳入 dev 依赖。复查结果为 0 个已知漏洞。
10. **iOS 本地 HTTP 与设置失效**：Info.plist 只允许 local networking；API 地址仅接受无内嵌账号密码的 HTTP(S) URL，设置覆盖会在下次启动生效，非法覆盖安全回退到构建配置。
11. **换 Wi-Fi 后 Docker Proxy 漂移**：Compose 支持用 shell 临时传入 build/eval proxy，同时不把具体地址写入仓库；健康检查显式直连容器内 localhost，避免被 Proxy 误路由。

## 验证证据

- `ruff check backend eval scripts`：通过。
- `pytest -q backend`：181 项通过。
- `pip check`：无损坏依赖。
- `pip-audit --progress-spinner off`：未发现已知漏洞；本地项目包本身不属于 PyPI 审计对象。
- `eval/run_core_eval.py --check-fixtures`：25 条 fixture 合同通过。
- 普通 Compose 与 eval override：`docker compose config -q` 均通过。
- `memolens-backend:latest`：使用临时 build proxy 成功重建；临时容器以 UID/GID 10001 运行，`/health` 返回 200，宿主端口只绑定 `127.0.0.1`。
- Xcode 26.6 / iPhone 17 Pro / iOS 26.5：7 个 Unit tests 与 1 个 UI test 全部通过，Info.plist lint 通过。

## 保留边界

- FastAPI/Starlette 当前仍提示 TestClient 将从 `httpx` 迁移到 `httpx2`；现有测试不受影响，升级应单独验证 Provider 使用的 `httpx`，不能直接全局替换。
- 依赖已有版本范围和漏洞审计，但尚未生成跨平台、带 hash 的完整 transitive lock；进入 CI/发布前补齐。
- 数据库中的缓存、模型调用和 Memory audit 记录尚无保留/清理策略；MVP 本地规模可接受，Day 20/27 前应增加容量与隐私维护策略。
- HEIC、真实 FAISS/训练型 embedding、长任务进度和 claim-to-citation 增强继续由现有 `OPEN-*` 条目跟踪，不把它们表述为已实现。
