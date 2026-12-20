# 中航 Agent 开发包

从一段会议记录开始，跑通 **Agent 注册、结构化响应、AG-UI 事件流和网页调试**。默认示例在本机按规则整理文字，无需模型密钥、数据库或 Node.js。要获得大模型的语义归纳能力，请配置 Azure OpenAI。

[项目文件树](PROJECT_TREE.md) · [团队与 Harness 协作规范](AGENTS.md) · [原始规范索引](documents/README.md)

```text
agnoTemp/
├── AGENTS.md              # 协作与代码规范
├── README.md              # 技术基线与上手指南
├── PROJECT_TREE.md        # 逐文件说明
├── compose.yaml           # 一键启动
├── scripts/               # 服务生成、冒烟检查
├── documents/             # 原始资料与选型说明
└── zhonghang-service/
    └── agent-aaa-service/ # 初始化项目
        ├── basic-service/ # Python 工程、配置、提示词和测试
        └── web/           # 调试页和 Nginx
```

## 1. 首次启动

两种方式任选一种。首次安装需要访问依赖源或使用已有的镜像与依赖缓存。下文默认从仓库根目录执行，单独标注工作目录的部分除外。

### 方式 A · Docker Compose

准备 Docker 与支持可选 `env_file` 的 Compose 2.24 及以上版本。可选配置的行为见 [Compose 文档](https://docs.docker.com/reference/compose-file/container-spec/)。

```bash
docker compose up --build --wait
```

打开 [调试页](http://127.0.0.1:7777/home/index.html)，保留示例文字，单击「运行 Agent」。预期看到一段摘要和三条行动项。切换「JSON」查看对象，切换「事件流」查看分片。还可以选择「HTTP JSON」模式对比非流式结果。

```bash
docker compose ps
docker compose logs -f agent
docker compose down
```

上面三条分别用于查看状态、跟踪日志和停止项目。退出日志跟踪用 Ctrl+C。宿主机默认只监听 `127.0.0.1:7777`。端口占用时，先在 PowerShell 执行 `$env:AGENT_HTTP_PORT="17777"`，或在 Bash 执行 `export AGENT_HTTP_PORT=17777`，再启动并改用新端口访问。

### 方式 B · 本地开发

安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)。以下命令使用项目指定的 Python 3.13 和独立虚拟环境。

```bash
cd zhonghang-service/agent-aaa-service/basic-service
uv sync --locked
uv run --locked python app/main.py
```

打开同一个[调试页](http://127.0.0.1:7777/home/index.html)或 [OpenAPI 文档](http://127.0.0.1:7777/docs)。本机直连时 `/` 是 AgentOS 元信息，容器的 `/` 经 Nginx 跳转至调试页。日常修改 Python 代码时也可以在上述目录执行下列热重载命令。

```bash
uv run --locked uvicorn main:app --app-dir app --host 127.0.0.1 --port 7777 --reload --reload-dir app
```

热重载命令的监听地址和端口由命令行决定。配置文件与提示词变更后请重启。团队使用 Conda 时也可以在全新的 Python 3.13 环境中执行 `python -m pip install -r requirements.txt` 和 `python app/main.py`。该导出文件只包含运行依赖。

### 确认安装成功

等到 Compose 显示 `Healthy` 或本地终端出现 `Uvicorn running` 后，另开终端，从仓库根目录检查。已有 Python 3.13 环境时可直接执行 `python scripts/smoke.py`。

```bash
uv run --python 3.13 scripts/smoke.py
```

脚本检查健康状态、Agent 注册、简报内容和 AG-UI 分片重组。端口变化时增加 `--port 17777`。它只向本机未启用令牌的 local 示例发起生成请求。只安装了 Docker 时，可以从调试页执行上述验收，并访问 [健康接口](http://127.0.0.1:7777/api/health) 确认 `status=ok`。

## 2. 技术基线与模块边界

| 层次 | 当前实现 | 约定 |
| --- | --- | --- |
| 运行环境 | Python 3.13、uv | 每个服务有独立的 pyproject.toml 与 uv.lock |
| Agent | Agno 2.5.5、AgentOS | 工厂负责组装，业务按职责拆分，多 Agent 通过 Team 编排 |
| 服务 | FastAPI、Uvicorn、Pydantic 2 | HTTP 入口校验输入，服务层验证结构化结果 |
| 模型 | local、Azure OpenAI | local 只识别显式标记，Azure 使用部署名、限次重试和超时 |
| 流式接入 | AG-UI、SSE | 同一业务 Schema，分片逐条转发，完整内容在结束前校验 |
| 网页 | HTML、CSS、JavaScript | 同源、无构建步骤，便于内网调试。业务前端可直接对接 API |
| 容器 | Nginx + AgentOS | 容器仅对外提供 80 端口，内部上游固定为 127.0.0.1:7777 |

```text
调试页或调用方
  ├─ POST /api/briefs ── FastAPI ── 服务层 ── brief Agent ── Brief 对象
  ├─ POST /agui ──────── AG-UI ──── 流式 Agent ──────────── SSE 事件
  └─ /agents/* ──────── AgentOS 原生接口
                         └─ 共用模型工厂、Markdown 提示词和数据结构
```

示例不持久化会话，不依赖外部数据服务。生产业务如需用户系统、权限分层、数据库、任务队列、知识库或审计存储，应在具体服务中设计并验证。

## 3. 配置项目

基线目录为 [basic-service/app](zhonghang-service/agent-aaa-service/basic-service/app)。配置从模块位置定位，切换工作目录不会改变配置来源。

| 环境 | 环境变量 SPRING_PROFILES_ACTIVE | 非敏感覆盖 | 可选凭据文件 |
| --- | --- | --- | --- |
| 开发 | `dev`，默认 | `resources/application-dev.yml` | `config/dev.env` |
| 测试 | `test` | `resources/application-test.yml` | `config/test.env` |
| 生产 | `prod` | `resources/application-prod.yml` | `config/prod.env` 或部署平台注入 |

本地进程配置优先级从高到低为 **进程变量 → 当前环境的 .env → 环境 YAML → application.yml**。只读取所选环境，不向其他环境写入变量。本地兼容旧的 `APP_ENV=development|testing|prod`，两个选择器冲突时启动失败。Compose 请始终用 `SPRING_PROFILES_ACTIVE=dev|test|prod`，通过选中的 env 文件注入值。宿主机上任意同名变量不会自动传入容器。

### 接入 Azure OpenAI

1. 在 `basic-service` 目录，用 PowerShell 执行 `Copy-Item app/config/dev.env.example app/config/dev.env`，或用 Bash 执行 `cp app/config/dev.env.example app/config/dev.env`。如已有配置，直接编辑现有文件。
2. 设置 `MODEL_PROVIDER=azure`，填写下表中的四项。使用支持 Chat Completions、结构化输出与本模板参数的部署。不要填写模型产品名代替部署名。
3. 重启本地进程，或在仓库根目录执行 `docker compose up -d --force-recreate --wait`。确认健康接口的 `provider` 为 `azure` 后，用非敏感样例验证。真实推理可能产生费用。

| 变量 | 含义 |
| --- | --- |
| AZURE_OPENAI_ENDPOINT | Azure 资源的 HTTPS 地址，如 `https://<资源名>.openai.azure.com` |
| AZURE_OPENAI_DEPLOYMENT_NAME | 实际部署名，同时用于 Agno 的 id 和 azure_deployment |
| AZURE_OPENAI_API_VERSION | 部署支持的 API 版本，样例为 `2024-10-21` |
| AZURE_OPENAI_API_KEY | Azure 资源密钥，仅保存在服务端 |
| AGENT_API_KEY | 调用本服务的 Bearer 令牌，与 Azure 密钥分开。生产必填，至少 32 位随机字符 |
| AGENT_HOST、AGENT_PORT | 本地启动监听地址与端口，默认 127.0.0.1 和 7777 |
| AGENT_HTTP_PORT | Compose 宿主机映射端口，默认 7777 |
| MODEL_TIMEOUT_SECONDS、MODEL_MAX_RETRIES | 模型请求超时和 SDK 最大重试次数，默认 30 秒和 2 次，测试默认 0 次重试 |
| MODEL_TEMPERATURE、MODEL_MAX_TOKENS | 默认 0.2 和 1200 |
| AGENT_LOG_LEVEL | DEBUG、INFO、WARNING 或 ERROR |

仅提交 `*.env.example`。生产模式拒绝 local、缺少凭据或未配置服务令牌的启动，并在启动阶段访问 [Azure 模型列表](https://learn.microsoft.com/zh-cn/rest/api/azureopenai/models/list?view=rest-azureopenai-2024-10-21) 验证资源连通性与权限。该检查不代表部署推理一定成功。生产关闭交互文档。健康检查与调试页静态资源可公开读取，业务调用带 `Authorization: Bearer <服务令牌>`。上线前应在网关配置 HTTPS、访问控制、限流并按需关闭调试页。

## 4. 接口契约

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/health` | 进程状态、环境、模型类型、Agent ID 和是否需要令牌，不调用模型 |
| GET | `/health`、`/agents` | AgentOS 健康状态与 Agent 列表 |
| GET | `/api/hello` | 兼容原有连通性示例 |
| POST | `/api/briefs` | JSON 请求，返回类型化的简报 |
| POST | `/agents/brief/runs` | AgentOS 原生表单接口，字段包括 message 与 stream |
| POST | `/agui` | AG-UI RunAgentInput 请求，返回 text/event-stream |

请求正文的 `text` 去除首尾空白后为 1 到 6000 字符。`biz_id` 可选，只接受 1 到 64 位字母、数字、点、横线或下划线。它用于示例的用户关联，不提供身份认证。可传入 `X-Correlation-ID` 关联请求和日志。

```json
{"text":"周五发布。待办：整理文档","biz_id":"demo-01"}
```

默认 local 模式按句号、换行和分号分段，识别「待办：」「行动项：」和「TODO:」开头的任务。上面的响应为

```json
{"title":"周五发布","summary":"周五发布","actions":["整理文档"]}
```

使用 PowerShell 调用示例服务。

```powershell
$body = @{ text = "周五发布。待办：整理文档"; biz_id = "demo-01" } | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:7777/api/briefs -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

使用 Bash 验证 AG-UI 事件流。

```bash
curl -N http://127.0.0.1:7777/agui \
  -H 'Content-Type: application/json' \
  -d '{"threadId":"demo","runId":"r1","state":{},"messages":[{"id":"m1","role":"user","content":"周五发布。待办：整理文档"}],"tools":[],"context":[],"forwardedProps":{}}'
```

在 `RUN_STARTED` 之后依次拼接 `TEXT_MESSAGE_CONTENT.delta`。只有收到 `RUN_FINISHED` 才解析整个 JSON。遇到 `RUN_ERROR` 或连接中断，丢弃未完成结果。流式样例单独关闭 Agno 自动合并，保持分片输出，再通过 `Brief` 校验完成事件。

## 5. 开发自己的 Agent

从仓库根目录执行以下命令即可生成一个独立项目。

```bash
uv run --python 3.13 scripts/new_service.py data-review
cd zhonghang-service/agent-data-review-service
docker compose up --build --wait
```

生成器保留可运行的简报样例，替换服务标识并生成独立 Compose。它不会覆盖现有同名目录。若基线已经启动，请先停止基线或为新服务指定另一个宿主机端口。

在新服务的 `basic-service/` 中按顺序修改：

1. **定义契约。** 在 `app/src/schemas.py` 写输入和输出模型，对照 `tests/test_agent.py` 添加输入样例、缺失字段与非法返回用例。
2. **编写提示词。** 在 `app/prompts/` 新建 Markdown，写清目标、事实范围、约束和输出字段。
3. **实现 Agent。** 参考 `app/src/agents/brief.py`，提供唯一 ID 和模型工厂。local 适配器只实现了简报规则，新契约应配套新的离线样例或使用 Azure。
4. **注册和对接。** 在 `app/src/application.py` 注册，按需更新 `api.py`、`services/`、AG-UI 接口和 `web/app/home/`。保持端到端的数据结构一致。
5. **定向验证。** 选择受影响测试，检查 `/agents` 能找到新 ID，运行正常输入、非法输入、模型异常和流式中断场景。

Agno 参考资料见[结构化输出](https://docs.agno.com/faq/structured-outputs)、[AG-UI 接口](https://docs.agno.com/agent-os/interfaces/ag-ui/introduction)和 [Azure OpenAI 参数](https://docs.agno.com/reference/models/azure-open-ai)。先核对锁定版本的实际接口。

## 6. 质量与交付

在 `basic-service/` 中执行有针对性的检查。下面以改动 HTTP 接口为例。

```bash
uv run --locked pytest -q tests/test_http.py
uv run --locked ruff check app/src/api.py tests/test_http.py
uv run --locked black --check app/src/api.py tests/test_http.py
```

其他测试的选择规则见 [AGENTS.md](AGENTS.md)。测试使用隔离配置和模拟 Azure 传输。修改依赖时先更新 `pyproject.toml`，再执行以下命令，确认并提交锁文件与运行依赖导出文件。

```bash
uv lock
uv sync --locked
uv export --locked --no-dev --no-emit-project --no-hashes --no-annotate -o requirements.txt
```

在服务目录执行 `bash build_.sh`，成功后得到同目录的 `agent-aaa-service.tar`。构建失败时不导出，导出失败时保留上一次归档。在同架构内网主机上可执行以下命令。

```bash
docker load -i agent-aaa-service.tar
docker run --rm -p 127.0.0.1:7777:80 agent-aaa-service:latest
```

容器入口同时管理 AgentOS 和 Nginx。任一进程意外退出会结束容器并保留失败状态。正常停止先发送 TERM，约 5 秒后清理未响应的进程。健康检查通过 Nginx 请求 `/api/health`。真实密钥不进入镜像，内网使用 Azure 时仍需能访问对应资源。

## 7. 常见问题

| 现象 | 排查 |
| --- | --- |
| 端口被占用 | 只启动一种方式。Compose 改 AGENT_HTTP_PORT，本地进程改 AGENT_PORT |
| 仍显示本地示例 | 检查环境选择器、对应 env 文件和 MODEL_PROVIDER，重启进程或重建容器 |
| HTTP 401 | 填写 AGENT_API_KEY 对应的服务令牌，不要把 Azure 密钥贴进页面 |
| HTTP 422 | 核对字段名、长度和类型。原生 runs 接口接收表单 |
| HTTP 502 或 RUN_ERROR | 查看服务日志和 X-Correlation-ID，检查上游启动、部署名、API 版本和模型对结构化响应的支持 |
| 生产启动失败 | 检查服务令牌、Azure 四项配置和模型列表的访问权限 |
