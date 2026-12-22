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
| [app/agents/runner.py](app/agents/runner.py) | JSON 与原生表单的输出校验、原生流式事件、耗时和 Token 日志 |
| [app/agents/streaming.py](app/agents/streaming.py) | AG-UI 保留分片，校验完成事件及最终输出，隐藏供应商异常 |
| [app/models.py](app/models.py) | 离线模型基类、Azure OpenAI 和 OpenAI 兼容客户端、输出模式选择 |
| [app/config/](app/config/) | 服务配置样例与[模型文件模板](app/config/openai.example.yml)。本机私有文件不进入源码包或镜像 |
| [app/core/](app/core/) | 环境选择、配置、服务令牌、关联 ID 和请求日志 |

空项目由 FastAPI 提供 `/api/health`、`/health` 和 `/agents`，未开启鉴权时列表返回 `[]`。Agno 2.5.5 要求 AgentOS 至少有一个运行组件或数据库，注册后才创建 AgentOS。开发和测试环境提供 `/docs`、`/openapi.json`。如已有 `frontend/dist/index.html`，后端也能提供 `/home/`。镜像中页面由 Nginx 提供。

### 接入业务包

在 `app/agents/<id>/` 内维护独立业务。小型 Agent 可以仅包含 `__init__.py`、`agent.py` 和 `prompt.md`。输入输出、模型实现和规则变复杂时在同包拆分。共享配置从 [app/resources/](app/resources/) 读取。

业务包使用 [factory.py](app/agents/factory.py) 中的 `build_structured_agent` 构建实例。用 `AgentSpec` 绑定工厂、本地模型和请求类型，将导出的常量加入 [registry.py](app/agents/registry.py) 的 `AGENTS`。注册表是装配入口，业务包不反向导入注册表。`build_model(settings, local_type)` 始终要求显式提供离线模型类型。完整代码见[操作手册](../documents/Agent开发操作手册.md)。

| 调用方式 | 默认路径 | 输入 |
| --- | --- | --- |
| 业务 JSON | `POST /api/<id>` | `text` 和可选 `biz_id` |
| 原生表单 | `POST /agents/<id>/runs` | `message`、`stream` 等 Agno 表单字段 |
| AG-UI | `POST /api/<id>/agui` | `messages`、`threadId`、`runId` 等，返回 SSE |

只有业务 JSON 使用 `TextRequest` 和 `run_structured`。执行器将 `request.to_agent_input()` 的返回值作为用户消息，默认是去除首尾空白的 `text`。`biz_id` 单独传入 `user_id`，不能作为鉴权依据。

在业务包中继承 `TextRequest`，将子类传给 `AgentSpec.request`。如果新增字段仍使用默认映射，注册时会提示实现 `to_agent_input() -> str`。按[手册示例](../documents/Agent开发操作手册.md#扩展-json-请求字段)选择需要的字段，保持离线模型和云端提示词接受同一种输入。原生表单与 AG-UI 各自解析输入，共享限制需覆盖所有入口。自定义路径按[前端代理规则](../frontend/README.md#自定义接口代理)同步配置。

### 输出校验与失败处理

注册表要求工厂返回由 `build_structured_agent` 装配的普通与流式实例。直接返回未接入校验的 `Agent` 会在启动时被拒绝。原生表单的额外参数不能替换注册的输出模型。

| 入口 | 成功条件 | 模型异常或输出不合规 |
| --- | --- | --- |
| 业务 JSON | 返回符合模型的对象 | HTTP 502，`detail.code` 为 `<id>_failed` |
| 原生表单 `stream=false` | `status=COMPLETED`，`content` 为合规对象 | 同上 |
| 原生表单 `stream=true` | 默认返回校验过的 `RunContent` 和最终的 `RunCompleted` | 返回 `RunError`，不发送 `RunCompleted` |
| AG-UI | 拼接分片后核对完整结果及 `RUN_FINISHED` | 收到 `RUN_ERROR` 时丢弃已收分片 |

原生表单默认开启流式模式。若显式设置 `stream_events=false`，只保留结果或错误事件。需要确认完成事件时保持默认设置。流式响应的 HTTP 200 仅表示已建立连接。

Azure 适配器保留严格对象结构，将长度、数值范围、正则等约束留给本地 Pydantic 校验。字段名、嵌套对象和引用保持不变。选择支持[结构化输出](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/structured-outputs#unsupported-type-specific-keywords)的部署，按[生产验收步骤](../documents/Agent开发操作手册.md#生产配置与离线交付)实测模型。

OpenAI 兼容模式通过 Agno `OpenAILike` 调用 `POST /chat/completions`，使用 Bearer 鉴权和 `response_format.type=json_object`。Agno 在系统消息中添加输出字段说明。普通响应和流式最终结果均由 Pydantic 校验。配置与调试见[接入步骤](../documents/Agent开发操作手册.md#接入-openai-兼容接口)。

发生错误时用响应头 `X-Correlation-ID` 对照应用日志中的 `correlation_id`。Agno 的日志只保留级别、调用位置和关联 ID。模型错误由应用记录 Agent ID 与异常类型。公共工厂关闭 OpenAI SDK 的调试日志，避免记录请求正文。回归用例见 [HTTP](tests/test_http.py)、[注册表](tests/test_registry.py)、[Azure 模拟](tests/test_azure.py)和[兼容接口模拟](tests/test_openai.py)。

## 测试分包

`tests/` 保存 pytest 用例与隔离夹具。`app/` 只存正式实现，禁止测试导入和为断言增加业务分支。跨端验收从根目录的[平台测试工作包](../tests/README.md)运行。越界操作须先弹窗并获用户单次同意。

从 `backend/` 指定 `tests/` 下的文件或用例，pytest 会加载 [tests/pytest.ini](tests/pytest.ini)，自动启用异步用例。需要分支覆盖统计时使用 `uv run --locked pytest -q --cov --cov-report=term-missing tests/test_registry.py`。该命令按 [tests/.coveragerc](tests/.coveragerc) 统计 `app/`，结果只代表所选用例。IDE 工作目录设为 `backend/`，必要时显式传 `-c tests/pytest.ini`。

- 验证空项目、鉴权和错误处理时执行 `uv run --locked pytest -q tests/test_http.py`。
- 修改工厂、注册或模型适配时按 [Agno 规范](AGENTS.md#按修改选测试)选文件。协议探针只在 `tests/` 中使用，不参与服务启动。
- 静态资源验收前在 `frontend/` 完成 `npm ci` 和 `npm run build`，回到 `backend/` 运行 `uv run --locked pytest -q tests/test_ui_assets.py`。
- 修改环境和资源时核对[环境与配置](../README.md#3-环境与配置)和[资源交付范围](../README.md#资源交付范围)。环境文件中包含真实值时不可提交。
