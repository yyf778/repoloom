# RepoLoom API

启动后端后访问 `http://localhost:8000/docs` 查看交互式 OpenAPI。

## Core Endpoints

- `POST /api/repos/connect`
- `GET /api/repos`
- `POST /api/repos/{repo_id}/sync`
- `GET /api/repos/{repo_id}/sync-status`
- `GET /api/repos/{repo_id}/issues`
- `POST /api/issues/{issue_id}/analyze`
- `GET /api/issues/{issue_id}/similar`
- `GET /api/repos/{repo_id}/pull-requests`
- `POST /api/pull-requests/{pr_id}/analyze`
- `POST /api/pull-requests/{pr_id}/review-checklist`
- `GET /api/repos/{repo_id}/workflow-runs`
- `GET /api/workflow-runs/{run_id}/failed-jobs`
- `POST /api/workflow-runs/{run_id}/analyze`
- `POST /api/chat`
- `POST /api/search`
- `POST /api/reports/weekly`
- `POST /api/evals/run`

## RAG Endpoints

Connect a repository with `POST /api/repos/connect`, then use the repository RAG routes to inspect settings and manage documents.

- `GET /api/rag/repositories`
- `GET /api/rag/repositories/{repo_id}`
- `PATCH /api/rag/repositories/{repo_id}/config`
- `GET /api/rag/repositories/{repo_id}/documents`
- `POST /api/rag/repositories/{repo_id}/documents`
- `GET /api/rag/repositories/{repo_id}/retrieval-tests`
- `POST /api/rag/repositories/{repo_id}/retrieval-tests`
- `GET /api/rag/{repo_id}/status`
- `POST /api/rag/{repo_id}/search`
- `POST /api/rag/{repo_id}/ask`
- `POST /api/rag/{repo_id}/reindex`
