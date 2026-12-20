# 中航 Agent 开发包

基于 Agno AgentOS 的开发脚手架，包含工单分诊和会议简报两个示例 Agent。前端调试台使用 React、TypeScript 和 Ant Design 6，支持 HTTP JSON 和 AG-UI 流式响应。

示例默认使用本地规则模型，无需云端密钥。首次安装依赖需要网络或本地缓存。

[开发操作手册](documents/Agent开发操作手册.md) · [项目文件树](PROJECT_TREE.md) · [协作规范](AGENTS.md) · [文档索引](documents/README.md) · [English](README.en.md)

## 1. 拉取与启动

```sh
git clone https://github.com/zhouyuanxinand/agnoTemp.git
cd agnoTemp
```

### Docker 快速启动

需要 Docker 和支持 `env_file.required` 的 Compose。以下命令在仓库根执行。

```sh
docker compose config --quiet
docker compose up --build --wait --wait-timeout 100
docker compose ps
```

打开[调试台](http://127.0.0.1:7777/home/index.html)，直接点击「运行 Agent」。默认工单的分诊结果应为 **账号访问、P1、身份与权限组**。「事件流」中的 `RUN_FINISHED` 表示本次运行完成。

- [健康检查](http://127.0.0.1:7777/api/health)默认返回 `status=ok`、`profile=dev`、`provider=local`。[Agent 列表](http://127.0.0.1:7777/agents)显示已注册的 Agent。
- 执行 `docker compose down` 停止服务。若要同时运行本机后端，可通过 `AGENT_HTTP_PORT` 更改容器映射端口。

### 本地开发

准备 Git、uv、Python 3.13、Node.js 和 npm。可用 `uv python install 3.13` 安装 Python。在仓库根目录打开两个终端。

**终端一 · [后端](backend/README.md)**

```sh
cd backend
uv sync --locked
uv run --locked python -m app.main
```

**终端二 · [前端](frontend/README.md)**

```sh
cd frontend
npm ci
npm run dev
```

打开 [Vite 调试台](http://127.0.0.1:5173/home/) 或 [FastAPI 文档](http://127.0.0.1:7777/docs)。Vite 默认将 API 请求转发至 `127.0.0.1:7777`。

## 2. 技术规范与目录边界

| 模块 | 技术与约束 | 入口 |
| --- | --- | --- |
| 服务 | Python 3.13、Agno 2.5.5、AgentOS、FastAPI、Pydantic 2、uv | [backend/app/main.py](backend/app/main.py) |
| Agent | 独立工厂、Markdown 提示词、结构化输出、本地模型与 Azure OpenAI | [backend/app/application.py](backend/app/application.py) |
| 页面 | React 19、TypeScript 5.9 严格模式、Ant Design 6、Vite 7、Zod 4 | [frontend/src/main.tsx](frontend/src/main.tsx) |
| Node.js | `^22.22.2` 或 `^24.15.0`，使用 npm 和 `package-lock.json` 锁定依赖 | [frontend/package.json](frontend/package.json) |
| 测试 | 平台使用 unittest，后端使用 pytest，前端使用 Vitest 和 jsdom | [平台测试](tests/README.md) · [后端规范](backend/AGENTS.md) · [前端规范](frontend/AGENTS.md) |
| 部署 | 多阶段 Docker 构建，Nginx 同源提供页面和代理，Bash 管理两个主进程 | [Dockerfile](Dockerfile) · [compose.yaml](compose.yaml) |

```text
agnoTemp/
├── AGENTS.md               团队和 Harness 跨端协作
├── README.md               技术规范与启动说明
├── PROJECT_TREE.md         每个受版本管理文件的用途
├── backend/                Python 与 uv 项目
│   ├── AGENTS.md           Agno 与服务开发约定
│   ├── app/                agents、api、core、domain、infrastructure、schemas、services
│   │                       config、resources、prompts 分开管理
│   └── tests/              规则、HTTP、流式、Azure 模拟和页面集成
├── frontend/               React 与 npm 项目
│   ├── AGENTS.md           Ant Design 6 与页面开发约定
│   ├── src/                app、api、components、features、hooks、pages、styles
│   └── tests/              输出契约、SSE、组件和真实代理联调
├── tests/                  平台测试工作包与统一入口
│   ├── integration/        双 Agent、HTTP、AG-UI 与部署页面验收
│   ├── packaging/          Docker 归档与构建失败回归
│   ├── scaffold/           服务复制、命名与防覆盖
│   └── governance/         目录边界与单次确认回归
├── .codex/                 Codex 写入前检查
├── .githooks/              Git 暂存区提交前检查
├── deploy/                 Nginx 与进程入口
├── scripts/                服务生成、边界检查与镜像归档工具
├── examples/triage/        可在练习分支应用的需求补丁
├── documents/              开发操作手册与部署规范
├── Dockerfile              前端构建与 Python 运行镜像
├── compose.yaml            本地编排
└── build_.sh               构建、校验和回灌 legacy 镜像
```

### 测试隔离和越界确认

测试代码、夹具、模拟和测试专用配置仅放在 `tests/`、`backend/tests/` 或 `frontend/tests/`。业务代码禁止导入测试模块。

本地检查发现越界时会暂停操作，只有在弹窗中明确同意后才能继续。授权仅限本次操作。CI 和 Docker 构建阶段遇到越界直接失败。启用步骤见[测试工作包说明](tests/README.md)。

## 3. 环境与配置

使用 `SPRING_PROFILES_ACTIVE` 选择环境。本地也可使用 `APP_ENV`，同时设置时两者必须一致。后端依次加载以下配置，后面的值覆盖前面的同名项。

1. 公共配置 [application.yml](backend/app/resources/application.yml)
2. 环境配置 `backend/app/resources/application-<环境>.yml`
3. 本地配置 `backend/app/config/<环境>.env`
4. 进程环境变量

| 环境 | 默认模型 | 文件与行为 |
| --- | --- | --- |
| `dev` | `local` | [开发样例](backend/app/config/dev.env.example)，可直接启动 |
| `test` | `local` | [测试样例](backend/app/config/test.env.example)，无模型重试。pytest 使用隔离配置 |
| `prod` | `azure` | [生产样例](backend/app/config/prod.env.example)，需要服务令牌，关闭文档，启动时探测 Azure 连接与权限 |

`AGENT_HOST`、`AGENT_PORT` 调整本机监听。容器内后端固定为 `127.0.0.1:7777`，Nginx 监听 80，宿主端口由 `AGENT_HTTP_PORT` 决定。前端开发用的 `API_PROXY_TARGET` 只写在 [frontend/.env.example](frontend/.env.example) 的本地副本。任何令牌都不能写入浏览器构建变量。

Azure 需要 `AZURE_OPENAI_ENDPOINT`、`AZURE_OPENAI_DEPLOYMENT_NAME`、`AZURE_OPENAI_API_VERSION`、`AZURE_OPENAI_API_KEY`。服务令牌 `AGENT_API_KEY` 与 Azure 密钥分开，生产要求至少 32 个字符。部署细节见[操作手册](documents/Agent开发操作手册.md)。

## 4. 接口契约

| Agent | 业务 JSON | AG-UI SSE | AgentOS 表单 |
| --- | --- | --- | --- |
| `triage` 工单分诊 | `POST /api/triage` | `POST /api/triage/agui` | `POST /agents/triage/runs` |
| `brief` 会议简报 | `POST /api/briefs` | `POST /agui` | `POST /agents/brief/runs` |

JSON 请求中，`text` 必填，去掉两端空白后长度为 1 至 6000 个字符。`biz_id` 可选，须匹配 `^[a-zA-Z0-9._-]{1,64}$` 且不得包含敏感信息。接口不接受其他字段。

**工单分诊请求** · `POST /api/triage`

```json
{"text":"全公司用户无法登录审批系统，提示验证码失效。","biz_id":"demo-001"}
```

**本地模型响应**

```json
{
  "category": "账号访问",
  "priority": "P1",
  "team": "身份与权限组",
  "summary": "全公司用户无法登录审批系统，提示验证码失效。",
  "next_steps": [
    "立即通知值班负责人，确认影响范围和恢复时间。",
    "核查统一认证服务状态及近期权限变更。"
  ]
}
```

- 简报输出 `title`、`summary`、`actions`。离线模型只提取明确以“待办”“行动项”或“TODO”标注的任务。工单分诊只提供建议，不会执行派单。
- AG-UI 使用单独请求体。调试台的「请求示例」可复制当前协议样本。拼接 `TEXT_MESSAGE_CONTENT.delta`，在 `RUN_FINISHED` 后解析并校验。`RUN_ERROR` 或中途断流视为失败。
- 原生接口使用表单字段 `message` 和 `stream=false`，结果位于 `content`。
- 启用服务令牌时，页面和健康检查公开，其余服务接口需要 `Authorization: Bearer <服务令牌>`。业务 JSON 常见错误为 401、422 和 502。使用响应头 `X-Correlation-ID` 关联后端日志。

## 5. 开发和交付

常规扩展按业务分别修改 `backend/app/` 和 `frontend/src/features/<id>/`。需要独立部署单元时，在根目录执行 `uv run --python 3.13 python scripts/new_service.py data-review`，得到 `services/agent-data-review-service/`。它带有自己的前后端、配置样例、文档和部署文件，重名会中止。

| 任务 | 目录 | 定向命令 |
| --- | --- | --- |
| 修改工单分诊 | `backend` | `uv run --locked pytest -q tests/test_triage.py tests/test_triage_api.py` |
| 修改前端契约和交互 | `frontend` | `npm test -- tests/contracts.test.ts tests/Workbench.test.tsx` |
| 修改分片处理 | `frontend` | `npm test -- tests/stream.test.ts` |
| 前端测试类型 | `frontend` | `npm run typecheck:tests` |
| 生产前端构建 | `frontend` | `npm run build` |
| 调试台静态文件 | `backend` | 构建前端后执行 `uv run --locked pytest -q tests/test_ui_assets.py` |
| 测试边界检查 | 根目录 | `uv run --python 3.13 python scripts/check_boundaries.py --no-dialog` |
| 容器冒烟检查 | 根目录 | 启动容器后执行 `uv run --python 3.13 python -m tests smoke --check-page` |
| 平台联调 | 根目录 | 安装前端依赖并启动容器后执行 `uv run --python 3.13 python -m tests platform --check-page` |
| 离线镜像归档 | 根目录 | 在 Bash 执行 `bash build_.sh dist`，只上传 `dist/agno-starter.tar` |

离线镜像采用 legacy Docker archive 格式，顶层包含 `manifest.json`。打包要求 Docker 服务端版本不低于 1.11.2，构建脚本同时生成 SHA-256 校验文件和验证报告。详见 [Docker 打包准则](documents/Docker打包准则.md)。
