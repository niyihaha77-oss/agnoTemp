# Agno Agent starter

This starter pairs Agno AgentOS with a React, TypeScript and Ant Design 6 workbench. The initial registry is empty. The default local setup needs no model credentials or database.

## Quick start

From the repository root, use Docker with Linux containers and Compose 2.24 or later.

```sh
docker compose up --build --wait --wait-timeout 100
```

Open the [workbench](http://127.0.0.1:7777/home/index.html) and check that the onboarding view loads. In the default setup, [health](http://127.0.0.1:7777/api/health) reports `ok` and [the catalog](http://127.0.0.1:7777/agents) returns `[]`. Stop the service with `docker compose down`.

## Development

Run `uv run --python 3.13 python scripts/check_env.py` before installing dependencies. For container checks, add `--require-docker`. Unset `APP_ENV` and select `dev`, `test` or `prod` with `SPRING_PROFILES_ACTIVE`. The default is `dev`.

For a local container without authentication, run `uv run --python 3.13 python -m tests platform --check-page` after `npm ci` in `frontend/`. This opens the deployed page and checks either the empty state or each registered Agent in Chromium, Chrome or Edge. See the [browser setup](tests/README.md#本机平台验收).

| Task | Guide |
| --- | --- |
| Get started and run both projects | [Setup](README.md#获取源码) · [Backend](backend/README.md) · [Frontend](frontend/README.md) |
| Add the first Agent | [Development, debugging and deployment](documents/Agent开发操作手册.md) |
| Run targeted tests and enable hooks | [Test guide](tests/README.md) · [Team conventions](AGENTS.md) |
| Export `dist/agno-starter.tar` | [Docker packaging](documents/Docker打包准则.md) |

The [Chinese README](README.md) covers the project layout, configuration and API contracts.
