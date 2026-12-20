# 平台测试工作包

项目只有三处测试目录。测试可以调用正式模块，正式模块不得反向引用测试。提交时将用例、模拟、夹具、快照和测试专用配置放在对应位置。

| 目标 | 位置 | 适合放入的内容 |
| --- | --- | --- |
| 平台验收 | [integration/](integration/) | 注册清单与样例一一对应、HTTP 与 AG-UI 内容一致、部署页面和静态资源 |
| 镜像交付 | [packaging/](packaging/) | 构建中止、保留旧包、legacy 目录、逐层校验、损坏归档 |
| 开发环境与服务模板 | [scaffold/](scaffold/) | 工具版本与失败提示、Git 忽略规则、团队钩子保留、本机资料排除、名称替换与拒绝覆盖 |
| 协作机制 | [governance/](governance/) | 写入前的模拟补丁、暂存区、拒绝、超时和单次授权 |
| 后端 | [backend/tests/](../backend/tests/) | pytest 用例、服务夹具、模型模拟、HTTP 和页面集成 |
| 前端 | [frontend/tests/](../frontend/tests/) | Vitest 配置、测试类型、DOM 模拟、SSE、契约、React 交互与浏览器验收 |

## 测试数据交付

将合成数据放在 `tests/`、`backend/tests/` 或 `frontend/tests/`，例如 `tests/integration/data/events.jsonl`、`backend/tests/data/catalog.json`、`frontend/tests/browser.json`。独立服务支持小写的 `.json`、`.jsonl`、`.yaml`、`.yml`、`.csv`、`.txt`。提交后数据随开发包交付，三处测试目录都不进入 Docker 构建上下文。JSONL、CSV 和 TXT 夹具保留原始换行，便于复现分片与换行问题。

