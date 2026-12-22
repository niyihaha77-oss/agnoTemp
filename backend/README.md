# 后端分包与运行路径

从仓库根执行 `cd backend`。开发配置默认是 `dev + local`，不依赖前端构建、数据库或模型密钥。

```sh
uv sync --locked
uv run --locked python -m app.main
```

打开 [健康检查](http://127.0.0.1:7777/api/health)、[已注册 Agent](http://127.0.0.1:7777/agents) 或 [接口文档](http://127.0.0.1:7777/docs)。需要热更新时，停止上面的进程并执行 `uv run --locked uvicorn app.main:app --reload --host 127.0.0.1 --port 7777 --no-access-log`。编辑提示词或 YAML 后重启进程。

## 请求路径

| 入口 | 职责 |
| --- | --- |
| [app/main.py](app/main.py) | 读取配置，设置日志，启动 Uvicorn |
| [app/application.py](app/application.py) | 组装 FastAPI、鉴权中间件、静态页面和按需启用的 AgentOS |
| [app/api.py](app/api.py) | 健康检查、按请求类型生成 JSON 路由、转译 HTTP 错误 |
| [app/agents/registry.py](app/agents/registry.py) | 注册业务包，检查重复 ID、重叠路径与流式输出契约 |
| [app/agents/factory.py](app/agents/factory.py) | 定义 `AgentSpec`，加载提示词并创建普通或流式实例 |
| [app/agents/runner.py](app/agents/runner.py) | `TextRequest`、JSON 执行、结构化校验、耗时和 Token 日志 |
| [app/agents/streaming.py](app/agents/streaming.py) | AG-UI 保留分片，校验完成事件及最终输出，隐藏供应商异常 |
| [app/models.py](app/models.py) | 本地模型适配基类和 Azure OpenAI 客户端装配 |
| [app/core/](app/core/) | 环境选择、配置、服务令牌、关联 ID 和请求日志 |

空项目由 FastAPI 提供 `/api/health`、`/health` 和 `/agents`，未开启鉴权时列表返回 `[]`。Agno 2.5.5 要求 AgentOS 至少有一个运行组件或数据库，注册后才创建 AgentOS。开发和测试环境提供 `/docs`、`/openapi.json`。如已有 `frontend/dist/index.html`，后端也能提供 `/home/`。镜像中页面由 Nginx 提供。

### 接入业务包

在 `app/agents/<id>/` 内维护独立业务。小型 Agent 可以仅包含 `__init__.py`、`agent.py` 和 `prompt.md`。输入输出、模型实现和规则变复杂时在同包拆分。共享配置从 [app/resources/](app/resources/) 读取。

业务包使用 [factory.py](app/agents/factory.py) 中的 `build_structured_agent` 构建实例。用 `AgentSpec` 绑定工厂、本地模型和请求类型，将导出的常量加入 [registry.py](app/agents/registry.py) 的 `AGENTS`。注册表是装配入口，业务包不反向导入注册表。`build_model(settings, local_type)` 对两种模型提供方都要求显式提供离线模型类型。完整代码见[操作手册](../documents/Agent开发操作手册.md)。

| 调用方式 | 默认路径 | 输入 |
| --- | --- | --- |
| 业务 JSON | `POST /api/<id>` | `text` 和可选 `biz_id` |
| 原生表单 | `POST /agents/<id>/runs` | `message`、`stream` 等 Agno 表单字段 |
| AG-UI | `POST /api/<id>/agui` | `messages`、`threadId`、`runId` 等，返回 SSE |

三条路径并列。只有业务 JSON 使用 `TextRequest` 和 `run_structured`。执行器把正文传给模型，将可选的 `biz_id` 作为运行标识传入 `user_id`，它不代表经过认证的用户。扩展请求字段时同步实现映射并核对其他协议。共享业务限制需覆盖所有入口。自定义路径按[前端代理规则](../frontend/README.md#自定义接口代理)同步配置。

## 测试分包

`tests/` 保存 pytest 用例与隔离夹具。`app/` 只存正式实现，禁止测试导入和为断言增加业务分支。跨端验收从根目录的[平台测试工作包](../tests/README.md)运行。越界操作须先弹窗并获用户单次同意。

从 `backend/` 指定 `tests/` 下的文件或用例，pytest 会加载 [tests/pytest.ini](tests/pytest.ini)，自动启用异步用例。需要分支覆盖统计时使用 `uv run --locked pytest -q --cov --cov-report=term-missing tests/test_registry.py`。该命令按 [tests/.coveragerc](tests/.coveragerc) 统计 `app/`，结果只代表所选用例。IDE 工作目录设为 `backend/`，必要时显式传 `-c tests/pytest.ini`。

- 验证空项目、鉴权和错误处理时执行 `uv run --locked pytest -q tests/test_http.py`。
- 修改工厂、注册或模型适配时按 [Agno 规范](AGENTS.md#按修改选测试)选文件。协议探针只在 `tests/` 中使用，不参与服务启动。
- 静态资源验收前在 `frontend/` 完成 `npm ci` 和 `npm run build`，回到 `backend/` 运行 `uv run --locked pytest -q tests/test_ui_assets.py`。
- 修改环境和资源时核对[环境与配置](../README.md#3-环境与配置)和[资源交付范围](../README.md#资源交付范围)。环境文件中包含真实值时不可提交。
