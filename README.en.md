# Agno Agent starter

This starter pairs Agno AgentOS with a React, TypeScript and Ant Design 6 workbench. Ticket triage and meeting briefs run locally without model credentials.

## Quick start

From the repository root, use Docker with Linux containers and Compose 2.24 or later.

```sh
docker compose up --build --wait --wait-timeout 100
```

Open the [workbench](http://127.0.0.1:7777/home/index.html) and run the sample ticket. Expect `账号访问`, `P1` and `身份与权限组`. Stop the service with `docker compose down`.

## Development

Run `uv run --python 3.13 python scripts/check_env.py` before installing dependencies. For container checks, add `--require-docker`. Unset `APP_ENV` and select `dev`, `test` or `prod` with `SPRING_PROFILES_ACTIVE`. The default is `dev`.

For a local container without authentication, run `uv run --python 3.13 python -m tests platform --check-page` after `npm ci` in `frontend/`. This opens the deployed page and exercises each Agent in Chromium, Chrome or Edge. See the [browser setup](tests/README.md#本机平台验收).

| Task | Guide |
| --- | --- |
| Get started and run both projects | [Setup](README.md#获取源码) · [Backend](backend/README.md) · [Frontend](frontend/README.md) |
| Develop a business agent | [Implementation and delivery checklist](documents/从零开发文档摘要Agent.md#新业务-agent-开发检查清单) |
| Practice with examples | [Document summary](documents/从零开发文档摘要Agent.md) · [VPN routing](documents/Agent开发操作手册.md) |
| Run targeted tests and enable hooks | [Test guide](tests/README.md) · [Team conventions](AGENTS.md) |
| Export `dist/agno-starter.tar` | [Docker packaging](documents/Docker打包准则.md) |

The [Chinese README](README.md) covers the project layout, configuration and API contracts.
