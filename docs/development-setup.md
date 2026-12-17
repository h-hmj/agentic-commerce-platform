# 开发环境安装与离线依赖

## 1. 不要分发 `.venv`

`.venv/` 是本机生成物，不是项目源码的一部分：

- 不要提交到 Git（已在 `.gitignore` 中）。
- 不要把 `.venv` 放进项目压缩包分发给验收方。
- 不要把 `.venv` COPY 进 Docker 镜像（已在 `.dockerignore` 中）。

虚拟环境包含绝对路径、平台相关二进制和用户级依赖，跨机器复制后通常出现：

```text
No module named pytest
No module named pydantic
No module named ruff
No module named setuptools
```

正确做法是每台机器从 `pyproject.toml` 重新创建环境。

## 2. 在线全新安装

前置：Python 3.12（项目要求 Python >=3.11）和可访问 Python 包源。

```powershell
cd multi-agent-ecommerce-platform
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -e ".[dev]"
```

说明：

- `setuptools` 和 `wheel` 是 **build-system** 依赖，必须在
  `--no-build-isolation` 安装前存在于环境中。
- `pyproject.toml` 的 `build-system.requires` 已声明：
  `setuptools>=68`、`wheel>=0.42`。
- `dev` extra 也再次声明了这两个构建工具，以及
  `pytest`、`pytest-asyncio`、`ruff`。
- 必须使用 `.venv` 的 Python 执行命令，不能使用系统 `python` 或全局
  `uvicorn`，否则会出现“安装了但项目导入失败”的假象。

也可以使用脚本：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup_dev.ps1
```

## 2.0 完整 Docker Compose

如果只需要演示，不需要本地 Python/Node 环境：

```powershell
docker compose up -d --build
```

默认访问：

```text
前端：http://localhost:5174
API： http://localhost:8000
Qdrant Dashboard：http://localhost:6333/dashboard
```

该命令会启动 API、React 前端、Qdrant 和 Redis，详见
[Docker Compose 文档](docker-compose.md)。

## 2.1 React 前端

前端不再是 Streamlit，而是 React + TypeScript + Vite。安装 Node.js 20+ 后：

```powershell
cd frontend
npm install
npm run dev
```

后端 CORS 默认允许 `http://localhost:5173` 和 `http://127.0.0.1:5173`，由
`CORS_ORIGINS` 显式配置，不使用 `*`。Vite 开发代理默认把 `/api` 和 `/health`
转发到 `http://127.0.0.1:8012`。

## 3. 为什么“裸 `.venv` + 一条命令”会失败

`--no-build-isolation` 的含义是“不要为构建创建隔离环境”，因此 pip 不会替项目下载
`setuptools`。如果 `.venv` 是刚由 `python -m venv` 创建的，且没有预装
`setuptools`，pip 在读取 editable metadata 时立即失败：

```text
ModuleNotFoundError: No module named 'setuptools'
```

这不是项目业务代码错误，而是构建工具没有 bootstrap。

正确顺序必须是：

```text
创建 venv
→ 安装 setuptools/wheel（以及 pip 升级）
→ 再执行 --no-build-isolation editable 安装
```

## 4. 离线安装

离线环境不能假设 `pip install` 能从网络解析依赖。需要在一台联网机器准备完整
wheelhouse，然后复制项目目录和 wheelhouse。

### 4.1 在联网机器准备 wheelhouse

建议在同一 Python 版本、同一平台准备：

```powershell
python -m pip download --dest wheelhouse `
  "setuptools>=68" "wheel>=0.42" "pip" `
  "pytest>=8.2,<10.0" "pytest-asyncio>=0.23,<2.0" "ruff>=0.6,<1.0" `
  "fastapi>=0.115,<1.0" "uvicorn>=0.30,<1.0" `
  "pydantic>=2.8,<3.0" "pydantic-settings>=2.4,<3.0" `
  "langgraph>=1.2,<2.0" "sqlalchemy>=2.0,<3.0" `
  "alembic>=1.13,<2.0" "redis>=5,<7" "httpx>=0.27,<1.0" `
  "mcp>=1.16,<2.0"
```

也可以使用 pip 的 `download` 对项目解析元数据后下载（具体 pip 版本支持略有差异）：

```powershell
python -m pip download --dest wheelhouse .
```

项目提供脚本自动完成：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_wheelhouse.ps1 -Output .\wheelhouse
```

脚本会下载 `pip`、`setuptools`、`wheel` 和项目的 `.[dev]` 依赖。wheelhouse 必须与
目标机器的 Python 版本、操作系统和 CPU 架构匹配。

wheelhouse 必须包含：

- `setuptools`、`wheel`（否则 `--no-build-isolation` 仍失败）。
- 项目运行依赖。
- `pytest`、`pytest-asyncio`、`ruff`。
- 如果使用 SQLite/Redis/Alembic 的可选路径，也包含对应 wheel。
- 平台相关 wheel（Windows 上准备 Windows wheel，Linux 上准备 manylinux wheel）。

### 4.2 离线机器安装

```powershell
cd multi-agent-ecommerce-platform
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --find-links .\wheelhouse setuptools wheel
.\.venv\Scripts\python.exe -m pip install --no-index --find-links .\wheelhouse `
  --no-build-isolation -e ".[dev]"
```

或：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup_dev.ps1 -Wheelhouse .\wheelhouse
```

如果缺少 wheelhouse，离线环境无法成功安装；不要通过复制旧 `.venv`、修改 import
路径或伪造成功来绕过。请在有网络的机器准备依赖后重新复制。

### 4.3 验证安装

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\preflight.ps1
.\.venv\Scripts\python.exe -m pip show setuptools wheel pytest pytest-asyncio ruff mcp
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests/regression -q
.\.venv\Scripts\python.exe -m ruff check src tests migrations
.\.venv\Scripts\python.exe -m agentic_commerce_platform.evaluation.run
```

一键运行验收命令：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_acceptance.ps1
```
```

## 5. 常见问题

### `python` 命令不是 `.venv` 的 Python

使用显式解释器：

```powershell
.\.venv\Scripts\python.exe -m pytest
```

或先激活：

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest
```

### `No module named setuptools`

先安装 bootstrap 工具，再执行 `--no-build-isolation`：

```powershell
.\.venv\Scripts\python.exe -m pip install setuptools wheel
```

### `No module named pytest` / `pydantic` / `ruff`

依赖没有安装到实际运行 Python 的环境。检查：

```powershell
.\.venv\Scripts\python.exe -c "import sys; print(sys.executable)"
.\.venv\Scripts\python.exe -m pip list
```

不要直接复制旧 `.venv`；重新按本文创建。

### 离线安装仍失败

检查 wheelhouse 是否包含：

- 所有直接依赖；
- 传递依赖；
- 对应平台/Python 版本；
- `setuptools` 和 `wheel`；
- 任何构建后端需要的包。

错误应被视为依赖准备不完整，而不是项目测试失败。

## 6. Docker 与 `.venv`

Dockerfile 从 `pyproject.toml` 安装项目，不使用本地 `.venv`。`.dockerignore` 已排除
`.venv`、`.env`、`data`、`tests` 等目录。Docker 构建需要 Docker daemon；没有 daemon
时不能把静态 Dockerfile 检查当成镜像构建成功。
