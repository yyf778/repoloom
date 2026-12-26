# Security

- API Key 和 GitHub Token 只通过环境变量或用户输入提供。
- 不在日志中打印 token。
- 对外写入先保存为待确认草稿，具备权限的用户确认后才会执行。
- GitHub Token 如需持久化，必须加密保存。
