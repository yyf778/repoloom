# System Design

RepoLoom 使用 Next.js 前端和 FastAPI 后端。PostgreSQL 保存关系数据，Milvus 承载 RAG 向量索引。多 Agent 工作流按依赖调度专用 Agent。

```mermaid
flowchart TD
  User --> Frontend
  Frontend --> Backend
  Backend --> GitHub
  Backend --> PostgreSQL
  Backend --> Milvus
  Milvus --> etcd
  Milvus --> MinIO
  Backend --> LLM
  Backend --> Agents
```
