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

With uv available, run `uv run --python 3.13 python scripts/smoke.py --check-page`. Stop this stack with `docker compose down` before starting a local API on port 7777.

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

## Targeted checks

- From `backend/` run `uv run --locked pytest -q tests/test_triage.py tests/test_triage_api.py` for triage changes. See [Agno conventions](backend/AGENTS.md) for other cases.
- From `frontend/` run `npm test -- tests/contracts.test.ts tests/Workbench.test.tsx` for UI contracts and interactions. Run `npm run build` to check types and build the app. See [frontend conventions](frontend/AGENTS.md).
- For the manual exercise, apply the test patch first on a disposable branch. Run the new cases, apply the implementation patch, and rerun the affected files. After deploying the changed service, add `--exercise` to the smoke command.
