<div align="center">

# MemoLens（拾光）

面向个人照片的多模态记忆整理、日记生成与检索问答工具。

[![Python](https://img.shields.io/badge/Python-3.11--3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.116+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![iOS](https://img.shields.io/badge/iOS-18+-000000?logo=apple&logoColor=white)](https://developer.apple.com/ios/)
[![License](https://img.shields.io/github/license/LeoP-Hayes/MemoLens)](LICENSE)

</div>

MemoLens 支持照片上传、视觉问答、事件整理、时间线生成、日记写作和历史记忆检索。后端基于 FastAPI，iOS 客户端使用 SwiftUI，模型服务通过 OpenAI-Compatible API 接入。

## 功能

- 照片上传、SHA-256 去重、尺寸规范化与 EXIF 拍摄时间读取
- 单图及多图视觉问答，回答附带原始照片引用
- 多图 Event 抽取、时间排序与来源关联
- Natural、Minimal、Detailed、English 四种日记风格
- 日记编辑、风格重写与段落级来源引用
- Event 关键词/向量混合检索与 RRF 排序
- 基于检索结果的记忆问答与无证据拒答
- Mock、OpenAI-Compatible、MiniCPM-V Provider
- 模型调用延迟、Token 与费用统计

## 快速开始

### 环境要求

- Docker Desktop（推荐）
- Git
- Python 3.11～3.13（本地运行后端时需要）
- Xcode 与 iOS 18+ Simulator（运行 iOS 客户端时需要）

### Docker 启动

克隆仓库并创建本地配置：

```bash
git clone https://github.com/LeoP-Hayes/MemoLens.git
cd MemoLens
cp .env.example .env
```

使用 Mock Provider 启动服务：

```bash
docker compose -p memolens-quickstart \
  -f docker-compose.yml \
  -f docker-compose.mock.yml \
  up -d --build
```

服务启动后访问：

- API 文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/health>

运行完整示例：

```bash
python3 scripts/verify_quickstart.py
```

脚本会上传仓库中的公开示例图片，并依次执行视觉问答、Event 抽取、时间线生成、日记生成、记忆索引、检索和记忆问答。

停止服务：

```bash
docker compose -p memolens-quickstart \
  -f docker-compose.yml \
  -f docker-compose.mock.yml \
  down
```

同时删除 Quick Start 生成的数据卷：

```bash
docker compose -p memolens-quickstart \
  -f docker-compose.yml \
  -f docker-compose.mock.yml \
  down -v
```

### 本地启动后端

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e "./backend[dev]"
cp .env.example .env
.venv/bin/uvicorn app.main:app \
  --app-dir backend \
  --host 127.0.0.1 \
  --port 8000 \
  --reload
```

Windows PowerShell 使用 `.venv\Scripts\python` 和 `.venv\Scripts\uvicorn`。

## 配置模型

编辑根目录下的 `.env`：

```dotenv
MEMOLENS_PROVIDER=openai_compatible
MEMOLENS_MODEL_ID=your-model-id
MEMOLENS_MODEL_BASE_URL=https://your-provider.example/v1
MEMOLENS_MODEL_API_KEY=your-api-key
```

本机运行的 OpenAI-Compatible 服务可使用：

```dotenv
MEMOLENS_MODEL_BASE_URL=http://host.docker.internal:8001/v1
```

使用真实 Provider 启动：

```bash
docker compose -p memolens up -d --build
```

查看模型配置并测试连接：

```bash
curl http://127.0.0.1:8000/api/v1/providers
curl -X POST http://127.0.0.1:8000/api/v1/providers/test
```

模型 API Key 仅保存在本地 `.env`。使用外部 Provider 时，处理后的图片、问题和检索上下文会发送到对应服务。

## 启动 iOS 客户端

先启动后端，再打开 Xcode 工程：

```bash
open ios/MemoLens/MemoLens.xcodeproj
```

选择 `MemoLens` Scheme 和 iOS 18+ Simulator 后运行。默认 API 地址为 `http://127.0.0.1:8000`，也可在应用设置中修改服务地址。

## 常用入口

| 地址 | 用途 |
| --- | --- |
| `GET /health` | 服务状态 |
| `GET /api/v1/providers` | Provider 与模型信息 |
| `POST /api/v1/providers/test` | 模型连接测试 |
| `GET /api/v1/usage/summary` | 调用量、Token 与费用统计 |
| `/docs` | Swagger API 文档 |

后端与 iOS 的详细使用方式见 [backend/README.md](backend/README.md) 和 [ios/README.md](ios/README.md)。

## License

MemoLens 使用 [MIT License](LICENSE) 开源。
