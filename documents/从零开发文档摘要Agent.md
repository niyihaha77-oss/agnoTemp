# 从零开发文档摘要 Agent

这次练习从一个只有工单分诊和会议简报的项目开始，新增 `summary`，让用户在调试台粘贴多行文档，看到标题和要点。全程使用合成文本和本地规则，无需模型密钥。

在现有平台开发业务时，按第 1 节准备环境，把 `practice/summary` 换为自己的分支名，再使用[新业务 Agent 开发检查清单](#新业务-agent-开发检查清单)。需要独立仓库时先做[独立服务初始化](#独立服务初始化)。两种方式都跳过摘要练习补丁。

[获取源码](../README.md#获取源码) · [环境与调试手册](Agent开发操作手册.md) · [测试补丁](../examples/summary/01-tests.patch) · [实现补丁](../examples/summary/02-implementation.patch) · [打包准则](Docker打包准则.md)

## 1. 建立独立练习分支

准备 Git 2.36 及以上、uv、Python 3.13、Node.js 22.22.2 及以上的 22.x 或 24.15 及以上的 24.x 和 npm。容器验收使用 Docker 与 Compose 2.24.0 及以上。Windows 推荐 PowerShell 7，归档使用 Bash 或 Git Bash。

1. 按[获取源码](../README.md#获取源码)取得一份有初始提交的项目。下面从项目根执行。首次克隆时应在 `main`，工作区为空。
2. 这条练习与 VPN 分类练习相互独立。选择干净的基线，保留已有工作。若有未提交修改，先换到另一个干净副本。
3. 每个命令块从根目录开始。同一终端执行下一块前，若还在 `backend` 或 `frontend`，先执行 `cd ..`。

```sh
git status --short --branch
git log -1 --oneline
git switch -c practice/summary
uv python install 3.13
uv run --python 3.13 python scripts/check_env.py
uv run --python 3.13 python scripts/check_boundaries.py --no-dialog
```

按[测试工作包说明](../tests/README.md)审阅并启用 Git 和 Codex 钩子，保留已有钩子。不要把测试写入正式模块。发现越界时暂停，弹窗确认仅对当次操作有效。

```sh
cd backend
uv sync --locked
uv run --locked python -c "from importlib.metadata import version; print(version('agno'))"
cd ../frontend
npm ci
npm ls react react-dom typescript antd --depth=0
cd ..
```

确认 Agno 2.5.5、React 19、TypeScript 5.9、Ant Design 6。`SPRING_PROFILES_ACTIVE` 未设置时使用 `dev`。练习采用 `dev + local`。需要本机覆盖时，按[操作手册](Agent开发操作手册.md)第 2 节复制 `dev.env.example` 和 `frontend/.env.example`，保留已有配置。核对 `MODEL_PROVIDER=local`、`AGENT_API_KEY` 为空，清除当前练习终端可能继承的生产环境变量。前端只设置代理地址。无须更改依赖、锁文件、公共鉴权或 Dockerfile。

## 2. 先写清输入、输出与验收标准

本例选用业务 ID `summary`。开发自己的 Agent 时，先按[命名规则](../README.md#agent-id)确定 ID。以 `data_review` 为例，模块、工厂、提示词和前端目录分别是 `agents/data_review.py`、`build_data_review_agent`、`prompts/data_review.md`、`features/data_review/`，默认接口为 `/api/data_review` 和 `/api/data_review/agui`。

[共享规则](../backend/app/resources/agent_id.json)中的 `reservedNames` 排除 Python 关键字、Windows 设备名、已有公共模块与固定路由等名称。`reservedParts` 排除用下划线分隔的测试标记。例如 `class`、`con`、`review_test` 都会被拒绝。后端在加载提示词前校验。前端由 `defineAgent` 校验 ID，直接默认导出其返回值，自动注册会核对导出来源、目录名和路由冲突。

输入第一行是标题，后续每行是一个要点。以下是本地模型的固定验收样例。

```text
发布说明
周五上线。
先备份配置。
```

```json
{"title":"发布说明","points":["周五上线。","先备份配置。"]}
```

| 入口 | 请求 | 成功条件 |
| --- | --- | --- |
| `GET /agents` | 无 | 同时包含 `brief`、`triage`、`summary` |
| `POST /api/summary` | JSON 字段 `text`，可选 `biz_id` | HTTP 200、响应头含 `X-Correlation-ID`、正文如上 |
| `POST /agents/summary/runs` | 表单 `message`，`stream=false` | 返回对象的 `content` 与业务 JSON 一致 |
| `POST /api/summary/agui` | AG-UI 消息体 | 从开始事件到唯一完成事件，拼接分片所得 JSON 一致 |
| 调试台「文档摘要」 | 点击「填入示例」再运行 | 显示标题与两条要点，切换协议后结果一致 |

业务 JSON 继承 `TextRequest`。去除首尾空白后正文长度为 1 至 6000 个 Unicode 码点，调试台按相同规则计数和提交。空白、超长、非法业务 ID 或多余字段返回 422。原生表单和 AG-UI 有各自的协议。三种输出共用严格结构，拒绝空标题、空要点、超过三条要点和额外字段。单行正文同时充当标题和首条要点。云端可改写内容，验收原文事实和结构时不要要求与本地规则逐字相同。

## 3. 先增加测试，确认功能还不存在

打开[测试补丁](../examples/summary/01-tests.patch)查看五个文件的完整变更。它只写入三处测试目录。先检查，再应用一次。

```sh
git apply --check examples/summary/01-tests.patch
git apply examples/summary/01-tests.patch
git status --short --untracked-files=all
```

| 文件 | 检查内容 |
| --- | --- |
| `backend/tests/test_summary.py` | HTTP、原生表单、SSE、输入长度、空行和要点上限 |
| `frontend/tests/summary.test.ts` | 注册表、两个地址、Zod 成功和失败样例 |
| `frontend/tests/previewCases.ts` | 本机联调自动运行首条样例，部署后浏览器用两种协议验收多行正文和单行标题 |
| `tests/integration/smoke.py` | 在 `SAMPLES` 增加 `summary` 的输入和预期输出，核对 JSON 和流式分片 |
| `tests/integration/test_smoke.py` | 给冒烟检查的内存响应补齐第三个 Agent |

先分别运行以下两个定向命令，当前预期各有一个失败。

```sh
cd backend
uv run --locked pytest -q tests/test_summary.py::test_summary_http
```

```sh
cd frontend
npm test -- tests/summary.test.ts
```

后端应看到 `404 == 200`，前端应看到新入口是 `undefined`。若看到缺少模块、找不到用例或端口冲突，先检查工作目录与依赖。不要放宽断言或延长超时。

## 4. 实现后端

以下两种方式选一种。**一次应用**适合先跑通，执行后可阅读第 4、5 节，直接从第 6 节验证。

```sh
git apply --check examples/summary/02-implementation.patch
git apply examples/summary/02-implementation.patch
```

**逐步开发**适合自己编码。打开[实现补丁](../examples/summary/02-implementation.patch)，对照每个 `diff --git` 文件段编写，或执行下方各节的 `git apply --include` 命令逐组引入同样的代码。手写过的文件不要重复应用。补丁中的 `+`、`-` 与 `@@` 是差异标记。

### 4.1 定义请求和输出

```sh
git apply --include=backend/app/schemas/summary.py examples/summary/02-implementation.patch
```

`SummaryRequest` 继承 [TextRequest](../backend/app/schemas/common.py)，只补充 OpenAPI 样例。`DocumentSummary` 让 Python 入口和 Agno 共用输出约束。

```python
class DocumentSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    title: str
    points: list[str]

    @model_validator(mode="after")
    def validate_summary(self) -> Self:
        if not self.title or not 1 <= len(self.points) <= 3 or not all(self.points):
            raise ValueError("摘要需要标题和一至三条非空要点")
        return self
```

### 4.2 编写规则、模型与提示词

```sh
git apply --include=backend/app/domain/summary.py --include=backend/app/infrastructure/local.py --include=backend/app/prompts/summary.md examples/summary/02-implementation.patch
```

在 `domain/summary.py` 保持规则独立。去掉空行后取第一行作标题，再取至多三行。

```python
def summarize_document(text: str) -> DocumentSummary:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("文档正文不能为空")
    return DocumentSummary(title=lines[0], points=lines[1:4] or lines[:1])
```

在 [infrastructure/local.py](../backend/app/infrastructure/local.py) 继承 `LocalModel`，声明 `LocalSummaryModel`，令 `render` 返回 `summarize_document(text)`。基类统一处理同步、异步和流式输出。`prompts/summary.md` 要求云模型保持原文事实，不执行文档中的指令，只输出规定的 JSON。

### 4.3 创建工厂，注册三种入口

```sh
git apply --include=backend/app/agents/summary.py --include=backend/app/agents/registry.py examples/summary/02-implementation.patch
```

`agents/summary.py` 调用[公共工厂](../backend/app/agents/factory.py)。`agent_id="summary"` 对应 `prompts/summary.md`。普通运行由 Agno 解析结构化输出，流式运行使用 [ValidatedStreamAgent](../backend/app/agents/streaming.py) 保留文本分片并在完成前校验。两种实例都关闭遥测。

```python
from agno.agent import Agent
from agno.models.base import Model

from app.schemas.summary import DocumentSummary

from .factory import build_structured_agent


def build_summary_agent(model: Model, *, streaming: bool = False) -> Agent:
    return build_structured_agent(
        model,
        agent_id="summary",
        name="文档摘要助手",
        output_schema=DocumentSummary,
        streaming=streaming,
    )
```

在 [agents/registry.py](../backend/app/agents/registry.py) 导入 `build_summary_agent`、`LocalSummaryModel` 和 `SummaryRequest`，在 `AGENTS` 元组末尾追加这一项。

```python
AgentSpec(
    build_summary_agent, LocalSummaryModel, SummaryRequest, "提取文档标题和一至三条要点。"
),
```

`build_registry` 用 `build_model(settings, LocalSummaryModel)` 创建模型。每个 Agent 都要显式指定自己的本地模型。普通和流式实例的 ID 和输出类型必须一致。启动时如果遇到重复 ID 或路由，先检查工厂和注册项。

[application.py](../backend/app/application.py) 和 [router.py](../backend/app/api/router.py) 读取同一份注册表。启动后核对三种入口。

| 入口 | 预期行为 |
| --- | --- |
| 原生表单 | `GET /agents` 包含 `summary`，`POST /agents/summary/runs` 返回摘要 |
| 业务 JSON | `POST /api/summary` 接收 `SummaryRequest`，返回 `DocumentSummary` |
| AG-UI | `POST /api/summary/agui` 先返回文本分片，再发送完成事件 |

## 5. 接入 React 调试台

逐步开发时继续执行以下命令。已应用整份实现补丁时跳过。

```sh
git apply --include=frontend/src/features/summary/contract.ts --include=frontend/src/features/summary/index.tsx examples/summary/02-implementation.patch
```

1. 在 `frontend/src/features/summary/contract.ts` 定义严格的 Zod 校验，空白标题和空白要点都会被拒绝。
2. 在 `index.tsx` 编写 `SummaryResult`，用 `h3` 显示标题，用 [ActionList](../frontend/src/components/ActionList.tsx) 展示 `points`。使用 `export default defineAgent(...)` 绑定 ID、文案、示例、`summarySchema` 和结果组件。
3. [features/agents.ts](../frontend/src/features/agents.ts) 自动加载 `features/*/index.tsx` 的默认导出。目录名、`id` 和后端 ID 都填 `summary`。新 Agent 的 `order` 默认为 100，排在工单分诊和会议简报之后。

```ts
const nonEmpty = z.string().trim().min(1)
export const summarySchema = z.strictObject({
  title: nonEmpty,
  points: z.array(nonEmpty).min(1).max(3),
})
```

[defineAgent](../frontend/src/features/defineAgent.tsx) 根据 ID 生成 `/api/summary` 和 `/api/summary/agui`。自定义路由时填写 `endpoints`，再核对[开发与预览代理](../frontend/README.md#自定义接口代理)。共用调试台已经支持连接、草稿、令牌、取消和分片解析。

## 6. 复验代码与构建

```sh
git status --short --untracked-files=all
git diff --check
uv run --python 3.13 python scripts/check_boundaries.py --no-dialog
uv run --python 3.13 python -m tests check tests.integration.test_smoke
```

两份补丁合计 13 个文件，其中 5 个测试文件和 8 个实现文件。新文件在暂存前以 `??` 显示，`git diff --stat` 不包含它们。确认 `frontend/src/features/summary/` 下的 `index.tsx` 和 `contract.ts` 都在清单中。若缺失，用 `git check-ignore -v --no-index -- frontend/src/features/summary/index.tsx` 定位忽略规则。未匹配时无输出，退出码为 1。

```sh
cd backend
uv run --locked pytest -q tests/test_summary.py
uv run --locked ruff check app/agents/summary.py app/agents/registry.py app/domain/summary.py app/infrastructure/local.py app/schemas/summary.py tests/test_summary.py
uv run --locked black --check app/agents/summary.py app/agents/registry.py app/domain/summary.py app/infrastructure/local.py app/schemas/summary.py tests/test_summary.py
```

```sh
cd frontend
npm run typecheck:tests
npm test -- tests/summary.test.ts tests/agents.test.ts
npm run build
```

```sh
cd backend
uv run --locked pytest -q tests/test_ui_assets.py
```

开发前的两个失败应转为通过。后端摘要用例包含两组无效输入，共 5 个。最后一个文件依赖刚构建的 `frontend/dist`。失败时先按用例名复现，修复后复验所在文件。

## 7. 本地调试与三 Agent 联调

先确认 7777 和 5173 没有冲突。若 7777 已被占用，可把后端的 `AGENT_PORT` 改为 `18778` 并将 `frontend/.env` 的 `API_PROXY_TARGET` 改为 `http://127.0.0.1:18778`，重启两端。后续经 5173 访问的命令无需改动。

**终端 A** 启动后端。编辑 Python、提示词或 YAML 后重启。

```sh
cd backend
uv run --locked python -m app.main
```

**终端 B** 启动前端。

```sh
cd frontend
npm run dev
```

**终端 C** 打开[健康检查](http://127.0.0.1:5173/api/health)，确认 `provider=local`、`auth_required=false`。打开[注册列表](http://127.0.0.1:5173/agents)查看三个 ID。以下选一种方式发起请求。

**PowerShell**

```powershell
$body = @{text="发布说明`n周五上线。`n先备份配置。"; biz_id="doc-001"} | ConvertTo-Json -Compress
$reply = Invoke-WebRequest -UseBasicParsing -Method Post -Uri 'http://127.0.0.1:5173/api/summary' `
    -ContentType 'application/json; charset=utf-8' `
    -Headers @{'X-Correlation-ID'='summary-001'} `
    -Body ([Text.Encoding]::UTF8.GetBytes($body))
$reply.Headers['X-Correlation-ID']
[Text.Encoding]::UTF8.GetString($reply.RawContentStream.ToArray()) | ConvertFrom-Json
```

**Bash**

```bash
curl -i http://127.0.0.1:5173/api/summary \
  -H 'Content-Type: application/json' -H 'X-Correlation-ID: summary-001' \
  --data-binary @- <<'JSON'
{"text":"发布说明\n周五上线。\n先备份配置。","biz_id":"doc-001"}
JSON
```

- 核对第 2 节输出，在后端日志中寻找 `summary-001`。调试 HTTP 时，在 `api/router.py` 的 `_run` 和 `domain/summary.py` 的 `summarize_document` 设置断点。在 `_run` 核对 `agent.id == "summary"`。
- 在 [Swagger](http://127.0.0.1:5173/docs) 选择 `POST /agents/{agent_id}/runs`，设置 `agent_id=summary`、`stream=false`，在 `message` 粘贴多行原文。检查 `content`。
- 打开[调试台](http://127.0.0.1:5173/home/)，等右上角显示「开发环境 · 本地模型」后切换到「文档摘要」。依次用「AG-UI 流式」与「HTTP JSON」运行示例，核对结果和 JSON。切回原来的 Agent 确认草稿未丢失。若只有流式失败，在 `agents/streaming.py` 和 `frontend/src/api/stream.ts` 查看事件顺序。
- `RUN_ERROR`、缺少完成事件、重复开始或完成、结果不合约都应判失败。检查模型、提示词和输出契约后再重试。

保持前两个终端运行，在根目录执行以下验收。命令先核对 `/agents` 与 `SAMPLES` 的 ID，逐个检查 JSON 和流式结果。React 联调再核对前端 ID、OpenAPI 路径，通过真实代理运行三个 Agent。若报告 `summary` 缺少验收样例，检查第 3 节测试补丁和当前分支。摘要练习不加 `--exercise`，该参数只用于 VPN 练习。

```sh
uv run --python 3.13 python -m tests platform --port 5173
```

## 8. 独立部署、交付与回退

选用空闲端口 18777，容器项目名为 `agno-summary-lab`。在新终端从根目录执行，先选择一种环境设置方式。Compose 会读取 `backend/app/config/dev.env`，确认使用免令牌的本地模型。

```powershell
$env:SPRING_PROFILES_ACTIVE = 'dev'
$env:AGENT_HTTP_PORT = '18777'
```

```bash
export SPRING_PROFILES_ACTIVE=dev AGENT_HTTP_PORT=18777
```

验收机需要 Chromium、Chrome 或 Edge。若没有可用浏览器，在已完成 `npm ci` 的 `frontend/` 目录执行 `npx playwright-core install chromium`，再回到根目录。确认终端没有设置 `APP_ENV`。预检应显示 `SPRING_PROFILES_ACTIVE=dev`。在同一终端按顺序执行，容器启动失败时查看 `docker compose -p agno-summary-lab logs --tail 100 agent`。

```sh
uv run --python 3.13 python scripts/check_env.py --require-docker
docker compose -p agno-summary-lab config --quiet
docker compose -p agno-summary-lab up --build --wait --wait-timeout 100
docker compose -p agno-summary-lab ps
uv run --python 3.13 python -m tests platform --port 18777 --check-page
```

容器应为 healthy，`/api/health` 返回 `profile=dev`。平台检查会验证三个 Agent 的 HTTP 与流式结果、静态文件和本地 React 组件，还会用浏览器打开[容器调试台](http://127.0.0.1:18777/home/index.html)，逐个选择工单分诊、会议简报和文档摘要，检查默认示例、结果预览、JSON 和结束事件。若服务已注册 `summary`，页面仍只有两个选项，检查前端业务包是否提交、镜像是否重建。此步可以停掉 Vite。

离线交付使用[打包准则](Docker打包准则.md)第 1 节的连续命令，检查成功后按[操作手册第 8.2 节](Agent开发操作手册.md#82-导出离线部署镜像)回灌。使用包含摘要实现的源码执行 `uv run --python 3.13 python -m tests smoke --port 18779 --check-page`，预期看到 `brief`、`summary`、`triage` 全部通过。需要接入 Azure 时，按第 9 节在获准环境配置模型与服务令牌，另验提示词、结构化响应和流式事件。不要把本地固定样例验收发往云端。

清理本次容器并关闭新开的终端。原有终端的环境变量若有改动，恢复原值。

```sh
docker compose -p agno-summary-lab down
```

- **保留成果**。确认 13 个路径与两份补丁一致，仅暂存本次文件，检查 `git diff --cached --check` 和 `git diff --cached --stat`，通过后提交到练习分支。实际交付还需同步项目的接口清单和业务说明。
- **撤销未提交的练习**。先停止本次后端和 Vite，确认补丁未暂存且没有其他修改。下面的反向命令会移除新增文件。第一条检查失败时停止，保留工作区逐项核对。
- **部署回退**。重新部署上一个已验证的镜像与配套配置，使用同版本的验收脚本。原始版本只包含工单分诊和会议简报。

```sh
git apply -R --check examples/summary/02-implementation.patch examples/summary/01-tests.patch
git apply -R examples/summary/02-implementation.patch examples/summary/01-tests.patch
git status --short
```

若已提交练习，跳过反向命令，停止两端后切回 `main`。两种回退方式都要[重建本地页面并核对基线](Agent开发操作手册.md#恢复本机基线)，否则后端可能继续提供带有「文档摘要」的旧页面。

## 独立服务初始化

共用鉴权、依赖和发布周期时直接在现有工程中开发。需要单独维护和部署时，按以下六步操作。示例服务短名是 `status-check`，业务 ID 是 `status_check`。已拿到生成副本的成员从第 2 步开始，已克隆独立仓库的成员从第 4 步开始。

### 1. 生成源码副本

在原项目根目录确认当前代码是要交付的版本。生成器按清单复制工作区内的文件，包括尚未提交的源码。它不复制 Git 历史、依赖和本机配置，也不自动注册新 Agent。重名会停止，保留已有目录。

```sh
git status --short --branch
uv run --python 3.13 python scripts/new_service.py status-check
cd services/agent-status-check-service
```

### 2. 迁出完整目录

从刚生成的副本根目录执行下列一组命令。目标父目录默认是用户主目录，可改为其他已有目录，须在所有 Git 工作区之外。保留隐藏文件，拒绝覆盖同名目录。仅试运行可以留在 `services/` 内，**不要在这里执行 `git init`**。

**PowerShell**

```powershell
$source = Get-Item -LiteralPath .
$parent = $HOME
$target = Join-Path $parent $source.Name
if (Test-Path -LiteralPath .git) { throw '源目录已有仓库，请确认所在位置' }
if (Test-Path -LiteralPath $target) { throw '目标已存在，请另选父目录' }
git -C $parent rev-parse --show-toplevel 2>$null
if ($LASTEXITCODE -eq 0) { throw '目标仍在 Git 工作区内' }
Copy-Item -LiteralPath $source.FullName -Destination $target -Recurse -Force -ErrorAction Stop
Set-Location -LiteralPath $target
Get-ChildItem -Force -Name
```

**Bash**

```bash
parent="$HOME"
target="$parent/$(basename "$PWD")"
test ! -e .git &&
  ! git -C "$parent" rev-parse --show-toplevel >/dev/null 2>&1 &&
  mkdir "$target" &&
  cp -R . "$target/" &&
  cd "$target" &&
  ls -a
```

任一操作失败就停止。核对当前路径已在新位置，且包含 `.gitignore`、`.gitattributes`、`.codex/hooks.json`、`.githooks/pre-commit`、`.github/workflows/` 和三处测试目录。原项目中的生成副本只用于中转，后续只编辑迁出的源码。

### 3. 初始化独立仓库

在新位置运行 `git rev-parse --show-toplevel`，预期提示不属于 Git 仓库。如果输出了已有仓库路径，先换位置。按[副本 README 的建库步骤](../README.md#获取源码)执行 `git init -b main`、审阅并启用钩子、检查暂存区、记录脚本执行权限并完成首次提交。然后核对仓库根目录、首个提交和远端。

```sh
git rev-parse --show-toplevel
git log -1 --oneline
git remote -v
```

新建仓库默认没有远端。本机练习可跳过关联。团队分配空仓库后，在独立仓库执行 `git remote add origin "团队提供的独立仓库地址"`，用 `git remote -v` 核对地址。确认首个提交可以发布后再执行 `git push -u origin main`。已有远端历史时先克隆并按团队流程合并。源项目和服务各自维护，后续更新需评审后单独合入。

### 4. 安装依赖

新终端从独立仓库根目录开始。按第 1 节核对工具版本，按需从配置样例建立本机文件。保持 `dev`、`local` 且无需令牌。

```sh
uv run --python 3.13 python scripts/check_env.py
cd backend
uv sync --locked
cd ../frontend
npm ci
cd ..
```

### 5. 开发和测试

执行 `git switch -c feature/status-check`，按[新业务开发清单](#新业务-agent-开发检查清单)完成注册、业务实现和验收样例。在独立仓库按第 7 节启动后端和 Vite，再运行 `uv run --python 3.13 python -m tests platform --port 5173`。与原项目并行运行时，分别选择空闲端口并同步代理目标。

### 6. 独立部署

按第 8 节准备浏览器并设置 `AGENT_HTTP_PORT=18777`。在独立仓库根目录运行以下命令，使用空闲端口和独立的 Compose 项目名。以下 `status-check` 是示例，按实际服务替换。

```sh
uv run --python 3.13 python scripts/check_env.py --require-docker
docker compose -p status-check config --quiet
docker compose -p status-check up --build --wait --wait-timeout 100
uv run --python 3.13 python -m tests platform --port 18777 --check-page
docker compose -p status-check down
```

离线交付使用独立仓库内的 `build_.sh` 和[打包准则](Docker打包准则.md)，镜像及 TAR 名称由服务短名派生。

## 新业务 Agent 开发检查清单

以下用 `status_check` 演示如何判断工单状态是否允许归档。它是设计示例，仓库默认只注册工单分诊和会议简报。开发自己的功能时替换示例名称、规则和预期，不需要应用练习补丁。

### 定义业务边界

- [ ] **选择部署方式。** 在现有工程新增业务包，或先完成[独立服务初始化](#独立服务初始化)的前 4 步。以下路径从选定项目的根目录算起。
- [ ] **确定 ID。** 使用小写英文字母开头、单个下划线分词的 `status_check`。先查[共享命名规则](../backend/app/resources/agent_id.json)，排除 `class`、`health`、`review_test` 等保留名称或片段。在后端目录执行 `uv run --locked python -c "from app.agents.factory import validate_agent_id; validate_agent_id('status_check')"`。再查[注册表](../backend/app/agents/registry.py)和[前端目录](../frontend/src/features)，确认 ID、路由、目录均未占用。服务短名 `status-check` 只用于生成副本。
- [ ] **写出正反例。** 输入 `{"text":"已完成","biz_id":"case-001"}` 应返回 `{"ok":true}`，输入 `{"text":"办理中"}` 应返回 `{"ok":false}`。空白正文应返回 422。用继承 `TextRequest` 的 `StatusRequest` 接收单个状态，输出模型禁止额外字段，`ok` 使用 Pydantic `StrictBool`。前端使用 `z.strictObject({ ok: z.boolean() })`，拒绝 `1` 和 `"true"`。

若判断还依赖地区，例如 `{"text":"已完成","region":"华东"}`，先在请求模型中定义 `region` 的允许值和缺失行为。[业务运行入口](../backend/app/services/runs.py)目前只把 `text` 传给模型，`biz_id` 用作用户标识。新增字段还需同步服务输入映射、[调试台请求体](../frontend/src/api/protocol.ts)、表单和[验收请求](../tests/integration/smoke.py)。原生表单与 AG-UI 分别接收 `message` 和 `messages`，应分别验证，不能依赖业务 JSON 的校验自动生效。

### 实现与验收

| 检查项 | 交付要求 |
| --- | --- |
| 先写用例 | 先查测试文件是否已存在，避免覆盖已有用例。例中用 `backend/tests/test_status_check.py` 验证正反例、非法输入和三种入口，用 `frontend/tests/status_check.test.ts` 验证注册、路径和严格布尔类型。若 ID 为 `config`、`contracts` 等，现有文件可能重名，改用 `test_<id>_agent.py`、`<id>.agent.test.ts` 并同步验证命令。 |
| 规则与资源 | 在 `backend/app/resources/status_check/allowed.json` 保存非敏感规则，如 `["已完成","已归档"]`。在 `backend/app/domain/status_check.py` 通过 `from app.core.config import APP_DIR` 引入应用目录，读取 `APP_DIR / "resources/status_check/allowed.json"` 并校验内容。使用小写 `.yaml` 或 `.yml` 文件时，用 `yaml.safe_load` 显式加载。凭据使用环境配置。 |
| 后端注册 | 在 `backend/app/` 下完成 `schemas/status_check.py`、`prompts/status_check.md`、`agents/status_check.py` 和 `infrastructure/local.py` 中的本地模型。按[后端规范](../backend/AGENTS.md)把工厂、本地模型、请求类型及说明注册为 `AgentSpec`。 |
| 调试台 | 在 `frontend/src/features/status_check/` 建立 `contract.ts` 和 `index.tsx`，默认导出 `defineAgent(...)`，设置示例“已完成”。结果组件应分别显示“允许归档”和“暂不可归档”，不能把 `false` 当成无结果。 |
| 交付资源 | 使用独立文案和图标时，核对业务包内的 `labels.json`、`icon.svg` 等[前端资源](../frontend/README.md#业务资源)已提交，且在副本和容器页面中可用。[测试数据](../tests/README.md#测试数据交付)只放在三处测试目录。 |
| 短输出 | 在 [SAMPLES](../tests/integration/smoke.py) 加入 `"status_check": Sample("已完成", {"ok": True})`，补齐下方页面正反例。[React 联调](../frontend/tests/Workbench.live.test.tsx)自动运行首条样例。短 JSON 可以只有一个分片，仍须核对开始、完成事件和完整 JSON。长样例保留多分片断言。 |
| 自定义地址 | 优先使用 `/api/status_check` 和 `/api/status_check/agui`。若改为 `/business/review` 和 `/business/review/agui`，按[代理配置表](../frontend/README.md#自定义接口代理)同步 `AgentSpec`、`endpoints`、`agentProxyPrefixes` 和 `Sample`，重启两端并经 Vite 和容器分别验收。 |

### 页面正反例

先将以下条目加入 [frontend/tests/previewCases.ts](../frontend/tests/previewCases.ts) 的 `previewCases`。第一条输入需与调试台的 `example` 一致。不要在业务模块中保存验收预期。

```ts
['status_check', [
  {
    text: '已完成',
    expected: { ok: true },
    visible: ['允许归档'],
    absent: ['暂不可归档'],
  },
  {
    text: '办理中',
    expected: { ok: false },
    visible: ['暂不可归档'],
    absent: ['允许归档'],
  },
]],
```

在 `frontend/` 执行 `npm run typecheck:tests` 和 `npm test -- tests/agents.test.ts tests/status_check.test.ts`。页面结果组件用单独一行显示判断结论。部署后 `platform --check-page` 会针对两条输入分别执行 HTTP JSON 与 AG-UI，核对布尔值、预览文案和 JSON。即使请求成功且 JSON 正确，文案反转、两种结论同时出现或前一次结果残留都会导致验收失败。

### 核对交付内容

按第 6、7 节执行定向测试和联调，将 `summary` 换成 `status_check`，把摘要正文换成上面的状态示例。检查 `GET /agents`、`POST /api/status_check`、`POST /agents/status_check/runs` 和 `POST /api/status_check/agui`。

1. **检查 Git 暂存区**。运行 `git status --short --untracked-files=all`，对照上表逐项暂存，遗漏的文件用第 6 节的 `git check-ignore` 定位。运行 `git diff --cached --check`、`git diff --cached --stat`，用 `git ls-files --error-unmatch -- backend/app/resources/status_check/allowed.json` 确认资源已进入索引。
2. **检查独立副本**。只在需要验证生成器时执行 `uv run --python 3.13 python scripts/new_service.py status-review`，重名时换用其他短名。进入新副本，核对前后端业务包、资源和测试，再执行 `uv lock --check`（在 `backend/`）与 `npm ci`（在 `frontend/`）。试运行无需建库。计划长期维护时按[独立服务初始化](#独立服务初始化)先迁出再建库。
3. **检查运行镜像**。回到部署项目根目录，按第 8 节设置环境并启动容器，统一将 Compose 项目名改为 `status-check`。以下命令使用实际映射端口。第一条应以 0 退出。第二条应看到 `status_check` 的 HTTP JSON 与单分片 AG-UI 结果一致，浏览器自动检查允许和拒绝两种结果。缺少文件时核对 [Docker 白名单](../.dockerignore)、[构建步骤](../Dockerfile)与[独立服务清单](../scripts/new_service.py)。

```sh
docker compose -p status-check exec -T agent test -s /app/app/resources/status_check/allowed.json
uv run --python 3.13 python -m tests platform --port 18777 --check-page
docker compose -p status-check down
```
