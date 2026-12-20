# 中航 Agent 开发包

基于 Agno AgentOS 的开发脚手架，包含工单分诊和会议简报两个示例 Agent。前端调试台使用 React、TypeScript 和 Ant Design 6，支持 HTTP JSON 和 AG-UI 流式响应。

示例默认使用本地规则模型，无需云端密钥。首次安装依赖需要网络或本地缓存。

[开发操作手册](documents/Agent开发操作手册.md) · [从零开发新 Agent](documents/从零开发文档摘要Agent.md) · [项目文件树](#项目文件树) · [协作规范](AGENTS.md) · [文档索引](documents/README.md) · [English](README.en.md)

## 1. 拉取与启动

### 获取源码

```sh
git clone --branch main https://github.com/zhouyuanxinand/agnoTemp.git
cd agnoTemp
```

使用 ZIP 开发包时，先核对配套的 SHA-256，解压后进入 `agnoTemp/` 即可启动。ZIP 不含 Git 历史，做分支练习前先按下方步骤建立本地仓库。

<details>
<summary>从源码目录建立独立 Git 仓库（已克隆项目跳过）</summary>

使用 Git 2.36 及以上版本，并确认已配置提交身份。将完整源码目录（含隐藏文件）放在其他 Git 工作区之外。生成的服务副本先按[独立服务初始化](documents/从零开发文档摘要Agent.md#独立服务初始化)迁出，避免在 `services/` 下建库。以下命令从迁出或解压后的源码根目录执行。

```sh
git init -b main
git status --short --untracked-files=all
```

Linux 或 macOS 解压后如丢失可执行权限，先执行 `chmod +x .githooks/pre-commit build_.sh deploy/entrypoint.sh`。按[测试工作包说明](tests/README.md)审阅并启用钩子。确认文件清单中只有源码、文档和示例配置后再暂存。以下命令也会为 Windows 首次建库记录脚本的可执行权限。

```sh
git add -- .
git update-index --chmod=+x .githooks/pre-commit build_.sh deploy/entrypoint.sh
git diff --cached --check
git diff --cached --stat
```

确认检查通过且没有真实配置、凭据或构建产物后，执行 `git commit -m "Initial project"`。本地练习不需要配置远端。

</details>

### Docker 快速启动

需要 Docker 和 Compose 2.24.0 及以上。以下命令在仓库根执行。

```sh
docker compose config --quiet
docker compose up --build --wait --wait-timeout 100
docker compose ps
```

打开[调试台](http://127.0.0.1:7777/home/index.html)，直接点击「运行 Agent」。默认工单的分诊结果应为 **账号访问、P1、身份与权限组**。「事件流」中的 `RUN_FINISHED` 表示本次运行完成。

- [健康检查](http://127.0.0.1:7777/api/health)默认返回 `status=ok`、`profile=dev`、`provider=local`。[Agent 列表](http://127.0.0.1:7777/agents)显示已注册的 Agent。
- 执行 `docker compose down` 停止服务。若要同时运行本机后端，可通过 `AGENT_HTTP_PORT` 更改容器映射端口。

### 本地开发

准备 Git 2.36 及以上、uv、Python 3.13、Node.js 和 npm。首次开发先在仓库根目录[检查环境](scripts/check_env.py)。需要容器验收时在第二条命令末尾加 `--require-docker`。仅本地开发时 Docker 和 Compose 可选。

```sh
uv python install 3.13
uv run --python 3.13 python scripts/check_env.py
```

按提示处理失败项，再从仓库根目录打开两个终端。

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
| Agent | 公共工厂与独立业务入口、Markdown 提示词、结构化输出、本地模型与 Azure OpenAI | [后端注册表](backend/app/agents/registry.py) · [前端业务包发现](frontend/src/features/agents.ts) |
| 页面 | React 19、TypeScript 5.9 严格模式、Ant Design 6、Vite 7、Zod 4 | [frontend/src/main.tsx](frontend/src/main.tsx) |
| Node.js | `^22.22.2` 或 `^24.15.0`，使用 npm 和 `package-lock.json` 锁定依赖 | [frontend/package.json](frontend/package.json) |
| 测试 | 平台使用 unittest，后端使用 pytest，前端使用 Vitest、jsdom 和 Playwright | [平台测试](tests/README.md) · [后端规范](backend/AGENTS.md) · [前端规范](frontend/AGENTS.md) |
| 部署 | 多阶段 Docker 构建，Nginx 同源提供页面和代理，Bash 管理两个主进程 | [Dockerfile](Dockerfile) · [compose.yaml](compose.yaml) |

### 项目文件树

```text
agnoTemp/
├── backend/            Python 与 Agno AgentOS
│   ├── app/            Agent 工厂与注册、接口、模型和业务规则
│   └── tests/          后端测试、pytest 与覆盖率配置
├── frontend/           React、TypeScript 与 Ant Design 6
│   ├── src/            调试台、业务组件与 API 客户端
│   └── tests/          前端测试
├── tests/              跨端联调、打包、脚手架与测试隔离检查
├── deploy/             Nginx 配置与容器启动入口
├── scripts/            环境预检、服务生成、边界检查与镜像归档
├── examples/           summary 新建 Agent，triage 扩展工单分类
├── documents/          开发操作手册与 Docker 打包准则
├── .codex/             Codex 写入前检查
├── .githooks/          Git 提交前检查
├── .github/workflows/  推送与合并请求的测试边界检查
├── AGENTS.md           跨端协作规范
├── README.md           技术规范与启动说明
├── Dockerfile          镜像构建
├── compose.yaml        本地编排
└── build_.sh           镜像构建、导出与校验
```

[后端分包](backend/README.md) · [前端分包](frontend/README.md) · [平台测试](tests/README.md)

### 测试隔离和越界确认

测试代码、夹具、模拟和测试专用配置仅放在 `tests/`、`backend/tests/` 或 `frontend/tests/`。业务代码禁止导入测试模块。

本地检查发现越界时会暂停操作，只有在弹窗中明确同意后才能继续。授权仅限本次操作。CI 和 Docker 构建阶段遇到越界直接失败。首次克隆后可[启用本地钩子](tests/README.md#新克隆启用保护)，也可按[工作流命令](tests/README.md#本地复现-github-actions)复现远端检查。

## 3. 环境与配置

本地与 Docker Compose 统一用 `SPRING_PROFILES_ACTIVE` 选择环境，只接受 `dev`、`test` 或 `prod`，默认 `dev`。显式留空、使用其他值或设置 `APP_ENV` 都会阻止启动。预检只核对当前终端的环境变量，不读取环境文件。启动后通过 `/api/health` 的 `profile` 确认实际环境。

后端依次加载以下配置，后面的值覆盖前面的同名项。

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

JSON 请求中，`text` 必填，去掉两端空白后长度为 1 至 6000 个 Unicode 码点。调试台按相同规则计数和提交，保留编辑框里的原始草稿。`biz_id` 可选，须匹配 `^[a-zA-Z0-9._-]{1,64}$` 且不得包含敏感信息。接口不接受其他字段。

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

开发实际业务时，按[新业务 Agent 开发检查清单](documents/从零开发文档摘要Agent.md#新业务-agent-开发检查清单)确定输入输出、接入方式和交付范围。首次练习可选择[新建文档摘要 Agent](documents/从零开发文档摘要Agent.md)或[扩展工单分诊](documents/Agent开发操作手册.md)。两条练习分别从干净的主分支开始。

### Agent ID

业务 ID 以小写英文字母开头，后续使用小写字母或数字，单词间用单个下划线分隔。例如 `data_review` 对应后端模块 `agents/data_review.py`、提示词 `prompts/data_review.md` 和前端入口 `features/data_review/index.tsx`。前后端共用[命名规则与保留字](backend/app/resources/agent_id.json)。独立服务名可使用短横线，例如 `data-review`。

1. 用[公共工厂](backend/app/agents/factory.py)创建业务实例，在[后端注册表](backend/app/agents/registry.py)增加一条 `AgentSpec` 并指定本地模型。
2. 在 `frontend/src/features/<id>/index.tsx` 默认导出 `defineAgent(...)`，调试台自动注册。接口默认使用 `/api/<id>` 和 `/api/<id>/agui`。自定义同源路径时同步[代理配置](frontend/README.md#自定义接口代理)。
3. 补齐[接口样例](tests/integration/smoke.py)和[页面预期](frontend/tests/previewCases.ts)。首条页面样例使用 Agent 默认输入，供 React 联调和浏览器验收复用。

### 开发与验收

扩展工单分类时，在[分诊规则表](backend/app/resources/triage.json)维护分类、处理组、关键词和排查建议。后端和前端构建共用该文件，发布时一起更新。详见[VPN 练习](documents/Agent开发操作手册.md)。

#### 资源交付范围

开发包从 Git 提交导出。下表中的文件随源码提交，独立服务保留相对路径。扩展名使用小写。

| 位置 | 用途 | Docker 交付方式 |
| --- | --- | --- |
| [backend/app/resources/](backend/README.md) | 非敏感 JSON、YAML 规则和字典 | 保留在 `/app/app/resources/` |
| [frontend/src/](frontend/README.md#业务资源) | 业务代码导入的 JSON、图片和字体 | 由 Vite 打入页面或生成资源文件 |
| `frontend/public/`（按需创建） | 可公开访问的静态资源 | 按相对路径发布到 `/home/` |
| [三处测试目录](tests/README.md#测试数据交付) | 合成的测试数据与夹具 | 不进入构建上下文和运行镜像 |

真实凭据、业务原文、个人配置和依赖目录不参与交付。资源文件名避开 `*.env*`、`*.local.*`、`credentials.*`、`secret.*`、`secrets.*` 及隐藏目录和 `secrets/`。新增文件类型时同步核对 [Git 忽略规则](.gitignore)、[独立服务清单](scripts/new_service.py) 和 [Docker 白名单](.dockerignore)。

#### 独立服务

需要独立部署时，在根目录执行 `uv run --python 3.13 python scripts/new_service.py data-review`。服务短名以小写字母开头，可含小写字母、数字和分词用的短横线，最长 40 个字符。生成的 `services/agent-data-review-service/` 包含前后端源码、配置样例、测试、文档和部署文件，重名会中止。

副本以 `agent-data-review-service` 作为 Python 项目名、AgentOS ID、镜像名和 TAR 文件名的主干，npm 包名追加 `-ui`。各业务 Agent 的 ID 保持不变。根目录的 `services/` 和 `cache/` 不进 Git。仅试运行时可直接使用副本。正式开发按[独立服务初始化](documents/从零开发文档摘要Agent.md#独立服务初始化)迁出、建库、安装依赖和部署，后续变更在独立仓库维护。

#### 定向验收

| 任务 | 目录 | 定向命令 |
| --- | --- | --- |
| 修改工单分诊 | `backend` | `uv run --locked pytest -q tests/test_triage.py tests/test_triage_api.py` |
| 修改 Agent 命名或注册 | `backend` | `uv run --locked pytest -q tests/test_agent.py tests/test_registry.py` |
| 修改调试台入口 | `frontend` | `npm test -- tests/agents.test.ts tests/Workbench.test.tsx` |
| 修改前端契约和交互 | `frontend` | `npm test -- tests/contracts.test.ts tests/Workbench.test.tsx` |
| 修改分片处理 | `frontend` | `npm test -- tests/stream.test.ts` |
| 前端测试类型 | `frontend` | `npm run typecheck:tests` |
| 生产前端构建 | `frontend` | `npm run build` |
| 调试台静态文件 | `backend` | 构建前端后执行 `uv run --locked pytest -q tests/test_ui_assets.py` |
| 测试边界检查 | 根目录 | `uv run --python 3.13 python scripts/check_boundaries.py --no-dialog` |
| 冒烟判定回归 | 根目录 | `uv run --python 3.13 python -m tests check tests.integration.test_smoke` |
| 容器冒烟检查 | 根目录 | 启动容器后执行 `uv run --python 3.13 python -m tests smoke --check-page` |
| 部署页面验收 | 根目录 | [准备浏览器](tests/README.md#本机平台验收)并启动容器后执行 `uv run --python 3.13 python -m tests platform --check-page`，包含冒烟、React 联调和浏览器逐个运行 Agent |
| 离线镜像归档 | 根目录 | 按[打包准则](documents/Docker打包准则.md)构建并核对镜像 ID，成功后只上传 `dist/agno-starter.tar` |

离线镜像采用 legacy Docker archive 格式，顶层包含 `manifest.json`。打包要求 Docker 服务端版本不低于 1.11.2，构建脚本同时生成 SHA-256 校验文件和验证报告。详见 [Docker 打包准则](documents/Docker打包准则.md)。
