# 向量存储：本地与 Qdrant

## 1. 默认模式

默认配置保持离线、无外部服务：

```env
VECTOR_STORE_TYPE=local
VECTOR_COLLECTION_NAME=products
EMBEDDING_PROVIDER=deterministic
EMBEDDING_DIMENSIONS=64
```

`USE_REAL_ADAPTERS=true` 时使用 `SQLiteVectorStore`，向量落在：

```text
data/agentic_commerce.db → product_embeddings
```

`USE_REAL_ADAPTERS=false` 时使用 `InMemoryVectorStore`。

## 2. Qdrant 模式

安装 Qdrant extra：

```powershell
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -e ".[qdrant]"
```

启动 Qdrant：

```powershell
docker compose -f docker-compose.qdrant.yml up -d qdrant
```

配置：

```env
VECTOR_STORE_TYPE=qdrant
QDRANT_URL=http://127.0.0.1:6333
QDRANT_API_KEY=
QDRANT_TIMEOUT_SECONDS=10
VECTOR_COLLECTION_NAME=products
```

然后重启 FastAPI。启动时会把当前目录商品重新写入 Qdrant collection。

> 本机已用 `docker-compose.qdrant.yml` 启动 `qdrant/qdrant:latest`，容器状态 healthy。
> 后端切换到 `VECTOR_STORE_TYPE=qdrant` 后，`products` collection 自动写入 15 个
> 64 维向量，workflow 检索来源为 vector。
> 离线单元测试使用 `qdrant-client` 的内存模式验证 adapter 的
> upsert/search/delete/count。

## 3. 适配器

实现文件：

```text
src/agentic_commerce_platform/infrastructure/vector_store/qdrant_vector_store.py
```

对外仍实现现有 `VectorStore` 契约：

```text
upsert(record)
search(vector, top_k, score_threshold)
delete(product_id)
count()
```

Qdrant 使用 `Distance.COSINE`。由于 Qdrant 的 point id 需要整数或 UUID，adapter 用
`product_id` 派生的确定性 UUID 作为 point id，把真实 `product_id` 放在 payload 中，
检索结果再映射回 `VectorHit`。

## 4. 配置与降级

- `VECTOR_STORE_TYPE=local`：保持原有 SQLite/内存行为。
- `VECTOR_STORE_TYPE=qdrant`：使用 Qdrant。
- Qdrant 未启动时，应用启动阶段的索引会记录警告；检索可能返回空结果或走既有降级路径。
- `/health` 会展示 `vector_store_type`，但不会主动探测 Qdrant 连接。
- Qdrant client 使用 `trust_env=False`，避免桌面 HTTP 代理把本机 `127.0.0.1:6333`
  请求转发到代理后返回 502。
- Qdrant API Key 使用 `SecretStr`，不会出现在健康响应或日志中。

## 5. 边界

当前没有：

- 多租户 collection 隔离
- 分布式 shard/replication
- Qdrant HNSW 参数调优
- Qdrant 数据迁移脚本
- 生产级向量备份

当前目标是让演示项目具备真实向量数据库接入能力，而不是宣称已完成生产级向量平台。
