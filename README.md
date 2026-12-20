# 中航 Agent 开发包

用 Agno AgentOS 开发 Agent，用 React + TypeScript + Ant Design 6 调试和展示结果。仓库自带两个可运行的 Agent、三套环境配置、定向测试、部署镜像和团队协作规范。默认使用离线规则模型，首次安装依赖需要网络或已有缓存，运行示例无需云密钥。

**第一次开发请从[开发操作手册](documents/Agent开发操作手册.md)开始。** 手册以工单分诊为例，从克隆、配置、改代码到部署和回退，提供可执行的测试与实现补丁。

[完整项目文件树](PROJECT_TREE.md) · [后端分包](backend/README.md) · [前端分包](frontend/README.md) · [团队协作](AGENTS.md) · [测试工作包](tests/README.md) · [Docker 打包准则](documents/Docker打包准则.md) · [文档索引](documents/README.md) · [English](README.en.md)

## 1. 拉取与启动

```sh
git clone https://github.com/zhouyuanxinand/agnoTemp.git
cd agnoTemp
```

### 用 Docker 体验完整链路

需要 Docker 和支持 `env_file.required` 的 Compose。以下命令在仓库根执行。

```sh
docker compose config --quiet
docker compose up --build --wait --wait-timeout 100
docker compose ps
```

打开 [调试台](http://127.0.0.1:7777/home/index.html)，保留工单示例并点击「运行 Agent」。预期显示 **账号访问、P1、身份与权限组**。切换「事件流」查看 `RUN_FINISHED`。可再切换「会议简报」和「HTTP JSON」验证第二条链路。

- [存活探针](http://127.0.0.1:7777/api/health) 返回 `status=ok`、`profile=dev`、`provider=local`。完整注册列表在 [/agents](http://127.0.0.1:7777/agents)。
- 已安装 uv 时，可执行 `uv run --python 3.13 python -m tests smoke --check-page`，比对两个 Agent 的 HTTP JSON 与 AG-UI 分片，并请求生产页面及其静态资源。
- 停止用 `docker compose down`。切换到本机开发前，先释放 7777 或修改容器的 `AGENT_HTTP_PORT`。

### 用两个终端开发

需要 Git、uv、Python 3.13、Node.js 和 npm。Python 可由 uv 安装。首次开发先按[测试工作包](tests/README.md)启用仓库级提交检查，使用 Codex 时审阅项目钩子。两个终端均从仓库根开始。

**终端一 · 后端**

```sh
cd backend
uv sync --locked
uv run --locked python -m app.main
```

**终端二 · 前端**

```sh
cd frontend
npm ci
npm run dev
```

访问 [Vite 调试台](http://127.0.0.1:5173/home/) 和 [FastAPI 文档](http://127.0.0.1:7777/docs)。Vite 将 API 代理到 `127.0.0.1:7777`。开发期无需先构建页面。仅使用后端时可以省略第二个终端。

## 2. 技术规范与目录边界

| 模块 | 技术与约束 | 入口 |
| --- | --- | --- |
| 服务 | Python 3.13、Agno 2.5.5、AgentOS、FastAPI、Pydantic 2、uv | [backend/app/main.py](backend/app/main.py) |
| Agent | 独立工厂、可评审的 Markdown 提示词、结构化输出、离线与 Azure 两种适配 | [backend/app/application.py](backend/app/application.py) |
| 页面 | React 19、TypeScript 5.9 严格模式、Ant Design 6、Vite 7、Zod 4 | [frontend/src/main.tsx](frontend/src/main.tsx) |
| Node | `^22.22.2` 或 `^24.15.0`。使用 npm 和 `package-lock.json`。本次验证使用 Node 22.23.2、npm 10.9.8 | [frontend/package.json](frontend/package.json) |
| 测试 | 根目录 unittest 与平台验收、后端 pytest、前端 Vitest 和 jsdom，按改动选文件 | [平台测试](tests/README.md) · [后端规范](backend/AGENTS.md) · [前端规范](frontend/AGENTS.md) |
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
├── .codex/                 Codex 写入前检查定义，需用户审阅信任
├── .githooks/              Git 暂存区提交前检查
├── deploy/                 Nginx 与进程入口
├── scripts/                服务生成、边界检查与镜像归档工具
├── examples/triage/        可在练习分支应用的需求补丁
├── documents/              开发操作手册与原始资料归档
├── Dockerfile              前端构建与 Python 运行镜像
├── compose.yaml            本地编排
└── build_.sh               构建、校验和回灌 legacy 镜像
```

旧的 `zhonghang-service/agent-aaa-service/basic-service` 已移至 `backend/`，原 `web/app` 页面由 `frontend/` 的 React 应用接替。构建脚本移到根目录。旧版会议简报 URL 和 `/home/index.html` 保持可用，新的前端默认选中工单分诊。

### 测试隔离和越界确认

只在 `tests/`、`backend/tests/` 和 `frontend/tests/` 写测试、夹具、模拟和测试专用配置。正式代码禁止反向依赖测试。**发现越界须先暂停并弹窗，用户明确同意后才能执行该次操作。** 拒绝、关闭、超时或无法确认时停止。CI 和 Docker 构建阶段遇到越界直接失败。

在仓库根执行 `uv run --python 3.13 python scripts/check_boundaries.py --no-dialog` 可独立检查。按[启用说明](tests/README.md)接入 Git 暂存区检查和 Codex 写入前检查。新克隆需自行启用，规则同时适用于无法自动拦截的编辑器和脚本。

## 3. 环境与配置

后端读取 `backend/app/resources/application.yml`、`application-<环境>.yml`、`backend/app/config/<环境>.env`、进程环境变量，优先级依次升高。环境通过 `SPRING_PROFILES_ACTIVE` 选择，兼容 `APP_ENV`。本地两个选择器同时设置时应一致。Compose 统一使用 `SPRING_PROFILES_ACTIVE`。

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

业务 JSON 接受必填 `text`，去掉两端空白后为 1 至 6000 字符。可选 `biz_id` 匹配 `^[a-zA-Z0-9._-]{1,64}$`，不接收其他字段。不要在 `biz_id` 中包含敏感信息。下例发送到 `POST /api/triage`。

```json
{"text":"全公司用户无法登录审批系统，提示验证码失效。","biz_id":"demo-001"}
```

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
- 原生接口使用表单 `message` 和 `stream=false`，结果位于 `content`。`GET /api/health` 的 `agent=brief` 为兼容字段。`GET /health`、`GET /api/hello` 继续可用。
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
| 容器交付 | 根目录 | `docker compose up --build --wait --wait-timeout 100`，再执行 `uv run --python 3.13 python -m tests smoke --check-page` |
| 平台联调 | 根目录 | 已安装前端依赖并启动容器后，执行 `uv run --python 3.13 python -m tests platform --check-page`，包含上一行的冒烟检查 |
| 离线镜像归档 | 根目录 | 在 Bash 执行 `bash build_.sh dist`，只上传 `dist/agno-starter.tar` |

默认上传格式为顶层含 `manifest.json` 的 legacy Docker archive，Docker 服务端须至少为 1.11.2。随包生成 SHA-256 和复验报告。若用户另行指定打包方式，按新方式调整脚本、验证和交付。详见[Docker 打包准则](documents/Docker打包准则.md)。

若需调整依赖、接入 Azure、调试流式异常、验证 VPN 练习或回退部署，请继续阅读[团队开发操作手册](documents/Agent开发操作手册.md)。
