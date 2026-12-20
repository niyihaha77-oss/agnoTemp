# Agent 服务目录

`agent-aaa-service/` 是可以独立启动的基线项目。新服务使用 `agent-<业务名>-service`，例如 `agent-data-review-service`。业务名采用小写英文、数字与短横线，首位为字母。

在仓库根目录执行下列命令。

```bash
uv run --python 3.13 scripts/new_service.py data-review
cd zhonghang-service/agent-data-review-service
docker compose up --build
```

生成器为新项目创建独立的 Compose 文件、包名、镜像名和 AgentOS ID。它保留可工作的 `brief` 示例。替换示例前先运行一次，再按[开发指南](../README.md)调整业务契约、提示词、Agent、页面和测试。多服务同时启动时使用不同的 `AGENT_HTTP_PORT`。

新服务和基线各自维护。修改模板不会自动覆写之前生成的业务项目。
