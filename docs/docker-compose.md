# 完整 Docker Compose 演示

`docker-compose.yml` 用一条命令启动完整项目：

```powershell
docker compose up -d --build
```

## 服务

| 服务 | 容器 | 宿主机端口 | 说明 |
| --- | --- | --- | --- |
| `api` | `acp-api` | `8000` | FastAPI，等待 Qdrant/Redis 健康后启动 |
| `frontend` | `acp-frontend` | `5174` | React 构建产物 + Nginx 反向代理 |
| `qdrant` | `acp-qdrant` | `6333` / `6334` | 向量数据库 |
| `redis` | `acp-redis` | 容器内部 `6379` | 短期记忆、行为与画像缓存 |

Nginx 配置在 `frontend/nginx.conf`：

```text
浏览器
  → http://localhost:5174
  → Nginx /api 和 /health 代理
  → http://api:8000
  → Qdrant / Redis
```

## 环境变量

Compose 中 API 的关键配置：

```text
APP_ENV=production
USE_REAL_ADAPTERS=true
VECTOR_STORE_TYPE=qdrant
QDRANT_URL=http://qdrant:6333
REDIS_ENABLED=true
REDIS_URL=redis://redis:6379/0
DATABASE_URL=sqlite:////data/agentic_commerce.db
SEED_DEMO_DATA=true
MCP_ENABLED=false
HITL_ENABLED=true
```

LLM 相关变量通过 Compose 变量替换读取本机 `.env`：

```text
LLM_PROVIDER
LLM_API_KEY
LLM_BASE_URL
LLM_MODEL
```

没有 `.env` 时默认使用 Mock。也可以显式强制 Mock：

```powershell
$env:LLM_PROVIDER = "mock"
docker compose up -d --build
```

不要把包含真实 Key 的 `.env` 提交到 Git；它已在 `.dockerignore` 中排除。

## 端口覆盖

默认使用：

```text
API_PORT=8000
FRONTEND_PORT=5174
QDRANT_HTTP_PORT=6333
QDRANT_GRPC_PORT=6334
```

如果本机端口冲突，可以在启动前设置环境变量，例如：

```powershell
$env:FRONTEND_PORT = "5180"
docker compose up -d
```

## 健康检查

```powershell
docker compose ps
```

四个服务都应该是 `healthy`：

```text
acp-api
acp-frontend
acp-qdrant
acp-redis
```

API 健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

前端代理健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:5174/health
```

## 数据卷

```text
qdrant_data   Qdrant 向量数据
api_data      API 容器内 SQLite 数据
redis_data    Redis AOF 数据
```

停止但保留数据：

```powershell
docker compose down
```

清空所有本地数据：

```powershell
docker compose down -v
```

## 已验证结果

本地实际构建并启动成功，镜像：

```text
multi-agent-ecommerce-platform-api
multi-agent-ecommerce-platform-frontend
```

实际状态：

```text
acp-api       healthy  8000
acp-frontend  healthy  5174
acp-qdrant    healthy  6333/6334
acp-redis     healthy  6379 (internal)
```

验证结果：

```text
GET  http://127.0.0.1:8000/health
  status=healthy
  vector_store_type=qdrant
  redis_configured=true
  llm_provider=mock

POST http://127.0.0.1:8000/api/v1/workflow/recommend
  status=success
  products=3
  retrieval_source=vector

POST http://127.0.0.1:8000/api/v1/users/compose-check/behaviors
  status=201
GET  http://127.0.0.1:8000/api/v1/users/compose-check/profile
  data_source=redis
  memory_source=redis

GET  http://127.0.0.1:5174/
  200 HTML

GET  http://127.0.0.1:5174/health
  200 healthy

Qdrant collection products points=15
```

## 与独立 Qdrant Compose 的关系

`docker-compose.qdrant.yml` 仍然保留，用于只启动 Qdrant 的本地开发方式。
完整 Compose 已包含 Qdrant，不需要同时启动两个 Qdrant 服务；否则 6333 端口会冲突。

## 边界

- 这是演示栈，不是生产部署：没有 TLS、反向代理鉴权、Redis 密码、Qdrant API Key
  和容器编排级别的密钥管理。
- Compose 不包含独立 MCP Server；MCP 仍是可选进程。
- 默认使用确定性 Embedding 和 Mock LLM；真实模型取决于本地 `.env` 配置。
