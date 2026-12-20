# Agent 开发操作手册

**面向第一次拉取仓库的前端、后端和联调成员。** 示例使用合成文本，不需要 Azure 账号，不创建真实工单。按目标选择一条练习路径。

| 目标 | 路径 | 验收 |
| --- | --- | --- |
| 从零开发新 Agent | [文档摘要 Agent 完整操作手册](从零开发文档摘要Agent.md)，使用 `practice/summary` 分支 | 新增三种调用入口、调试台组件和三个 Agent 的联调检查 |
| 扩展已有 Agent | 本文以 `triage` 工单分诊助手为例，使用 `practice/triage-vpn` 分支 | 新增 VPN 分类，保持两个 Agent 的现有接口 |

两条练习分别从干净的 `main` 开始，各自使用同名目录下的两份补丁。只需跑通基线时，阅读本文第 1 至 3 节。

开发真实业务可直接使用[新业务 Agent 开发检查清单](从零开发文档摘要Agent.md#新业务-agent-开发检查清单)。先确定[业务 ID](../README.md#agent-id)。例如 `data_review` 可用于 Python 模块与前端目录，`data-review` 可用于生成独立服务。两份练习的 `01-tests.patch` 都只涉及测试目录。自行制作补丁时，按[测试边界说明](../tests/README.md#越界确认)核对移动和复制的两端路径。

[技术规范](../README.md) · [项目文件树](../README.md#项目文件树) · [后端分包](../backend/README.md) · [前端分包](../frontend/README.md) · [平台测试](../tests/README.md) · [Docker 打包准则](Docker打包准则.md)

## 本次验收

| 阶段 | 输入 | 预期结果 |
| --- | --- | --- |
| 初始版本 | 全公司用户无法登录审批系统，提示验证码失效。 | 账号访问、P1、身份与权限组，包含两条建议 |
| 开发前复现 | VPN 连接失败 | 已识别局部受阻为 P2，分类仍回退到使用咨询，处理组为服务台 |
| 完成练习 | VPN 连接失败 | 网络连接、P2、网络运维组，包含 VPN 网关排查建议 |
| 回归 | 周五发布。待办：整理文档 | 会议简报保留“整理文档”这一行动项 |

**仓库主分支保留初始版本。** 新分类作为练习，分为[先加测试](../examples/triage/01-tests.patch)和[再改实现](../examples/triage/02-implementation.patch)两份补丁。这样每位成员都能亲自复现、定位和修复。建议在自己的练习分支执行，不要将练习直接合入共享分支。

- **第一次运行** 完成第 1 至 3 节。
- **扩展分诊 Agent** 阅读第 4 节，在第 5 节实际改动前后端。若要新建 Agent，直接进入[文档摘要练习](从零开发文档摘要Agent.md)。
- **定位与验收** 使用第 6 至 7 节的断点、接口和定向测试。
- **交付** 按第 8 至 10 节在独立端口部署、验证、回退和提交。

## 1. 从干净目录拉取

### 1.1 准备工具

| 工具 | 用途 | 本次使用的版本或条件 |
| --- | --- | --- |
| Git | 克隆、分支、钩子及练习补丁 | 2.36 及以上，支持 `git hook run` |
| uv、Python | 运行后端、生成独立服务和冒烟 | uv 0.11.25，Python 3.13.14。项目允许 3.13.x |
| Node.js、npm | 前端安装、开发、测试、生产构建 | Node 22.23.2，npm 10.9.8。支持 22.22.2 以上的 22.x 或 24.15 以上的 24.x |
| Docker 与 Compose | 本地部署验证 | Docker 守护进程可用，Compose 2.24.0 及以上，支持 `--wait` 与可选 `env_file` |
| Bash | 仅离线归档和脚本测试需要 | Windows 可用 Git Bash，容器内使用 Bash |

已有 Docker、只想体验的成员可先用[根目录快速启动](../README.md)。做代码练习时要有 Git、uv、Node 和 npm。首次安装需要访问 Python、npm 与 Docker 镜像源或团队镜像。依赖安装后，`local` 模型在本机运行。

工具安装入口见 [Git](https://git-scm.com/downloads)、[uv](https://docs.astral.sh/uv/getting-started/installation/)、[Node.js](https://nodejs.org/en/download) 和 [Docker](https://docs.docker.com/get-started/get-docker/)。Windows 推荐 PowerShell 7。手册中 PowerShell 按 UTF-8 字节发送并读取中文，Bash 通过标准输入传递 JSON。复制 Bash 命令时保留末尾独占一行的 `JSON`，避免 Git Bash 改写中文参数。

### 1.2 获取源码与建立分支

在存放代码的父目录按 [README 的获取源码步骤](../README.md#获取源码)操作。已有工作副本时，先确认分支、未提交修改和团队的更新方式。需要干净练习环境时，请使用独立目录。以下命令从已有初始提交的项目根目录执行。

```sh
git status --short --branch
git log -1 --oneline
git switch -c practice/triage-vpn
uv python install 3.13
uv run --python 3.13 python scripts/check_env.py
```

首次克隆应看到 `main...origin/main` 且没有本地变更。新建的独立仓库未关联远端时只显示 `main`。记录 `git log` 显示的提交号，便于排查版本差异。

[环境预检](../scripts/check_env.py)逐项显示 Git、uv、Python、Node.js、npm、Docker 引擎和 Compose 的检查结果，读取项目声明的 Python 和 Node.js 版本。遇到“失败”时按提示修复后复查。未安装 uv 但已有 Python 3.13 时，可先用 `python scripts/check_env.py` 诊断。只做本地开发时 Docker 和 Compose 可选，第 8 节容器验收前运行 `uv run --python 3.13 python scripts/check_env.py --require-docker`。

**下文所有命令块都从仓库根开始，除非明确写了别的目录。** 多个终端分别打开根目录。若上一步使用过 `cd backend` 或 `cd frontend`，下一步先执行 `cd ..` 回到根目录。命令标明 PowerShell 或 Bash 时选择与你的终端匹配的一组。

先读[根 AGENTS](../AGENTS.md)，再读[后端 Agno 规范](../backend/AGENTS.md)和[前端 Ant Design 规范](../frontend/AGENTS.md)。根目录的 `backend`、`frontend` 是两个独立的依赖工程。Docker 在根目录装配两端。

### 1.3 启用测试边界检查

跨端验收与脚本回归放根目录 `tests/`，pytest 用例、模型替身、`pytest.ini` 和 `.coveragerc` 放 `backend/tests/`，React 用例、DOM 模拟和 Vitest 配置放 `frontend/tests/`。禁止在 `backend/app/`、`frontend/src/`、`scripts/` 和部署脚本中嵌入测试，业务模块不得导入测试模块。

先按[测试工作包说明](../tests/README.md)审阅项目 Git 钩子并检查已有配置。确认没有已有 `core.hooksPath` 或 `.git/hooks/pre-commit` 后，执行下列命令。已有钩子时按说明接入原有流程，保留其余检查。

```sh
git config --local core.hooksPath .githooks
git hook run pre-commit
uv run --python 3.13 python scripts/check_boundaries.py --no-dialog
```

以上操作启用本机钩子并检查工作区。需要复现远端边界检查时，在项目根目录执行[本地复现 GitHub Actions](../tests/README.md#本地复现-github-actions)中的两条命令。

使用 Codex CLI 时，在可信项目中打开 `/hooks`，审阅并信任项目 `PreToolUse` 定义。钩子仅覆盖支持的写入方式。所有工具都必须遵循同一规则。若检测到越界，先暂停，再弹窗说明路径、操作、影响和建议目录。明确同意只对该次操作生效，拒绝、超时或无法确认时终止。CI 和 Docker 构建阶段必须先解决越界才能继续。

## 2. 初始化依赖与环境

### 2.1 安装依赖

```sh
cd backend
uv sync --locked
uv run --locked python -c "from importlib.metadata import version; print(version('agno'))"
cd ../frontend
npm ci
npm ls react react-dom typescript antd --depth=0
cd ..
```

确认 Agno 为 `2.5.5`，React 为 `19.x`，TypeScript 为 `5.9.x`，Ant Design 为 `6.x`。`backend/.venv/` 和 `frontend/node_modules/` 由本机生成。锁文件漂移时先核对当前分支，不要通过删锁文件解决安装失败。

### 2.2 建立本地配置

仓库直接采用 `dev + local` 默认值。为练习环境覆盖，可先复制两份样例。下面的命令会保留已存在的文件。

**PowerShell**

```powershell
if (-not (Test-Path backend/app/config/dev.env)) {
    Copy-Item backend/app/config/dev.env.example backend/app/config/dev.env
}
if (-not (Test-Path frontend/.env)) {
    Copy-Item frontend/.env.example frontend/.env
}
git check-ignore backend/app/config/dev.env frontend/.env
```

**Bash**

```bash
test -f backend/app/config/dev.env || cp backend/app/config/dev.env.example backend/app/config/dev.env
test -f frontend/.env || cp frontend/.env.example frontend/.env
git check-ignore backend/app/config/dev.env frontend/.env
```

`git check-ignore` 应打印这两个文件的路径。确认后端 `MODEL_PROVIDER=local`、`AGENT_API_KEY` 留空，前端 `API_PROXY_TARGET=http://127.0.0.1:7777`。如所在终端已设置同名环境变量，优先使用进程值。在新的干净终端运行练习，避免沿用生产变量。

| 要改什么 | 位置 | 生效方式 |
| --- | --- | --- |
| 通用默认参数 | `backend/app/resources/application.yml` | 端口 7777、模型超时 30 秒、重试 2 次、温度 0.2、最多 1200 tokens |
| 环境差异 | `application-dev.yml`、`application-test.yml`、`application-prod.yml` | 由 `SPRING_PROFILES_ACTIVE` 选择，缺省 dev。test 的模型重试为 0 |
| 本机覆盖 | `backend/app/config/<环境>.env` | 从同名样例复制，未知键会被拒绝。环境选择器放在进程中 |
| 临时覆盖 | 后端进程环境 | `AGENT_HOST`、`AGENT_PORT`、`AGENT_LOG_LEVEL`、`MODEL_PROVIDER`、`MODEL_TIMEOUT_SECONDS`、`MODEL_MAX_RETRIES`、`MODEL_TEMPERATURE`、`MODEL_MAX_TOKENS` |
| 前端代理 | `frontend/.env` | 只放 `API_PROXY_TARGET`，改后重启 Vite |
| 容器宿主端口 | 运行 Compose 的终端 | `AGENT_HTTP_PORT` 默认 7777。不要更改容器内 Nginx 上游端口 |

后端配置按通用 YAML、环境 YAML、环境文件、进程变量的顺序覆盖。本机和 Compose 都使用 `SPRING_PROFILES_ACTIVE`，只接受 `dev`、`test`、`prod`。未设置时默认 `dev`，显式留空会报错。启动前在终端或部署环境选择环境，不要把选择器写入 `backend/app/config/<环境>.env`。

预检会显示终端选择的 `SPRING_PROFILES_ACTIVE`。如果终端、IDE 或 Compose 项目环境设置了 `APP_ENV`，即使同时指定了新变量，服务也会拒绝启动。先确认原环境，再从配置来源移除 `APP_ENV`。当前 PowerShell 可用 `Remove-Item Env:APP_ENV -ErrorAction SilentlyContinue`，Bash 可用 `unset APP_ENV`。选择正确环境后重新预检，启动后查看 `/api/health` 的 `profile`。生产设置见第 9 节。

## 3. 启动并确定初始基线

### 3.1 后端终端 A

如果刚才使用根 README 的 Compose 体验版本，先在该项目根目录执行 `docker compose down` 释放 7777。保留其他服务时，可按第 6 节使用替代端口。

```sh
cd backend
uv run --locked python -m app.main
```

看到 `Application startup complete` 后，在浏览器打开 [健康检查](http://127.0.0.1:7777/api/health)。本机开发预期如下。

```json
{"status":"ok","profile":"dev","provider":"local","auth_required":false}
```

访问 [Agent 注册列表](http://127.0.0.1:7777/agents) 核对 `brief` 与 `triage`。当 `provider` 为 `azure` 或 `auth_required` 为 `true` 时，先检查配置，不要继续执行离线演练。

### 3.2 前端终端 B

```sh
cd frontend
npm run dev
```

打开[调试台](http://127.0.0.1:5173/home/)。首次访问时 Vite 需要编译依赖，等右上角出现“开发环境 · 本地模型”再运行示例。若显示“重新连接”，先核对 [5173 的健康检查](http://127.0.0.1:5173/api/health)。

1. 选择“工单分诊”，保留样例，使用“AG-UI 流式”点击“运行 Agent”。
2. 确认“账号访问”“P1 · 紧急”“身份与权限组”。“JSON”应包含 `next_steps`，“事件流”应以 `RUN_FINISHED` 收尾。
3. 改成 `VPN 连接失败`，选择“HTTP JSON”。当前会得到“使用咨询 / P2 / 服务台”。记录请求 ID。这是本次练习要改的行为。
4. 切换“会议简报”，点击“填入示例”，用 Ctrl + Enter 运行，查看行动项。两个 Agent 的输入草稿互不覆盖。

### 3.3 第三个终端 C 执行可重复的验收

```sh
uv run --python 3.13 python -m tests smoke --port 5173
```

看到 `brief` 与 `triage` 两行通过，说明请求已从 Vite 代理到后端，离线 JSON 与 AG-UI 内容一致。此时没有要求构建静态页面，因此不加 `--check-page`。

## 4. 读懂并实现一条 Agent 链路

工单分诊已经随仓库提供。本节选取实际实现，建立从需求到代码的对应关系。无需重复粘贴现有类。第 5 节会在此基础上完成新的分诊需求。

```mermaid
flowchart LR
  UI["React 工作台"] --> NET["client.ts"]
  NET -->|JSON| API["api/router.py"]
  NET -->|SSE| SSE["Agno AG-UI"]
  API --> RUN["services/runs.py"]
  RUN --> AG["triage Agent"]
  SSE --> ST["ValidatedStreamAgent"]
  AG --> MODEL["本地规则或 Azure"]
  ST --> MODEL
  MODEL --> OUT["Triage 输出校验"]
  OUT --> VIEW["Zod 校验与结果组件"]
```

### 4.1 先定义输入与输出

[schemas/common.py](../backend/app/schemas/common.py) 的 `TextRequest` 和调试台按去除首尾空白后的正文计数，允许 1 至 6000 个 Unicode 码点。可在一段正好 6000 字的正文两端添加空格和换行，计数应保持 6000 且仍可提交。再加一个正文字符，调试台应禁用运行，直接调用 JSON 接口应返回 422。非法业务 ID 和额外字段也会被拒绝。工单请求 `TriageRequest` 加入 OpenAPI 样例。业务输出在 [schemas/triage.py](../backend/app/schemas/triage.py) 中定义。

```python
class Triage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    category: Category
    priority: Literal["P1", "P2", "P3"]
    team: str
    summary: str
    next_steps: list[str]
```

`Category` 的允许值来自[分诊规则表](../backend/app/resources/triage.json)的分类名，OpenAPI 和模型输出约束使用同一份枚举。`validate_decision` 核对处理组、非空摘要和一至三条有效建议。工单正文仅作为资料，处理组属于建议字段，不能当作权限或真实派单指令。

### 4.2 实现业务规则与模型适配

[domain/triage_rules.py](../backend/app/domain/triage_rules.py) 读取 `resources/triage.json`，检查字段和兜底规则。每个分类包含处理组 `team`、关键词列表 `keywords`、排查建议 `action`。分类名和字段名不能重复，只有最后一项的关键词列表为空。

[domain/triage.py](../backend/app/domain/triage.py) 中的 `classify_ticket` 按文件顺序选择第一个关键词匹配的分类。都未匹配时进入末项“使用咨询”。全员影响优先给 P1，局部失败给 P2，普通咨询给 P3。优先级独立于分类。该函数没有网络和 Agno 依赖，可单独测试。

[infrastructure/local.py](../backend/app/infrastructure/local.py) 将规则接到 Agno Model。复用基类的同步、异步和流式响应逻辑。

```python
@dataclass
class LocalTriageModel(LocalModel):
    id: str = "local-triage"
    name: str = "Local Triage"

    def render(self, text: str) -> Triage:
        return classify_ticket(text)
```

云端由 [infrastructure/models.py](../backend/app/infrastructure/models.py) 创建 `AzureOpenAI` 实例。工厂把同一份分类规则附加到 [prompts/triage.md](../backend/app/prompts/triage.md) 的通用指令后。云模型按指令生成结果，`Triage` 负责校验。模型对语义的判断可能与本地关键词匹配不同，生产接入仍需单独验收。

### 4.3 创建工厂并注册接口

[agents/triage.py](../backend/app/agents/triage.py) 负责分诊专属指令。[公共工厂](../backend/app/agents/factory.py) 按 ID 加载提示词并关闭遥测。普通运行让 Agno 解析结构化结果。AG-UI 专用实例保留原始文本分片，在完成事件前校验整段输出。

```python
def build_triage_agent(model: Model, *, streaming: bool = False) -> Agent:
    instructions = "\n".join(
        f"- {'、'.join(rule.keywords) or '其他问题'}归入「{name}」，"
        f"处理组为「{rule.team}」。{rule.action}"
        for name, rule in RULES.items()
    )
    return build_structured_agent(
        model,
        agent_id="triage",
        name="工单分诊助手",
        output_schema=Triage,
        streaming=streaming,
        extra_instructions=instructions,
    )
```

[agents/registry.py](../backend/app/agents/registry.py) 的 `AGENTS` 元组集中声明工厂、本地模型、业务请求类型和描述。工单分诊使用下面的注册项。

```python
AgentSpec(
    build_triage_agent,
    LocalTriageModel,
    TriageRequest,
    "建议工单分类、优先级、处理组及下一步，不执行真实派单。",
    operation="classify",
),
```

1. `build_registry` 调用 `build_model(settings, LocalTriageModel)`，创建普通和流式实例。每个注册项都要明确给出本地模型。重复 ID、路由冲突或两种实例的输出类型不一致会阻止启动。
2. [application.py](../backend/app/application.py) 将普通实例交给 `AgentOS.agents` 处理原生表单，流式实例交给 `AGUI` 处理 `/api/triage/agui`。`agents/streaming.py` 检查完成事件并校验输出。
3. [api/router.py](../backend/app/api/router.py) 依据注册项创建 `POST /api/triage`，`operation` 指定路由名称。`_handler` 绑定请求类型，`_run` 通过 `services/runs.py` 调用 `agent.arun`、检查完成状态、校验输出并记录耗时。

### 4.4 接入 React 调试台

1. [Vite 配置](../frontend/vite.config.ts) 从规则表提取分类名和处理组。[features/triage/contract.ts](../frontend/src/features/triage/contract.ts) 用这些分类名创建 Zod 枚举，并校验处理组是否匹配。只有通过校验的结果才能进入预览。
2. [features/triage/index.tsx](../frontend/src/features/triage/index.tsx) 使用 `export default defineAgent(...)` 绑定 ID、文案、示例、校验结构和展示组件。根据 `triage` 自动生成 `/api/triage` 和 `/api/triage/agui`。会议简报通过 `endpoints` 显式指定自定义路径。选择其他业务前缀时，同步[开发与预览代理](../frontend/README.md#自定义接口代理)、后端注册和平台样例。
3. [features/agents.ts](../frontend/src/features/agents.ts) 自动加载 `features/*/index.tsx` 的默认导出，目录名与 Agent ID 一致。选择器按 `order` 从小到大排序，同值按 ID 排序。修改现有分类无需新增菜单。
4. [useAgentRun.ts](../frontend/src/hooks/useAgentRun.ts) 控制请求、取消与迟到响应。`api/stream.ts` 解析 UTF-8 和 SSE，`OutputPanel.tsx` 提供预览、JSON 和事件视图。页面不存储令牌，不把模型内容当 HTML 执行。

新增第三个 Agent 时，按[从零开发文档摘要 Agent](从零开发文档摘要Agent.md)分步实现和验证。对照 [Agno AG-UI](https://docs.agno.com/agent-os/interfaces/ag-ui/introduction)、[Agno 结构输出](https://docs.agno.com/faq/structured-outputs)、[React TypeScript](https://react.dev/learn/typescript) 和 [Ant Design 配合 Vite](https://ant.design/docs/react/use-with-vite-cn/) 的官方说明，同时核对已安装版本的类型和行为。

## 5. 开发练习 · 新增网络连接分类

### 5.1 先加测试，确认原来的规则确实不满足需求

请在第 1 节创建的练习分支执行。补丁基于当前开发包，`git apply --check` 会先确认上下文是否匹配。补丁内的文件可以直接打开阅读。

```sh
git status --short --branch
git apply --check examples/triage/01-tests.patch
git apply examples/triage/01-tests.patch
git diff --stat
```

测试补丁增加后端参数化用例、前端契约用例，并把 VPN 作为[浏览器验收](../frontend/tests/previewCases.ts)的第一条分诊样例。分别执行两个命令块，保留失败输出。

```sh
cd backend
uv run --locked pytest -q "tests/test_triage.py::test_classification[vpn]"
```

```sh
cd frontend
npm test -- tests/contracts.test.ts -t VPN
```

**此时两条新增用例都应失败。** 后端仍返回“使用咨询 / P2 / 服务台”，前端枚举尚未接纳“网络连接”。如果是导入失败、找不到用例或连接失败，先修复环境，再判断业务行为。不要修改期望值或放宽超时。

### 5.2 改实现

手写实现与应用补丁任选其一。

**手写实现** 在 [triage.json](../backend/app/resources/triage.json) 中将下面这项插入“支付结算”与“系统故障”之间。保留末尾逗号，保证下一项仍是合法的 JSON。按此顺序，“VPN 报错”会优先进入网络运维组。

```text
  "网络连接": {
    "team": "网络运维组",
    "keywords": ["VPN", "vpn", "内网", "断网"],
    "action": "核对 VPN 网关状态与内网连通性，记录报错时间。"
  },
```

在 [features/triage/index.tsx](../frontend/src/features/triage/index.tsx) 中把 `example` 改成 `'VPN 连接失败'`，让调试台预填新工单。已有的“失败”规则会给出 P2。后端枚举、模型指令和前端契约都从规则表生成。

**使用补丁** 跳过手写步骤，在根目录执行以下命令。

```sh
git apply --check examples/triage/02-implementation.patch
git apply examples/triage/02-implementation.patch
git diff --check
git diff --stat
```

两份补丁合计修改 5 个文件，分别是后端分类测试、前端契约测试、页面验收样例、分诊规则表和调试台示例。`triage` 的 ID、调用地址、权限和依赖不变。

### 5.3 复验受影响文件

```sh
cd backend
uv run --locked pytest -q tests/test_triage.py
uv run --locked ruff check tests/test_triage.py
uv run --locked black --check tests/test_triage.py
```

```sh
cd frontend
npm run typecheck:tests
npm test -- tests/contracts.test.ts tests/agents.test.ts
npm run build
```

前两条新增用例应转为通过。由于分类既用于 HTTP 也用于流式输出，还需按第 7 节执行工单接口与联调检查。`npm run build` 会先检查 TypeScript，然后生成 `frontend/dist`。

检查云端请求时，在 `backend/` 运行 `uv run --locked pytest -q tests/test_azure.py::test_azure_receives_triage_rules_and_category_enum`。该用例使用模拟传输，检查 Azure SDK 请求体的分类枚举与提示词是否包含新增规则。它无需真实密钥，实际模型效果按第 9 节另验。

**重启后端与 Vite。** 规则表在后端启动和前端构建时读取。在终端 A 和 B 分别按 Ctrl+C。终端 A 在 `backend` 重新执行 `uv run --locked python -m app.main`，终端 B 在 `frontend` 重新执行 `npm run dev`。刷新页面并点击“填入示例”，确认输入是 `VPN 连接失败`。

## 6. 调试与定位

### 6.1 先绕开页面确认业务接口

**PowerShell**

```powershell
$base = "http://127.0.0.1:7777"
$body = @{ text = "VPN 连接失败"; biz_id = "demo-001" } | ConvertTo-Json -Compress
$reply = Invoke-WebRequest -UseBasicParsing -Method Post -Uri "$base/api/triage" `
    -ContentType "application/json; charset=utf-8" `
    -Headers @{ "X-Correlation-ID" = "vpn-debug-001" } `
    -Body ([Text.Encoding]::UTF8.GetBytes($body))
$reply.StatusCode
$reply.Headers["X-Correlation-ID"]
[Text.Encoding]::UTF8.GetString($reply.RawContentStream.ToArray()) | ConvertFrom-Json
```

**Bash**

```bash
curl -i http://127.0.0.1:7777/api/triage \
  -H 'Content-Type: application/json' \
  -H 'X-Correlation-ID: vpn-debug-001' \
  --data-binary @- <<'JSON'
{"text":"VPN 连接失败","biz_id":"demo-001"}
JSON
```

预期 HTTP 200、请求 ID 为 `vpn-debug-001`，练习完成后的正文如下。

```json
{
  "category": "网络连接",
  "priority": "P2",
  "team": "网络运维组",
  "summary": "VPN 连接失败",
  "next_steps": ["核对 VPN 网关状态与内网连通性，记录报错时间。"]
}
```

同一条请求发往 `http://127.0.0.1:5173/api/triage` 可检查 Vite 代理。两次结果应一致。要看原生 AgentOS 路径，可在 [Swagger](http://127.0.0.1:7777/docs) 中展开 `POST /agents/{agent_id}/runs`，设 `agent_id=triage`、表单字段 `message=VPN 连接失败`、`stream=false`，核对返回对象的 `content`。

### 6.2 调试流式请求

在页面选择“AG-UI 流式”，点“请求示例”可复制完整协议。用开发者工具 Network 查找 `POST /api/triage/agui`，查看事件响应。以下命令适用于 Bash，`-N` 关闭 curl 输出缓冲。

```bash
curl -N http://127.0.0.1:7777/api/triage/agui \
  -H 'Content-Type: application/json' \
  -H 'Accept: text/event-stream' \
  --data-binary @- <<'JSON'
{"threadId":"training","runId":"vpn-001","messages":[{"id":"m1","role":"user","content":"VPN 连接失败"}],"state":{},"tools":[],"context":[],"forwardedProps":{}}
JSON
```

先确认响应类型为 `text/event-stream`。首个事件应是 `RUN_STARTED`，按顺序拼接 `TEXT_MESSAGE_CONTENT` 中的 `delta`。短 JSON 可以只有一个分片。`RUN_FINISHED` 后解析完整 JSON，与相同输入的本地 HTTP 结果比对。`RUN_ERROR`、缺少内容或完成事件、结构不符都算失败。SSE 可能已返回 HTTP 200，不能只靠状态码判断。点击“停止运行”会终止浏览器接收，不能由此推断云端计费已停止。

### 6.3 设置断点与追踪请求

- **后端断点** 将 IDE 解释器设为 `backend/.venv` 中的 Python，启动模块为 `app.main`，工作目录为 `backend`，环境 `SPRING_PROFILES_ACTIVE=dev`。先停止同端口已有进程。在 `api/router.py` 的 `_run`、`services/runs.py` 的 `agent.arun` 和 `domain/triage.py` 的 `classify_ticket` 设置断点。流式调用的断点设在 `agents/streaming.py`。
- **热更新** 调试 Python 文件可改用 `uv run --locked uvicorn app.main:app --reload --host 127.0.0.1 --port 7777 --no-access-log`。编辑配置和 Markdown 提示词后主动重启。
- **前端断点** 依次查看 `Workbench.tsx` 的 `submit`、`client.ts` 的 `runAgent`、`stream.ts` 的 `accept` 和 `defineAgent.tsx` 的 `decode`。检查实际 URL、请求体、事件顺序和 Zod 字段。
- **请求日志** 使用页面底部的复制按钮取得完整请求 ID。在后端终端或 `docker compose -p agno-training logs --tail 100 agent` 中寻找同一 `correlation_id`。业务 JSON 成功时可看到 `model` 和 `request` 两类事件。不要记录真实工单、凭据或全部输出。
- **端口冲突** 若 7777 在用，后端终端在启动前设置 `$env:AGENT_PORT="18778"` 或 `export AGENT_PORT=18778`。把 `frontend/.env` 改为 `API_PROXY_TARGET=http://127.0.0.1:18778` 并重启 Vite。手工请求改到 18778，页面仍使用 5173。

## 7. 测试与复核

按改动范围选择。第 5 节已经测过的文件在代码未变时不用重跑。下面针对分诊的实际接口和新页面构建补充验证。

从 `backend/` 传入 `tests/` 下的具体文件，pytest 会加载 [tests/pytest.ini](../backend/tests/pytest.ini)。需要分支覆盖率时在所选文件前加 `--cov --cov-report=term-missing`，统计范围见 [tests/.coveragerc](../backend/tests/.coveragerc)。

```sh
cd backend
uv run --locked pytest -q tests/test_triage_api.py tests/test_ui_assets.py
```

`test_triage_api.py` 校验业务 JSON、原生表单和 AG-UI 三条路径，同时覆盖 401、422、502、异常脱敏、无效结构与提前终止。`test_ui_assets.py` 检查重定向、生产入口和分块，它要求 `frontend/dist` 已完成构建。

### 7.1 从根目录进行平台验收

完成两份练习补丁并重启后端后，在根目录执行以下命令。它先检查测试边界，核对 `/agents` 与[验收样例](../tests/integration/smoke.py)中的 `SAMPLES`，逐个验证 HTTP JSON 和 AG-UI。React 联调用例再核对前端 ID 与 OpenAPI 路径，通过 Vite 运行示例。初始版本去掉 `--exercise`。对容器运行时把端口改为实际映射端口并加 `--check-page`。

```sh
uv run --python 3.13 python -m tests platform --port 5173 --exercise
```

只定位前端联调问题时，可单独运行下方等效的组件步骤。已通过整体验收且没有相关改动时，直接复用结果。

保持终端 A、B 运行。以下用例在 jsdom 中渲染真正的 React 组件，向本机服务发送 HTTP 请求。不会打开可见浏览器。指定 `TRIAGE_EXERCISE=1` 会核对练习后的默认样例和处理组。

**PowerShell**

```powershell
cd frontend
$env:AGENT_TEST_PORT = "5173"
$env:TRIAGE_EXERCISE = "1"
npm test -- tests/Workbench.live.test.tsx
Remove-Item Env:AGENT_TEST_PORT, Env:TRIAGE_EXERCISE
```

**Bash**

```bash
cd frontend
AGENT_TEST_PORT=5173 TRIAGE_EXERCISE=1 npm test -- tests/Workbench.live.test.tsx
```

没有设置 `AGENT_TEST_PORT` 时该用例会跳过。测试初始版本时只设置端口，去掉 `TRIAGE_EXERCISE`。除联调外，手工确认 390 像素宽屏幕下没有横向溢出，切换 Agent 后草稿仍然保留，超长输入不能提交，停止后不显示成功。

### 7.2 按问题补测

| 场景 | 在对应目录执行 | 通过条件 |
| --- | --- | --- |
| 修改分诊规则表 | backend · `uv run --locked pytest -q tests/test_triage.py`，frontend · `npm test -- tests/contracts.test.ts` | 核对枚举、关键词、处理组、模型指令和前端校验 |
| 修改公共工厂 | backend · `uv run --locked pytest -q --cov --cov-report=term-missing tests/test_agent.py tests/test_triage.py` | 普通与流式实例的提示词、输出类型和遥测设置一致，按所选用例报告覆盖率 |
| 修改后端注册 | backend · `uv run --locked pytest -q tests/test_registry.py` | 三种调用入口可用，冲突会阻止启动 |
| 修改前端注册 | frontend · `npm test -- tests/agents.test.ts` | 默认顺序、默认路径与自定义路径符合约定 |
| 修改环境预检 | 根目录 · `uv run --python 3.13 python -m tests check tests.scaffold.test_environment` | 识别工具缺失、版本错误和环境冲突，有 Compose 时核对变量传递 |
| 调整配置 | backend · `uv run --locked pytest -q tests/test_config.py` | 环境隔离、错误参数、覆盖顺序 |
| 修改云端适配 | backend · `uv run --locked pytest -q tests/test_azure.py` | 使用模拟传输检查 SDK、重试、序列化和生产探测 |
| 修改前端协议 | frontend · `npm test -- tests/stream.test.ts` | 多字节分片、CRLF、异常、中断 |
| 修改调试台交互 | frontend · `npm test -- tests/Workbench.test.tsx` | 令牌、取消、快捷键、错误、草稿、事件 |
| 修改镜像脚本 | 根目录 · `uv run --python 3.13 python -m tests check tests.packaging.test_build tests.packaging.test_docker_archive` | 构建失败跳过导出，验证 legacy 格式与旧包保留 |
| 修改边界检查 | 根目录 · `uv run --python 3.13 python -m tests check tests.governance.test_boundaries` | 拒绝、超时、无交互、跨目录移动和单次批准 |
| 修改独立服务生成或忽略规则 | 根目录 · `uv run --python 3.13 python -m tests check tests.scaffold.test_template` | 新副本包含三处测试目录和两个团队钩子，排除本机资料、个人配置、凭据与已安装的依赖 |
| 修改冒烟检查 | 根目录 · `uv run --python 3.13 python -m tests check tests.integration.test_smoke` | 缺少 Agent 或样例、流式错误、重复标志或缺少 VPN 网关建议时不能通过 |

失败时记录命令、文件、用例名和请求 ID。先复现失败点，再定点修改并复验对应文件。只因依赖关系明确时扩大范围，保留原始断言与超时。

## 8. 部署和冒烟

### 8.1 在独立端口验证练习版本

Docker 使用根目录作为构建上下文。独立检查阶段验证允许进入镜像的源码，发现越界立即停止。Node 阶段执行 `npm ci`、TypeScript 检查和 Vite 构建，从 `triage.json` 提取分类及处理组。运行阶段带有 Python 依赖、后端代码、提示词、非敏感 JSON 与 YAML 资源、Nginx 和构建好的页面。新增资源按[后端约定](../backend/README.md)放入 `backend/app/resources/`，例如 `knowledge/terms.json`，在容器内检查 `/app/app/resources/knowledge/terms.json`。开发机的 `.env`、`node_modules` 和虚拟环境不进入镜像。

新增资源时，按[资源交付范围](../README.md#资源交付范围)检查文件名和类型。运行 `git status --short --untracked-files=all`，找不到文件时用 `git check-ignore -v --no-index -- <文件路径>` 查看命中的规则。若非敏感规则文件误用 `rules.environment.json`，可改成 `rules.json` 并更新引用。真实配置始终留在本机。检查已跟踪的文件时用 `git ls-files -ci --exclude-standard`，新增忽略规则不会自动取消已跟踪文件。

前端文案、图标等[业务资源](../frontend/README.md#业务资源)要在容器页面核对实际显示。若添加了 `frontend/public/guide/brand.svg`，部署后访问 `/home/guide/brand.svg` 核对内容。测试夹具按[测试数据交付说明](../tests/README.md#测试数据交付)检查独立副本，禁止放进运行镜像。

先在验收机按[浏览器准备说明](../tests/README.md#本机平台验收)安装前端依赖。已安装 Chrome 或 Edge 时可直接验收，否则在 `frontend/` 执行 `npx playwright-core install chromium`，再回到根目录。浏览器只在验收机运行。

在根目录选择一个空闲端口，下面使用 18777。项目名 `agno-training` 用于隔离练习容器。

**PowerShell**

```powershell
$env:SPRING_PROFILES_ACTIVE = "dev"
$env:AGENT_HTTP_PORT = "18777"
```

**Bash**

```bash
export SPRING_PROFILES_ACTIVE=dev
export AGENT_HTTP_PORT=18777
```

**在同一终端继续**

```sh
uv run --python 3.13 python scripts/check_env.py --require-docker
docker compose -p agno-training config --quiet
docker compose -p agno-training up --build --wait --wait-timeout 100
docker compose -p agno-training ps
uv run --python 3.13 python -m tests platform --port 18777 --check-page --exercise
```

初始主分支版本去掉 `--exercise`。`config --quiet` 只检查编排配置。容器应为 healthy，健康接口应返回 `profile=dev`。练习版本应通过简报、全公司登录故障、VPN 分诊和页面资源校验。浏览器会打开[容器调试台](http://127.0.0.1:18777/home/index.html)，对每条页面样例运行两种调用，核对业务文案、JSON 和完成事件。VPN 预览应显示“网络连接”“P2 · 优先”“网络运维组”及网关排查建议。可停掉 Vite 后手动复核页面布局。离线机仅做接口和静态文件检查时，用 `smoke` 替换 `platform`，单独记录尚未做浏览器验收。

| 观察点 | 预期 |
| --- | --- |
| `docker compose -p agno-training ps` | 服务为 healthy，宿主端口 18777 映射到容器 80 |
| `/`、`/home` | 跳转到 `/home/index.html`，入口脚本与样式可以加载 |
| `/api/health` | 使用 local、免令牌，供自动化冒烟验证 |
| `/api/triage/agui` | Nginx 关闭代理缓冲，接收逐段事件和完成标记 |
| `docker compose -p agno-training logs --tail 100 agent` | 可通过请求 ID 追踪。启动异常时排查配置、端口、上游和进程退出状态 |

Nginx 和 AgentOS 由 `deploy/entrypoint.sh` 管理。任一主进程意外退出时容器也会退出。停止时先发送 TERM，最多等待 5 秒后清理未响应进程。Compose 留出 12 秒停止宽限时间。

### 8.2 导出离线部署镜像

在装有 Docker、uv 和 Python 3.13 的构建机使用 Bash 或 Git Bash。当前上传平台要求制作端 Docker Server ≥ 1.11.2、标准 legacy Docker archive、顶层含 `manifest.json`。本项目的多阶段构建使用现代 Docker 环境。用户指定新打包方式时，按[打包准则](Docker打包准则.md)切换方法并更新验证条件。

在项目根目录整段执行。`&&` 使任一步失败后停止，最后一步会将本地构建的镜像 ID 与 TAR 中的镜像 ID 比对。

```bash
bash build_.sh dist &&
image_id=$(docker image inspect agno-starter:latest --format '{{.Id}}') &&
uv run --python 3.13 python scripts/docker_archive.py verify dist/agno-starter.tar --tag agno-starter:latest --image-id "$image_id"
```

整段命令退出码为 0 且最终报告显示 `"validation": "passed"` 后，只上传 `dist/agno-starter.tar`。保留同目录下的 `agno-starter.tar.sha256` 和 `agno-starter.tar.verification.json`，交接时记录 Git 提交号，核对镜像 ID、目标架构和校验值。任何一步失败均停止交付，磁盘上可能保留了旧包。处理方法见[打包准则](Docker打包准则.md)。

在兼容 `linux/amd64` 的目标机器进入存放 TAR 的目录，核对摘要后在另一个本地端口验证离线镜像。若有同名旧镜像需保留，先为其单独打标签。

```bash
docker load -i agno-starter.tar &&
docker run -d --name agno-training-offline -p 127.0.0.1:18779:80 -e SPRING_PROFILES_ACTIVE=dev agno-starter:latest &&
docker inspect --format '{{.State.Health.Status}}' agno-training-offline
```

重复最后一条检查，等状态从 `starting` 变为 `healthy`。在同机、与镜像版本匹配的源码根目录按下表选一条命令。摘要练习的源码应已包含 `summary` 的验收样例。

| 镜像内容 | 接口和静态资源验收 |
| --- | --- |
| 初始版本、文档摘要或日常业务版本 | `uv run --python 3.13 python -m tests smoke --port 18779 --check-page` |
| 已完成两份 VPN 练习补丁的版本 | `uv run --python 3.13 python -m tests smoke --port 18779 --check-page --exercise` |

需要自动操作部署页面时，按[浏览器准备说明](../tests/README.md#本机平台验收)将所选命令的 `smoke` 换为 `platform`。若目标机只带镜像，可打开 [18779 调试台](http://127.0.0.1:18779/home/index.html) 手动验证。完成后仅停止并移除本次创建的容器。

```sh
docker stop agno-training-offline
docker rm agno-training-offline
```

## 9. 接入 Azure 与生产交付

当前练习不需要云端。接入真实模型前，先让团队提供专用测试资源、支持结构化输出的部署、访问范围和测试额度。此处是部署说明，本开发包的自动化测试使用模拟 Azure 传输。

1. 先在独立开发配置中将 `MODEL_PROVIDER` 改为 `azure`，填写下表中的四个 Azure 配置。只使用批准的合成样本。
2. 生产通过运行平台的密钥管理能力注入变量。使用本仓库 Compose 时，可在受控机器上由密钥管理流程生成 `backend/app/config/prod.env`。Compose 从选定的 `env_file` 读取凭据，宿主终端的任意 Azure 变量不会自动注入本文件定义的容器。
3. 将 `SPRING_PROFILES_ACTIVE` 设为 `prod`，并设置独立的 `AGENT_API_KEY`。禁止把真实值填入 `*.env.example`、Git、前端变量或命令历史。
4. 先用 `docker compose -p agno-prod config --quiet` 检查编排，再由目标环境执行部署。保留上一版镜像的固定标签或摘要。默认端口只绑定宿主回环地址，外部接入由团队在受控网关配置 TLS、身份、访问范围与限流。
5. 生产启动时会检查 Azure 的 `/openai/models` 连接与权限。该检查不执行推理。上线验收仍需在获准环境中验证实际部署名、结构化响应和流式事件。生产关闭 `/docs`、`/openapi.json`，不要用离线冒烟脚本向云模型发送请求。

| 字段 | 说明 |
| --- | --- |
| `AZURE_OPENAI_ENDPOINT` | 资源 HTTPS 地址，不包含业务路径或密钥 |
| `AZURE_OPENAI_DEPLOYMENT_NAME` | 资源中实际创建的部署名 |
| `AZURE_OPENAI_API_VERSION` | 与所用部署兼容的 API 版本，样例为 `2024-10-21` |
| `AZURE_OPENAI_API_KEY` | 服务端访问 Azure 的密钥 |
| `AGENT_API_KEY` | 调用本服务的独立令牌。生产至少 32 个字符，前端仅在内存中临时使用 |

健康检查公开。业务 API、原生 AgentOS 和 AG-UI 共用 `Authorization: Bearer <服务令牌>`。调试台出现“服务令牌”输入框时，只填本服务的令牌，不填 Azure 密钥。生产共享服务还应按业务补充用户身份、权限、审计和数据保护。当前脚手架没有用户目录、持久会话或自动派单能力。

## 10. 收尾、回退与常见故障

### 10.1 交付或回退

- 练习完成后运行 `docker compose -p agno-training down`。使用 PowerShell 时用 `Remove-Item Env:AGENT_HTTP_PORT, Env:SPRING_PROFILES_ACTIVE` 清理刚才设置的值，Bash 使用 `unset AGENT_HTTP_PORT SPRING_PROFILES_ACTIVE`。若原来已有自定义值，恢复原值。
- 要保留练习成果，检查 `git diff --check` 和 `git diff --stat`。在练习分支只暂存这 5 个文件，依次运行 `git diff --cached --check` 和 `git diff --cached --stat`。第一条应无报错，第二条应只列出本次练习文件。确认没有本机配置后提交。团队合并请求写明需求、接口兼容性、测试范围、未覆盖范围和回退方式。
- 仅想撤销补丁时，先停止本次后端和 Vite，确认这 5 个文件没有暂存或其他改动。使用下面的反向检查和反向应用命令。若检查失败，保留文件并逐处对照差异。
- 已部署版本出现问题时，切回上一次通过验收的镜像和配套配置，重新检查健康、鉴权和业务请求。生产回退不应切换到 local。开发练习可回到 `main` 使用原来版本，再次部署并执行不带 `--exercise` 的冒烟命令。

```sh
git apply -R --check examples/triage/02-implementation.patch examples/triage/01-tests.patch
git apply -R examples/triage/02-implementation.patch examples/triage/01-tests.patch
git status --short
```

#### 恢复本机基线

两条练习都适用。若已提交成果，跳过反向命令，停止两端后执行 `git switch main`。切换分支或撤销补丁会恢复源码，Git 忽略的 `frontend/dist/` 仍可能包含练习页面。确认已回到基线源码，再从根目录重建本地页面。

```sh
cd frontend
npm run build
cd ..
```

构建成功后按第 3.1 节重启后端。在另一个终端从根目录执行以下命令，端口替换为实际后端端口。验收浏览器的准备步骤见[本机平台验收](../tests/README.md#本机平台验收)。

```sh
uv run --python 3.13 python -m tests platform --port 7777 --check-page
```

默认基线下，`/agents` 与页面都应只有工单分诊、会议简报，工单示例应恢复为账号访问问题。继续本地开发时再启动 Vite。若通过容器查看页面，从基线重新执行第 8.1 节的构建和验收，去掉 `--exercise`。

### 10.2 常见故障速查

| 现象 | 优先检查 |
| --- | --- |
| `ModuleNotFoundError: app` | 当前目录应为 `backend`。用 `uv run --locked python -m app.main` 按包启动 |
| 端口占用或页面显示旧服务 | 查本机监听和 `docker compose ps`。确认前端代理与实际启动的后端属于同一个副本 |
| `npm ci` 或 Vitest 启动失败 | 检查 uv、Python 3.13、Node 版本、npm 源和锁文件。使用项目声明的 22.x 或 24.x 版本 |
| 5173 页面离线 | 先直连后端 `/api/health`，再访问 5173 的同一路径。改 `frontend/.env` 后重启 Vite |
| 自定义接口在容器可用、经 5173 返回 404 或 HTML | 对照[自定义接口代理](../frontend/README.md#自定义接口代理)核对业务前缀，重启 Vite，执行 `npm test -- tests/agents.test.ts` 和 `platform --port 5173` |
| 7777 的页面 404，接口正常 | 本地调试先用 5173。要由 FastAPI 提供页面，完成 `npm run build` 后重启后端 |
| 401、422、502 | 分别核对服务令牌、业务请求字段、模型和上游状态。Nginx 502 还要查看容器内后端是否启动 |
| 请求返回 200 但没有结果 | 查 `RUN_ERROR`、末尾 `RUN_FINISHED` 和 `X-Correlation-ID`。再查前端输出契约 |
| VPN 仍然走服务台 | 确认两个补丁在同一分支，重启后端和 Vite。容器部署需要重新构建，检查代理目标是否正确 |
| 联调用例显示 skipped | 设置 `AGENT_TEST_PORT` 后在同一终端执行，确认这是本机免令牌 local 服务 |
| 调试台入口标识或挂载节点不匹配 | 确认访问的是当前版本的 `/home/index.html`，核对 [index.html](../frontend/index.html) 的 `application-name` 与 `#root`，重新构建前端或容器 |
| 静态资源正常但浏览器验收失败 | 核对本机浏览器能启动，检查目标端口、页面可选 Agent 数量及默认示例，再从当前分支重建镜像 |
| Node 报 `out of memory` 或浏览器测试进程异常退出 | 单独复验失败文件，检查系统可用内存和虚拟内存。在 Windows 任务管理器的“性能 → 内存”中查看已提交量是否接近上限。释放资源后再执行 `platform --check-page` |
| Docker 构建写入失败，提示 `no space left on device` 或 `read-only file system` | 检查 Docker 数据盘和宿主机剩余空间。先记录 `docker ps` 中的服务，排除存储故障并确认影响范围后再重启引擎。核对原服务状态后重试构建 |
| 生产启动被拒绝 | 检查环境选择器、Azure HTTPS 地址、密钥、部署名、服务令牌长度和模型列表探测权限 |

可通过[项目文件树](../README.md#项目文件树)查看各目录的用途。需要整套独立服务时可从根目录执行 `uv run --python 3.13 python scripts/new_service.py data-review`，然后进入 `services/agent-data-review-service`。生成器按清单复制源码、依赖锁、样例、测试、项目文档和部署脚本。工具配置只包含团队共享的 `.codex/hooks.json` 和 `.githooks/pre-commit`，启用方法见[测试工作包说明](../tests/README.md)。

父仓库忽略根目录的 `services/` 和 `cache/`，业务包中的同名目录可正常提交。试运行可以留在生成目录。独立开发时从[独立服务初始化](从零开发文档摘要Agent.md#独立服务初始化)第 2 步开始，迁出完整目录后再建库、安装依赖和部署。
