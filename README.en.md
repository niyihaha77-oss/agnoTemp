# Agno Agent development starter

The [Chinese technical guide](README.md) is the primary reference. The [hands-on manual](documents/Agent开发操作手册.md) takes a ticket triage change from a fresh clone through debugging, tests, deployment and rollback. See the [complete file tree](PROJECT_TREE.md) and [repository conventions](AGENTS.md).

## Start with Docker

```sh
git clone https://github.com/zhouyuanxinand/agnoTemp.git
cd agnoTemp
docker compose config --quiet
docker compose up --build --wait --wait-timeout 100
```

Open the [workbench](http://127.0.0.1:7777/home/index.html). Run the prefilled ticket. The local model returns `账号访问`, `P1` and `身份与权限组`. Switch to the meeting notes agent for a second example. The local provider uses deterministic rules and needs no cloud credentials. The first dependency installation needs network access or a populated cache.

With uv available, run `uv run --python 3.13 python -m tests smoke --check-page`. Stop this stack with `docker compose down` before starting a local API on port 7777.

## Develop locally

Use Python 3.13, uv, Node.js `^22.22.2` or `^24.15.0` and npm. Start each terminal in the repository root.

**Terminal 1 · [backend](backend/README.md)**

```sh
cd backend
uv sync --locked
uv run --locked python -m app.main
```

**Terminal 2 · [frontend](frontend/README.md)**

```sh
cd frontend
npm ci
npm run dev
```

The [Vite app](http://127.0.0.1:5173/home/) proxies requests to [AgentOS](http://127.0.0.1:7777/docs). Change `API_PROXY_TARGET` in a local copy of `frontend/.env.example` if your API runs on a different port. Never place secrets in frontend variables.

| Area | Stack | Key files |
| --- | --- | --- |
| Backend | Agno 2.5.5, AgentOS, FastAPI, Pydantic | `backend/app/application.py`, `backend/app/agents/`, `backend/app/schemas/` |
| UI | React 19, TypeScript, Ant Design 6, Zod, Vite | `frontend/src/pages/Workbench.tsx`, `frontend/src/features/` |
| Deployment | Docker, Nginx, Bash supervisor | `Dockerfile`, `compose.yaml`, `deploy/` |
| Exercise | Add VPN routing to ticket triage | `examples/triage/01-tests.patch` and `examples/triage/02-implementation.patch` |

## Interfaces and environments

| Agent | JSON | AG-UI | Native form |
| --- | --- | --- | --- |
| Ticket triage | `POST /api/triage` | `POST /api/triage/agui` | `POST /agents/triage/runs` |
| Meeting brief | `POST /api/briefs` | `POST /agui` | `POST /agents/brief/runs` |

JSON routes accept `text` (1–6000 characters) and optional `biz_id`. Native routes accept form fields `message` and `stream=false`. Check `GET /api/health` for service readiness and `GET /agents` for registrations. Use the `X-Correlation-ID` response header to trace a request.

Select `dev`, `test` or `prod` with `SPRING_PROFILES_ACTIVE`. The backend merges common YAML, profile YAML, a local `backend/app/config/<profile>.env` file, then process variables. Production requires HTTPS Azure OpenAI configuration, a deployment that supports the output schema, and an independent `AGENT_API_KEY` of at least 32 characters. Keep credentials outside Git. Production disables API documentation.

## Testing boundaries

Keep all tests, mocks, fixtures and test-only configuration under `tests/`, `backend/tests/` or `frontend/tests/`. Production code must never import tests. Pause on violations and obtain explicit one-time consent through a dialog before continuing. Cancellation, timeout and missing confirmation block the action. CI and the Docker build stage reject violations.

Read the [test package guide](tests/README.md) before enabling the repository's Git pre-commit hook and reviewing the Codex hook. Run `uv run --python 3.13 python scripts/check_boundaries.py --no-dialog` for an independent scan. The Codex hook checks patches and common direct writes after trust is granted. External editors and dynamic scripts require separate review.

## Targeted checks

- From the root, run `uv run --python 3.13 python -m tests platform --check-page` after installing frontend dependencies and starting the Compose stack. This checks both agents, the deployed page and a React interaction against the local service.

- From `backend/` run `uv run --locked pytest -q tests/test_triage.py tests/test_triage_api.py` for triage changes. See [Agno conventions](backend/AGENTS.md) for other cases.
- From `frontend/` run `npm test -- tests/contracts.test.ts tests/Workbench.test.tsx` for UI contracts and interactions. Run `npm run typecheck:tests` for test types and `npm run build` to check and build the app. See [frontend conventions](frontend/AGENTS.md).
- For the manual exercise, apply the test patch first on a disposable branch. Run the new cases, apply the implementation patch, and rerun the affected files. After deploying the changed service, add `--exercise` to the smoke command.

## Offline image

Run `bash build_.sh dist` with Docker, Bash and Python 3.13. The current platform requires a Docker server version of at least 1.11.2 and a legacy Docker archive with `manifest.json` at its root. Use a current Docker installation for the multi-stage build. Upload only `dist/agno-starter.tar`. Retain the SHA-256 and verification report locally. Follow the [packaging guide](documents/Docker打包准则.md) and switch the export and validation steps when the user requests a different method.
