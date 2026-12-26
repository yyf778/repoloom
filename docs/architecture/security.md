# 安全与权限边界

## 演示用户和角色权限

后端路由通过 `require_permission` 检查权限。开发环境会选择数据库中最早的用户记录；没有用户时会创建 `demo-owner`，角色为 `owner`。目前没有登录、身份提供方或请求级用户选择，因此数据库角色表只支持本地演示，不构成生产认证或可靠的用户隔离。

当前权限映射如下。

- `owner` 可读仓库、同步仓库、运行 Agent、创建和审批操作草稿、读取评测及管理设置。
- `maintainer` 可读和同步仓库、运行 Agent、创建和审批草稿、读取评测。
- `developer` 可读仓库、运行 Agent、创建草稿和读取评测。
- `viewer` 可读仓库和评测。

## 外部写入确认

外部写操作先保存为 `pending_confirmation` ActionDraft。执行 `/api/action-drafts/{draft_id}/confirm` 时，服务端要求 `draft:approve` 权限、草稿处于待确认状态且目标仓库存在，然后调用对应执行器并记录审计结果。当前实际支持 Issue/PR 评论、创建 Issue、关闭 Issue 和添加标签。`send_report` 只在 RepoLoom 中登记结果，没有接入外部消息渠道。失败或超时可能发生在远端已完成副作用之后，重试前需要核对远端状态。分析 Agent 本身不会跳过草稿审批直接执行这些写操作。

## 本地演示和部署配置

`.env.example`、Compose 映射端口和默认口令只适用于开发电脑。PostgreSQL、Redis、MinIO 和 Milvus 端口映射到宿主机，Compose 不提供公网访问控制。`.env.example` 中的本地开发占位值不是可复用的部署凭据。

共享或正式部署应设置 `APP_ENV=production`、替换所有数据库和服务凭据、提供强随机 `TOKEN_ENCRYPTION_KEY`，并限制 API 与依赖服务的网络访问。正式环境还需要在可信代理或身份系统中实现认证和授权边界。当前项目不提供生产级认证、租户隔离、容器化 API 部署或完整安全审计体系。

模型密钥、GitHub Token 和 Webhook 密钥应通过环境变量提供，不写入源码或前端构建变量。持久化仓库 Token 时由 `TOKEN_ENCRYPTION_KEY` 加密。修改此密钥后，使用旧密钥写入的 Token 将无法解密。
