# 平台测试工作包

项目只有三处测试目录。测试可以调用正式模块，正式模块不得反向引用测试。提交时将用例、模拟、夹具、快照和测试专用配置放在对应位置。

| 目标 | 位置 | 适合放入的内容 |
| --- | --- | --- |
| 平台验收 | [integration/](integration/) | 注册清单与样例一一对应、HTTP 与流式结果一致、部署页面和静态资源 |
| 质量评测 | [evals/](evals/) | 单个入口的独立 JSONL 样例、严格结果比对与耗时 |
| 镜像交付 | [packaging/](packaging/) | 构建中止、保留旧包、legacy 目录、逐层校验、损坏归档 |
| 开发环境与服务模板 | [scaffold/](scaffold/) | 手册示例、工具版本与失败提示、Git 忽略规则、团队钩子保留、本机资料排除、名称替换与拒绝覆盖 |
| 协作机制 | [governance/](governance/) | 写入前的模拟补丁、暂存区、拒绝、超时和单次授权 |
| 后端 | [backend/tests/](../backend/tests/) | pytest 用例、服务夹具、模型模拟、HTTP 和页面集成 |
| 前端 | [frontend/tests/](../frontend/tests/) | Vitest 配置、测试类型、DOM 模拟、SSE、契约、React 交互与浏览器验收 |

## 测试数据交付

将合成数据放在 `tests/`、`backend/tests/` 或 `frontend/tests/`，例如 `tests/integration/data/events.jsonl`、`backend/tests/data/catalog.json`、`frontend/tests/browser.json`。独立服务支持小写的 `.json`、`.jsonl`、`.yaml`、`.yml`、`.csv`、`.txt`。提交后数据随开发包交付，三处测试目录都不进入 Docker 构建上下文。JSONL、CSV 和 TXT 夹具保留原始换行，便于复现分片与换行问题。