检查[资源交付范围](../README.md#资源交付范围)时，运行下方 `tests.scaffold.test_template` 模块。它会在临时目录验证 Git 忽略规则、ZIP 文件内容和独立服务。Docker 用例使用合成文件和项目的 `.dockerignore`，由 BuildKit 导出实际可复制的文件清单，无需拉取基础镜像。没有可用的 Linux 容器引擎时该用例跳过，交付前应在可用环境补验。

## 在根目录运行

使用 uv 和 Python 3.13。按本次变更选命令，`check` 必须给出具体模块或用例。镜像脚本回归需要 Bash，Windows 可用 Git Bash。

```sh
uv run --python 3.13 python -m tests check tests.governance.test_boundaries
uv run --python 3.13 python -m tests check tests.integration.test_smoke
uv run --python 3.13 python -m tests check tests.packaging.test_build
uv run --python 3.13 python -m tests check tests.packaging.test_docker_archive
uv run --python 3.13 python -m tests check tests.scaffold.test_template
uv run --python 3.13 python -m tests check tests.scaffold.test_environment
```

只检查后端或前端时，按[后端命令表](../backend/AGENTS.md)和[前端命令表](../frontend/AGENTS.md)选择文件。失败后先复现具体用例，修复后复验所在文件。保留断言和超时，只有明确的依赖变化才扩大验证范围。未经用户本轮明确要求不跑无筛选全量。

后端覆盖率目标为 80%，按[后端测试说明](../backend/README.md)选择文件并启用 `--cov`。记录用例范围和分支覆盖结果。修改工单规则时还需检查 [Zod 契约](../frontend/tests/contracts.test.ts) 与手册的 VPN 练习。

### 本地复现 GitHub Actions

[Test boundaries](../.github/workflows/boundaries.yml) 在拉取请求和推送到 `main` 时运行。工作流使用 Ubuntu 和 Python 3.13，依次执行下面两条命令。要在本地复现，先确认 `git` 可用、`python --version` 为 3.13，再从项目根目录执行。

```sh
python -X utf8 scripts/check_boundaries.py --no-dialog
python -X utf8 -m tests check tests.governance.test_boundaries
```

第一条无交互检查工作区的测试位置和导入关系，第二条运行边界规则、单次确认和写入检查的回归用例。两条命令都应以 0 退出。使用 uv 选择解释器时，可在每条命令的 `python` 前加 `uv run --python 3.13`。本地 `git hook run pre-commit` 只检查暂存区。

### 本机平台验收

按[快速启动](../README.md)启动免令牌的 `local` 服务。命令从项目根目录执行，默认端口为 7777，其他端口加 `--port`。按目标选一条即可。边界检查使用 Git 解析练习补丁。

| 目标 | 命令 | 范围 |
| --- | --- | --- |
| 只验接口 | `uv run --python 3.13 python -m tests smoke` | Python 标准库检查注册表、HTTP JSON 与 AG-UI |
| 验收静态资源 | `uv run --python 3.13 python -m tests smoke --check-page` | 另查入口 HTML、脚本、样式及 React、Ant Design、契约分块的引用和响应类型，不执行页面脚本 |
| Vite 代理联调 | `uv run --python 3.13 python -m tests platform --port 5173` | 接口检查加 [jsdom 组件联调](../frontend/tests/Workbench.live.test.tsx)，使用当前源码 |
| 部署验收 | `uv run --python 3.13 python -m tests platform --check-page` | 接口、静态资源、组件联调及[部署页面浏览器测试](../frontend/tests/Workbench.deployed.test.ts) |

`platform` 运行前先在 `frontend/` 执行 `npm ci`。部署验收还会在执行命令的机器上依次尝试 Playwright 管理的 Chromium、已安装的 Chrome 和 Edge。没有可用浏览器时，在 `frontend/` 执行 `npx playwright-core install chromium`，再回到根目录。离线环境提前准备浏览器。启动失败会返回非零退出码。

`smoke --check-page` 按入口的 `application-name` 元数据（`Agno Agent Workbench`）、React 挂载节点 `#root`、入口脚本、样式和分块检查构建产物。页面标题、描述和示例 Agent 名称可独立调整。部署旧页面或其他应用时，请从当前提交重建并确认端口。

`platform` 会用当前 React 源码运行分诊、简报及每个新增 Agent 的首条[页面样例](../frontend/tests/previewCases.ts)。新增业务只需登记接口和页面样例，通用联调用例会自动发现。

`platform --check-page` 会串行执行组件联调和浏览器用例，减少同时加载两套环境的内存开销。浏览器打开目标端口的 `/home/index.html`，检查 320 和 390 像素宽度下的页面溢出，并对每条样例用两种协议核对请求路径、预览、JSON 和流式完成事件。目标设备上的布局和键盘体验仍需人工确认。仅 VPN 练习完成两份补丁并重启服务后增加 `--exercise`。

在 [previewCases.ts](../frontend/tests/previewCases.ts) 用业务 ID 登记页面样例。第一条 `text` 对应调试台默认示例。`expected` 指定独立预期字段，`visible` 列出必须出现的完整文本行，`absent` 可列出禁止出现的行。每条样例都由浏览器实际执行 HTTP 和流式两种调用。两种预览分别核对文案，JSON 选项卡均须与经契约校验的 HTTP 结果一致。判断类业务应同时配置[肯定与否定样例](../documents/从零开发文档摘要Agent.md#页面正反例)。

在 `frontend/` 执行 `npm test -- tests/agents.test.ts` 会检查样例覆盖范围、默认输入及开发和预览代理。新增 [自定义接口](../frontend/README.md#自定义接口代理)后先通过 Vite 联调，再做容器验收。

`smoke` 在发送业务请求前核对 `GET /agents` 和 [SAMPLES](integration/smoke.py)。重复 ID、缺失服务或未配置样例都会失败。新增 Agent 必须提供独立的合成输入与预期输出，默认使用 `/api/<id>` 和 `/api/<id>/agui`，路径例外由 `Sample` 指定。`platform` 还会比对本地前端与服务端 ID，核对 OpenAPI 中的 POST 路径和页面选择器。调试台联调需要可访问的 `/openapi.json`。

短 JSON 可以只含一个文本分片。冒烟检查会拒绝 `RUN_ERROR`、重复开始或完成、缺失或不完整的内容和 JSON 结果不一致。需要验证多分片行为时，使用专门的长样例和接口断言。VPN 练习还需给出 VPN 网关建议。[新建文档摘要 Agent](../documents/从零开发文档摘要Agent.md)在单独的练习分支执行，不加 `--exercise`，其测试补丁要求三个 Agent 都注册并接受联调。

## 越界确认

维护 `examples/<主题>/01-tests.patch` 时，使用带 `diff --git a/… b/…` 文件头的 Git 补丁。新增、修改、删除、重命名和复制均限于三处测试目录。即使文件内容未变，也要核对移动和复制的来源与目标。路径使用正斜线，避免空格和需要 Git 转义的名称。

写入前检查会合并局部编辑涉及的新旧路径。Codex 钩子识别直接指定测试补丁路径的 `git apply` 命令。使用默认路径参数，改写目标目录时需重新确认。工作区和暂存区检查使用 `git apply --numstat -z` 只读解析完整补丁，不会应用变更。Git 不可用、文件头不完整或路径无法识别时按越界处理。

1. **写入前**，团队成员和 Harness 先确认目的目录。遇到测试要写入正式文件、从测试目录移出、正式代码导入测试或混用测试配置时，立即暂停。通过交互弹窗列出路径、拟执行动作、原因和建议位置。只有用户明确同意才可执行所列动作。不得自动选择、缓存同意或另换工具绕过。
2. **执行前**，`python -m tests` 和 `scripts/new_service.py` 检查项目，后端 pytest、前端 `npm run dev`、`npm test`、`npm run build` 各自检查对应工程。`bash build_.sh dist` 检查工作区，Docker 构建阶段独立检查进入镜像的源码。通过外部编辑器改动后，可在根目录运行 `uv run --python 3.13 python scripts/check_boundaries.py`。
3. **提交前**，Git 钩子读取暂存区的文件和重命名来源。部分暂存时检查将要提交的那份内容。每次授权只针对当前动作，后续提交或构建仍会重新判断。

交互检查通过 Windows 原生对话框或其他桌面系统的 Tk 窗口确认。默认选“否”。拒绝、关闭、超过 90 秒、无法显示窗口都停止操作。CI、Docker 构建阶段和 `--no-dialog` 模式遇到越界直接失败。将测试移回对应目录，再重新运行原命令。

### 新克隆启用保护

Git 2.36 及以上可用 `git hook run`。新克隆需自行启用本地钩子。需要阻止不合格的提交合并时，在仓库规则中将 `boundaries` 设为必需检查。

先审阅 [Git 钩子](../.githooks/pre-commit)、[Codex 钩子定义](../.codex/hooks.json)、[写入检查](../scripts/codex_boundary.py)和[边界检查](../scripts/check_boundaries.py)。确认 uv 可用，检查机器上是否已有 Git 钩子配置和本地 `.git/hooks/pre-commit`。

```sh
git config --show-origin --get core.hooksPath
git rev-parse --git-path hooks/pre-commit
```

第一条无输出且第二条指向的位置没有现有钩子时执行以下命令，只影响当前克隆。

```sh
git config --local core.hooksPath .githooks
git hook run pre-commit
uv run --python 3.13 python scripts/check_boundaries.py --no-dialog
```

已有钩子时保留原配置，把 `uv run --python 3.13 python -X utf8 scripts/check_boundaries.py --staged` 接入原有提交前流程，并传递非零退出码。提交前流程和远端检查的范围见[本地复现 GitHub Actions](#本地复现-github-actions)。

使用 Codex CLI 时，在可信 Git 工作区打开 `/hooks`，审阅并信任本仓库的 `PreToolUse` 定义。新定义或变更后需再次审阅。详见 [Codex Hooks](https://developers.openai.com/codex/hooks/)。未信任时钩子不会执行，Harness 仍必须遵守[根规范](../AGENTS.md)的事前确认规则。

写入检查识别 `apply_patch` 和部分直接指定目标路径的 shell 写入或移动。静态检查识别测试文件名、目录、Python 测试类与函数、常用测试框架导入、前端用例与模拟调用。它无法拦截所有外部编辑器、动态拼接路径或任意脚本，也无法判定每段普通业务代码的用途。优先使用可审阅补丁，在执行和提交时再次检查。

后端 [pytest 配置](../backend/tests/pytest.ini)和 [coverage 配置](../backend/tests/.coveragerc)放在 `backend/tests/`。边界检查会识别正式 `pyproject.toml` 中的相关配置节，开发依赖组可正常声明工具包。测试数据也按名称检查，包括 `sample.test.json`、`fixture.json`、`report.mock.csv` 等。`application-test.yml` 和 `config/test.env` 及其样例属于后端运行环境。练习材料 `examples/<主题>/01-tests.patch` 按实际目标路径检查。没有测试标识的普通数据文件需要人工复核用途。
