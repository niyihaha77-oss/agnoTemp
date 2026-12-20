# 后端分包与运行路径

从仓库根执行 `cd backend`。开发配置默认是 `dev + local`，不依赖前端构建、数据库或模型密钥。

```sh
uv sync --locked
uv run --locked python -m app.main
```

打开 [健康检查](http://127.0.0.1:7777/api/health)、[已注册 Agent](http://127.0.0.1:7777/agents) 或 [接口文档](http://127.0.0.1:7777/docs)。需要热更新时，停止上面的进程并执行 `uv run --locked uvicorn app.main:app --reload --host 127.0.0.1 --port 7777 --no-access-log`。编辑提示词或 YAML 后重启进程。

## 一条工单怎样经过后端

| 顺序 | 文件 | 责任 |
| --- | --- | --- |
| 启动 | [app/main.py](app/main.py)、[app/application.py](app/application.py) | 读取配置，按注册表装配 AgentOS、业务路由、AG-UI 与中间件 |
| 工厂 | [agents/triage.py](app/agents/triage.py)、[agents/factory.py](app/agents/factory.py) | `build_triage_agent` 传入 Agent ID `triage`、名称和输出类型。公共工厂加载 `triage.md`，装配普通或流式实例 |
| 注册 | [agents/registry.py](app/agents/registry.py) | 每个 `AgentSpec` 提供工厂、本地模型、业务请求类型和描述。普通与流式实例共用模型，分别处理结构化结果和分片 |
| 请求进入 | [core/observability.py](app/core/observability.py) | 校验服务令牌，创建或透传 `X-Correlation-ID` |
| HTTP | [api/router.py](app/api/router.py)、[schemas/triage.py](app/schemas/triage.py) | `POST /api/triage` 将 JSON 解析成 `TriageRequest` |
| 执行 | [services/runs.py](app/services/runs.py)、[agents/triage.py](app/agents/triage.py) | 以 `agent.arun` 执行，检查运行状态和 `Triage` 输出 |
| 工单规则 | [resources/triage.json](app/resources/triage.json)、[domain/triage_rules.py](app/domain/triage_rules.py) | 校验非空字段、重复名称、唯一的末尾兜底项，提供分类与处理组 |
| 离线 | [infrastructure/local.py](app/infrastructure/local.py)、[domain/triage.py](app/domain/triage.py) | `LocalTriageModel.render` 调用确定性分诊规则 |
| Azure | [infrastructure/models.py](app/infrastructure/models.py)、[prompts/triage.md](app/prompts/triage.md) | 使用部署名、提示词与输出结构请求远端模型 |
| 流式 | [agents/streaming.py](app/agents/streaming.py) | `POST /api/triage/agui` 走 AG-UI 适配器，逐片传输，完成前校验输出 |

业务 HTTP、Agno 原生 `/agents/triage/runs` 和 AG-UI 是三个并列入口。原生接口接受表单，AG-UI 接受带 `messages` 的事件请求。只有业务 HTTP 入口应用 `TextRequest` 与 `run_structured`。共享约束放在模型输出、公共中间件或各入口都能到达的位置。

## 测试分包

`tests/` 保存 pytest 用例与隔离夹具。`app/` 只存正式实现，禁止测试导入和为断言增加业务分支。跨端验收从根目录的[平台测试工作包](../tests/README.md)运行。越界操作须先弹窗并获用户单次同意。

从 `backend/` 指定 `tests/` 下的文件或用例，pytest 会加载 [tests/pytest.ini](tests/pytest.ini)，自动启用异步用例。需要分支覆盖统计时使用 `uv run --locked pytest -q --cov --cov-report=term-missing tests/test_registry.py`。该命令按 [tests/.coveragerc](tests/.coveragerc) 统计 `app/`，结果只代表所选用例。IDE 工作目录设为 `backend/`，必要时显式传 `-c tests/pytest.ini`。

## 常见修改

- 增加分类时，在 `app/resources/triage.json` 的兜底分类前增加一项，补充独立的前后端验收用例。离线模型按顺序匹配关键词。云模型收到同一份规则生成的指令，仍需单独验证实际输出。重启后端并重建调试台。
- 新增 Agent 时参照[文档摘要练习](../documents/从零开发文档摘要Agent.md)和 [Agno 专用规范](AGENTS.md)，实现工厂和本地模型后，在 `agents/registry.py` 增加一条定义即可装配三种入口。`build_model(settings, local_type)` 必须指定本地模型。[自定义接口](../frontend/README.md#自定义接口代理)使用同源固定路径，路径无效、占用页面或健康检查地址、重复注册都会阻止启动。
- 使用 `SPRING_PROFILES_ACTIVE` 选择 `dev`、`test` 或 `prod`。预检和服务启动共用 [core/profile.py](app/core/profile.py)，设置 `APP_ENV` 会报错。调整配置时查看 [core/config.py](app/core/config.py) 和 [config](app/config)。环境文件含真实值时不可提交。
- 非敏感业务规则可放在 [resources/](app/resources) 及其子目录，如 `app/resources/knowledge/terms.json`。从 `APP_DIR / "resources"` 读取，新增文件不会自动合并进应用配置。Docker 和独立服务保留小写 `.json`、`.yaml`、`.yml` 资源的相对路径。按[资源交付范围](../README.md#资源交付范围)命名。`*.env*` 不区分大小写，`rules.environment.json` 也会被排除，业务规则可用 `rules.json`。文件名过滤无法识别内容，提交前检查资源中没有凭据或业务原文。
- 只做后端开发可运行 `uv run --locked pytest -q tests/test_triage.py tests/test_triage_api.py`。先构建前端再运行 [静态页面测试](tests/test_ui_assets.py)，它与[平台冒烟](../tests/integration/smoke.py)共用入口解析逻辑。示例 Agent 名称由[工厂测试](tests/test_agent.py)核对。

[项目技术规范](../README.md) · [完整练习](../documents/Agent开发操作手册.md) · [项目文件树](../README.md#项目文件树)