检查[资源交付范围](../README.md#资源交付范围)时，运行下方 `tests.scaffold.test_template` 模块。它会在临时目录验证 Git 忽略规则、ZIP 文件内容和独立服务。Docker 用例使用合成文件和项目的 `.dockerignore`，由 BuildKit 导出实际可复制的文件清单，无需拉取基础镜像。没有可用的 Linux 容器引擎时该用例跳过，交付前应在可用环境补验。

## 离线评测

在 `tests/evals/<id>.jsonl` 中为指定入口编写独立的脱敏用例。入口 ID 遵循[共享命名规则](../README.md#agent-id)。每行包含唯一的用例 `id`、对象型 `input` 和 `expected`。在仓库根执行 `uv run python -m tests eval <id> --port 7777`。只接受免令牌的本机 `local` 服务，比较 JSON 对象，区分布尔值和数值。命令只报告用例 ID、结果和耗时。空数据、重复 ID、请求失败或结果不符时返回非零退出码。参见[手册示例](../documents/Agent开发操作手册.md#离线评测示例)。

涉及工具写入时，在 `backend/tests/entries/` 用内存夹具或隔离存储独立核对前置条件、实际写入值和次数，拒绝时应无写入。只约束必要顺序，允许独立查询交换次序。禁止用模型回复或日志计数代替状态断言。

从 `backend/` 运行 `uv run --locked pytest -q tests/test_composition.py::test_local_tool_effects_match_across_protocols`。这个[通用探针](../backend/tests/test_composition.py)让模型固定回复成功，分别检查 JSON、原生表单、原生流和 AG-UI 是否先校验本次值，再恰好写入一次。无需注册业务入口。

在 `backend/` 按需选择以下离线用例，用合成工具核对实际效果与运行记录。

| 验收目标 | `uv run --locked pytest -q` 后追加的用例 |
| --- | --- |
| 参数约束、未绑定与未审批时零写入 | `tests/test_capabilities.py::test_tool_constraints_apply_before_effects tests/test_capabilities.py::test_unavailable_or_unapproved_tool_never_writes` |
| Team 委派与 Workflow 并行步骤在超时后退出 | `tests/test_harness.py::test_deadline_stops_delegated_and_parallel_workers` |
| 主动取消只影响所属运行 | `tests/test_control.py::test_cancelling_a_team_only_drains_its_own_workers` |
| 同名工具的调用方、组件限额、日志与本机追踪的用量及脱敏 | `tests/test_tracing.py::test_delegated_tool_metrics_and_owner` |

## 在根目录运行

使用 uv 和 Python 3.13。按本次变更选命令，`check` 必须给出具体模块或用例。镜像脚本回归需要 Bash，Windows 可用 Git Bash。

```sh
uv run python -m tests check tests.governance.test_boundaries
uv run python -m tests check tests.integration.test_smoke
uv run python -m tests check tests.evals.test_evaluation
uv run python -m tests check tests.packaging.test_build
uv run python -m tests check tests.packaging.test_docker_archive
uv run python -m tests check tests.scaffold.test_template
uv run python -m tests check tests.scaffold.test_environment
```

只检查后端或前端时，按[后端命令表](../backend/AGENTS.md)和[前端命令表](../frontend/AGENTS.md)选择文件。失败后先复现具体用例，修复后复验所在文件。保留断言和超时，只有明确的依赖变化才扩大验证范围。未经用户本轮明确要求不跑无筛选全量。

后端覆盖率目标为 80%，按[后端测试说明](../backend/README.md)选择文件并启用 `--cov`。记录用例范围和分支覆盖结果。

### 本地复现 GitHub Actions

[Scaffold checks](../.github/workflows/boundaries.yml) 在拉取请求和推送到 `main` 时运行。先检查测试边界、源码包和独立服务中的三个开发技能，再验证空项目、实际注册清单、组合调用、执行限制、工具、日志脱敏、本机追踪和[手册示例](../documents/Agent开发操作手册.md)。技能检查核对文件与元数据，不调用模型。[自动选择和确认流程](../documents/Agent开发操作手册.md#先确认架构)需在 Codex 会话中验证。

工作流使用 Ubuntu、Python 3.13、uv、Node.js 22 和 pnpm。准备好 Git 和这些工具后（pnpm 可用 `corepack enable pnpm` 启用），从项目根目录执行以下命令。

```sh
python -X utf8 scripts/check_boundaries.py --no-dialog
python -X utf8 -m tests check tests.governance.test_boundaries
python -X utf8 -m tests check tests.scaffold.test_template.TemplateTest.test_documented_zip_matches_project_folder_and_readme tests.scaffold.test_template.TemplateTest.test_git_ignores_local_files_but_keeps_team_hooks tests.scaffold.test_template.TemplateTest.test_zip_preserves_resources_and_fixture_bytes
python -X utf8 -m tests check tests.scaffold.test_template.TemplateTest.test_standalone_copy_omits_local_data_and_rejects_overwrite
python -X utf8 -m tests check tests.scaffold.test_environment.EnvironmentTest.test_runtime_requirements_match_uv_lock tests.packaging.test_build.BuildTest.test_container_uses_nginx_upstream_with_local_env tests.evals.test_evaluation tests.scaffold.test_environment.EnvironmentTest.test_preflight_identifies_worktree_instructions_and_registry tests.scaffold.test_environment.EnvironmentTest.test_hooks_hint_checks_the_resolved_pre_commit_file tests.integration.test_smoke.SmokeTest.test_unicode_catalog_paths_are_encoded_once_for_http tests.integration.test_smoke.SmokeTest.test_requires_matching_run_thread_and_message_even_without_response_header tests.integration.test_smoke.SmokeTest.test_slow_run_budget_applies_to_posts_only tests.integration.test_smoke.WorkflowSmokeTest tests.integration.test_smoke.PlatformTest tests.integration.test_migration tests.scaffold.test_environment.EnvironmentTest.test_nested_service_keeps_the_parent_hook_configuration
uv run --directory backend --locked pytest -q tests/test_http.py::test_empty_registry_serves_health_and_catalog tests/test_registry.py::test_one_definition_registers_json_native_and_stream tests/test_registry.py::test_project_catalog_matches_acceptance_ids
uv run --directory backend --locked pytest -q tests/test_agent.py tests/test_http.py::test_runtime_checks_the_serialized_object tests/test_http.py::test_agui_stream_has_deltas_and_typed_final_content tests/test_http.py::test_agui_checks_delivered_object tests/test_http.py::test_agui_preserves_omitted_defaults tests/test_http.py::test_agui_normalizes_the_delivered_text tests/test_http.py::test_non_json_numbers_do_not_log_success tests/test_http.py::test_agui_delivers_the_normalized_object tests/test_http.py::test_local_aliases_across_protocols
uv run --directory backend --locked pytest -q tests/test_registry.py::test_registration_resolves_recursive_output_schemas tests/test_registry.py::test_unusable_routes_are_rejected tests/test_composition.py tests/test_harness.py tests/test_control.py tests/test_multipart.py tests/test_capabilities.py tests/test_observability.py tests/test_tracing.py
corepack enable pnpm
(cd frontend && pnpm install --frozen-lockfile)
(cd frontend && pnpm test tests/Workbench.test.tsx tests/stream.test.ts tests/agents.test.ts tests/contracts.test.ts tests/proxy.test.ts)
if [ -d backend/tests/entries ]; then uv run --directory backend --locked pytest -q tests/entries; fi
if [ -d frontend/tests/entries ]; then (cd frontend && pnpm test tests/entries/); fi
uv run --project backend --locked python -X utf8 -m tests check tests.scaffold.test_delivery.DeliveryTest.test_current_project
uv run --project backend --locked python -X utf8 -m tests check tests.scaffold.test_handbook
```

若本机的 `python` 版本与 3.13 不同，可在前四条命令前加 `uv run`，根目录 `.python-version` 会使其选用 3.13。第四条用 uv 对比 Docker 运行依赖与锁文件，并用 Bash 验证容器内部监听和 Nginx 上游一致。无需启动 Docker，Windows 可用 Git Bash。本地 `git hook run pre-commit` 仅检查暂存区。

使用 Bash 在仓库根执行上述命令。前端步骤在子目录运行，Corepack 才能读取 `frontend/package.json` 中固定的 pnpm 版本。`test_current_project` 用当前交付源码启动隔离的免令牌 `local` 服务，复用工作区前端依赖执行 `platform`。原生清单、公开清单、`SAMPLES` 和 `previewCases` 的 ID 必须一致，包括使用通用 JSON 展示的入口。零业务时验证空清单和调试台引导页。

新增入口的接口测试放在 `backend/tests/entries/test_*.py`，前端契约和组件测试放在 `frontend/tests/entries/*.test.ts(x)`。GitHub 和 Forgejo 在目录存在时分别运行这两组用例。已有项目要把入口测试纳入这一步，需移入对应目录并调整相对导入。只在有测试时创建目录。

慢任务可给 `test_current_project` 设置环境变量 `AGENT_TEST_RUN_TIMEOUT=45`，CI 在仓库变量中设置同名秒数。它只向本次 `platform` 传递 `--run-timeout 45`，不改服务配置。省略或留空时沿用快检时限。单次等待可设为 1 至 3600 秒，联调子进程仍限 300 秒，CI 作业仍限 15 分钟。耗时超过这些限制时，单独运行[本机平台验收](#本机平台验收)。

`tests.scaffold.test_handbook` 在临时副本中从手册提取示例，先验证接口与注册清单，再执行前端类型检查、契约测试、构建和组合调用。首次运行需下载依赖。手册中的 shell 代码不会被执行。

### 手册完整演练

在干净脚手架中按[本机平台验收](#本机平台验收)准备浏览器，启动 Docker，确认开发环境预检通过。从仓库根执行下列命令。它包含手册的构建和示例测试，无需为同一次演练重复构建。

```sh
uv run python scripts/check_env.py --require-docker
uv run --project backend --locked python -X utf8 -m tests check tests.scaffold.test_delivery.DeliveryTest.test_handbook_deployment
```

完整演练只在临时副本登记手册中的四个入口，使用独立端口。依次验证 Vite 代理、接口与 React 联调、JSONL 评测、响应头与日志及 SQLite 追踪联查，记录入口清单与 multipart 基线，再构建独立 Compose 项目，对比两端契约并核对入口和分块缓存策略、网关与应用日志的关联、413 拒绝记录、部署页面及容器退出码 0。结束时清理本次副本、容器、网络与项目镜像。演练使用内置 `local` 模型，不复制本机密钥。日常 CI 只运行上面的定向检查。

### 自建仓库的工作流

[自建仓库工作流](../.forgejo/workflows/ci.yml)在 Gitea 或 Forgejo 上执行同一组检查。通过 uv 调用 Python，优先使用运行器已有的 pnpm。运行器负责检出源码，需预装 Git 2.36+、uv 0.11+、Bash 和带 Corepack 的 Node.js 22。uv 按根目录的 `.python-version` 选择 Python 3.13。请按运行器标签设置 `runs-on`，Gitea 项目将工作流放在 `.gitea/workflows/`。变更检查项时同步两份工作流及上面的复现命令。

### 本机平台验收

按[快速启动](../README.md)启动免令牌的 `local` 服务。命令从项目根目录执行，默认端口为 7777，其他端口加 `--port`。按目标选一条即可。脚手架默认未注册 Agent，健康检查和空清单仍必须通过。

| 目标 | 命令 | 范围 |
| --- | --- | --- |
| 只验接口 | `uv run python -m tests smoke` | Python 标准库检查原生清单、公开入口、HTTP JSON 与 AG-UI 或步骤流 |
| 验收静态资源 | `uv run python -m tests smoke --check-page` | 另查入口 HTML、脚本、样式及 React、Ant Design、契约分块的引用和响应类型，不执行页面脚本 |
| Vite 代理联调 | `uv run python -m tests platform --port 5173` | 接口检查加 [jsdom 组件联调](../frontend/tests/Workbench.live.test.tsx)，使用当前源码 |
| 部署验收 | `uv run python -m tests platform --check-page` | 接口、静态资源、组件联调及[部署页面浏览器测试](../frontend/tests/Workbench.deployed.test.ts) |

可选 `platform --screenshots` 包含 `--check-page`。部署页面在填写样例、执行入口之前保存 1280×720、320×844、390×844 三个视口下的整页图。浏览器按 `zh-CN`、UTC 和 1 倍缩放打开。每次新建 `dist/screenshots-*/`，其中 `environment.json` 记录平台、浏览器版本、语言、时区、像素比、浏览器时间和首页响应的 HTTP 日期。品牌文字存在时还记录其实际字体。HTTP 日期以 UTC 表示，容器本地时区须另查。仅限合成数据，初始页也可能包含业务名称和示例。截图不进入交付包，视觉差异需人工核对。

默认快检保留接口请求的 10 秒套接字超时，以及组件和浏览器原有的等待时间。慢任务可加 `--run-timeout 45`（1 至 3600 秒），只调整 POST 的套接字超时和 `platform` 等待单次运行响应与结果的时间。传输中的数据和心跳会重置套接字的空闲计时。健康检查、清单、静态资源、[浏览器自身时限](../frontend/README.md#入口能力与连接)和服务执行预算保持不变。验收超时不代表服务端已停止，重试前先查 `run.finished`。

`platform` 运行前先在 `frontend/` 执行 `pnpm install --frozen-lockfile`。部署验收还会在执行命令的机器上依次尝试 Playwright 管理的 Chromium、已安装的 Chrome 和 Edge。没有可用浏览器时，在 `frontend/` 执行 `pnpm exec playwright-core install chromium`，再回到根目录。离线环境提前准备浏览器。启动失败会返回非零退出码。

`smoke --check-page` 按入口的 `application-name` 元数据（`Agno Agent Workbench`）、React 挂载节点 `#root`、入口脚本、样式和分块检查构建产物。页面标题、描述和 Agent 名称可独立调整。部署旧页面或其他应用时，请从当前提交重建并确认端口。

`platform` 核对前后端注册清单。空项目验证接入指引和连接状态，不调用模型。注册后使用每个入口的首条[页面样例](../frontend/tests/previewCases.ts)分别运行流式和 JSON 请求。

`smoke` 和 `platform` 校验首尾运行 ID。AG-UI 还须回传本次线程 ID，消息按 `messageId` 开始、传递分片并结束。清单声明 `step-id` 时，每个 Workflow 步骤都必须有标识。所有步骤结束后只能发送一条最终结果。收到 `RUN_ERROR`、跨运行事件、重复或缺失边界时验收失败。

`platform --check-page` 串行执行组件联调和浏览器用例。浏览器打开目标端口的 `/home/index.html`，检查 320 和 390 像素宽度下的页面溢出，并对每条样例用两种协议核对请求路径、预览、JSON 和流式完成事件。每次运行还会核对请求头、响应头和诊断查询命令中的关联 ID。该检查不访问追踪库。目标设备上的布局和键盘体验仍需人工确认。

在 [previewCases.ts](../frontend/tests/previewCases.ts) 用业务 ID 登记页面样例。定制组件第一条 `text` 对应调试台默认示例，通用页面从样例填入正文。附加参数 `fields` 用于 HTTP JSON 和 Workflow 步骤流。

| 展示方式 | `expected` | `visible` 和可选的 `absent` |
| --- | --- | --- |
| 通用 JSON | 独立填写完整对象，额外字段、缺失字段或数值类型变化均失败 | 按预览中的 JSON 文本片段匹配，包含嵌套字段值，排除旁边的步骤列表 |
| 定制组件 | 可指定需核对的关键字段 | 填写应出现和禁止出现的完整文本行 |

浏览器对每条样例执行 HTTP 和流式两种调用，分别核对预览和 JSON。默认两种调用的结果须一致。带参数的 HTTP JSON 和只传正文的 AG-UI 若有差异，用 `stream` 单独声明流式结果的完整 `expected`、`visible` 和可选 `absent`。涉及判断时覆盖正反例，详见[开发手册](../documents/Agent开发操作手册.md#登记页面验收预期)。

在 `frontend/` 执行 `pnpm test tests/agents.test.ts` 可检查定制组件、默认输入、样例和代理规则。`test_current_project` 与 `platform` 还会检查真实清单中每个入口的 JSON 与流式路径能否命中开发和预览代理，覆盖通用页面。路径按原文登记，传输时自动编码。同名入口通过 ID 选择并核对展示名。新增[自定义接口](../frontend/README.md#自定义接口代理)后先通过 Vite 联调，再做容器验收。

`smoke` 在调用前比对 `/api/v1/catalog`、三种原生清单与 [SAMPLES](integration/smoke.py)。每个公开入口都需要独立的合成输入与预期输出。用 `Sample.json_path` 和 `stream_path` 指定非默认路径，用 `fields` 提交附加 JSON 字段。Workflow 用 `stepId` 核对同名步骤配对，存在固定完成顺序时还可设置 `steps`。AG-UI 只接收正文，若与带参数的 HTTP 结果有意不同，单独提供 `stream_expected`。`platform` 还会核对清单能力、页面预期、`/openapi.json` 路由和页面选择器。

在 `backend/` 运行 `uv run --locked pytest -q tests/test_control.py tests/test_harness.py`。核对心跳、取消、后台和恢复请求被拒绝、显式会话库的传递，以及迟到结果被丢弃后只记录一次超时。用例使用合成输入和内存存储，无需配置数据库。浏览器等待时限与事件配对分别在 `frontend/tests/contracts.test.ts`、`frontend/tests/stream.test.ts` 验证。部署页面检查窄屏请求示例、步骤编号和诊断元数据。

短 JSON 可以只含一个文本分片。冒烟检查会拒绝 `RUN_ERROR`、重复开始或完成、缺失或不完整的内容和 JSON 结果不一致。需要验证多分片行为时，使用专门的长样例和接口断言。

## 迁移验收

[迁移命令](integration/migration.py)只读访问 `127.0.0.1` 上的免令牌 `local` 服务，先检查健康状态与公开清单，不跟随跳转。仅用合成数据。在同一份源码目录中分别对旧版、新版执行，按[存储恢复步骤](../documents/Agent开发操作手册.md#存储恢复与上传契约)选取真实存在的稳定资源。

```sh
uv run python -m tests migration --port 17777 --record release1 --get /api/v1/catalog
uv run python -m tests migration --port 18777 --compare release1 --get /api/v1/catalog
```

- `--get` 可重复，使用不含查询参数、片段和凭据的原始路径，顺序保持一致。检查 HTTP 200、非空内容、MIME 类型、长度和 SHA-256。`dist/release1.migration.json` 只保存路径摘要和比对元数据，不覆盖已有基线。
- `--uploads` 可单独使用。它比较 `/openapi.json` 的 POST、PUT、PATCH 中 multipart 路径、请求体必填标记和表单结构，解析 FastAPI 的顶层组件引用。没有表单时返回失败。它不会发送文件，实际上传须另跑[后端用例](../backend/tests/test_multipart.py)及项目的旧客户端。
- 失败时先按序号核对路径、数据卷和下载字节。契约摘要变化时比对两个版本的 OpenAPI，确认兼容性再更新基线。迁移命令本身的回归可运行 `uv run python -m tests check tests.integration.test_migration`。

## 越界确认

1. **写入前**，团队成员和 Harness 先确认目的目录。移动或复制时同时确认来源和目标。应用外部补丁前需人工审阅全部路径和内容，无法完整识别时按越界处理。遇到测试要写入正式文件、从测试目录移出、正式代码导入测试或混用测试配置时，立即暂停。通过交互弹窗列出路径、拟执行动作、原因和建议位置。只有用户明确同意才可执行所列动作。不得自动选择、缓存同意或另换工具绕过。
2. **执行前**，`python -m tests` 和 `scripts/new_service.py` 检查项目，后端 pytest、前端 `pnpm run dev`、`pnpm test`、`pnpm run build` 各自检查对应工程。`bash build_.sh dist` 检查工作区，Docker 构建阶段独立检查进入镜像的源码。通过外部编辑器改动后，可在根目录运行 `uv run python scripts/check_boundaries.py`。
3. **提交前**，Git 钩子读取暂存区的文件，检查 Git 识别出的重命名和复制的来源与目标。部分暂存时检查将要提交的那份内容。每次授权只针对当前动作，后续提交或构建仍会重新判断。

交互检查通过 Windows 原生对话框或其他桌面系统的 Tk 窗口确认。默认选“否”。拒绝、关闭、超过 90 秒、无法显示窗口都停止操作。CI、Docker 构建阶段和 `--no-dialog` 模式遇到越界直接失败。将测试移回对应目录，再重新运行原命令。

正式模块中的 `spec_reader.py`、`from .spec_reader import …` 或 `def test_connection()` 可能命中测试标记。若实际表达产品规范或连接探测，建议用 `specification_reader.py` 和 `probe_connection`。已触发时仍须先暂停并取得本次弹窗确认，再改名、同步引用和复验。对外路由及已发布的操作标识须单独核对。真实测试移到测试目录。

### 新克隆启用保护

Git 2.36 及以上可用 `git hook run`。新克隆需自行启用本地钩子；`scripts/check_env.py` 按 Git 实际生效的 `pre-commit` 路径和文件可执行性给出提示。自定义目录请核对是否已接入边界检查。最终用 `git hook run pre-commit` 确认。需要阻止不合格的提交合并时，在仓库规则中将 `boundaries` 和 `starter` 设为必需检查。

先审阅 [Git 钩子](../.githooks/pre-commit)、[Codex 钩子定义](../.codex/hooks.json)、[写入检查](../scripts/codex_boundary.py)和[边界检查](../scripts/check_boundaries.py)。确认 uv 可用，检查机器上是否已有 Git 钩子配置和本地 `.git/hooks/pre-commit`。

```sh
git config --show-origin --get core.hooksPath
git rev-parse --git-path hooks/pre-commit
```

仅当服务根目录就是 Git 仓库根目录、第一条无输出且第二条指向的位置没有现有钩子时执行下列命令。子目录服务使用[多项目仓库](#多项目仓库)的做法。

```sh
git config --local core.hooksPath .githooks
git hook run pre-commit
uv run python scripts/check_boundaries.py --no-dialog
```

已有钩子时保留原配置，把 `uv run python -X utf8 scripts/check_boundaries.py --staged` 接入原有提交前流程，并传递非零退出码。提交前流程和远端检查的范围见[本地复现 GitHub Actions](#本地复现-github-actions)。

使用 Codex CLI 时，在可信 Git 工作区打开 `/hooks`，审阅并信任本仓库的 `PreToolUse` 定义。新定义或变更后需再次审阅。详见 [Codex Hooks](https://developers.openai.com/codex/hooks/)。未信任时钩子不会执行，Harness 仍必须遵守[根规范](../AGENTS.md)的事前确认规则。

### 多项目仓库

在服务目录执行 `git rev-parse --show-prefix`。非空表示当前服务在仓库子目录中。保留父仓库已有的 `core.hooksPath`，从仓库根把下面第二条命令接入已有的提交前流程，传递非零退出码。路径换成实际服务目录。第一条用于单独检查工作区。

```sh
uv run --quiet --directory "services/my-service" python -X utf8 scripts/check_boundaries.py --no-dialog
uv run --quiet --directory "services/my-service" python -X utf8 scripts/check_boundaries.py --staged
```

暂存检查只检查服务内的变更，从 Git 索引按仓库前缀读取将要提交的内容。其他项目由各自的检查负责。跨服务移动仍需核查来源与目标。Codex 钩子默认从 Git 根加载，父仓库接入时需在原有钩子中明确将 `--directory` 指向该服务，保留输入事件与退出码。确认本地钩子可信且能执行。

### 检查范围

写入检查识别 `apply_patch` 和部分直接指定目标路径的 shell 写入或移动。静态检查识别测试文件名、目录、Python 测试类与函数、常用测试框架导入、前端用例与模拟调用。它无法拦截所有外部编辑器、动态拼接路径或任意脚本，也无法判定每段普通业务代码的用途。优先使用可审阅补丁，在执行和提交时再次检查。

后端 [pytest 配置](../backend/tests/pytest.ini)和 [coverage 配置](../backend/tests/.coveragerc)放在 `backend/tests/`。边界检查会识别正式 `pyproject.toml` 中的相关配置节，开发依赖组可正常声明工具包。测试数据也按名称检查，包括 `sample.test.json`、`fixture.json`、`report.mock.csv` 等。`application-test.yml` 和 `config/test.env` 及其样例属于后端运行环境。没有测试标识的普通数据文件需要人工复核用途。
