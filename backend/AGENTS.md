# 后端协作规范 · Agno

继承[根规范](../AGENTS.md)。本文件的命令从 `backend/` 执行。包职责和请求链路见 [README](README.md)。

## 写一个 Agent

1. 默认注册表为空。空项目由 FastAPI 提供健康检查和空的 `GET /agents`。禁止为了初始化 AgentOS 放入业务样例、虚构响应或创建多余的数据库。首个 Agent 注册后才装配 AgentOS。
2. 遵循[命名规则](../README.md#agent-id)。业务工厂、输出模型、离线实现和提示词放在 `app/agents/<id>/`，工厂和模型放在 `agent.py`，提示词使用 `prompt.md`。复杂规则或外部系统适配按实际职责拆分。共享配置从 `app/resources/` 读取。
3. 从 [factory.py](app/agents/factory.py) 导入 `AgentSpec` 和 `build_structured_agent`。工厂接收 `model` 和仅限关键字的 `streaming=False`，两种实例使用相同的 ID 和 Pydantic 输出类型。指定明确的空值、枚举、长度、未知字段和跨字段约束。使用项目维护的指令，将用户正文视作待处理数据。
4. 从 [models.py](app/models.py) 继承 `LocalModel`，实现不访问网络的 `render`。`build_model` 统一创建本地模型、Azure OpenAI 或 OpenAI 兼容客户端。模型建议不能代替鉴权。异步外部 I/O 设置超时、重试上限和失败路径。
5. 业务包用 `AgentSpec` 绑定工厂、本地模型与请求类型，按业务 ID 大写形式命名导出常量，在 [registry.py](app/agents/registry.py) 的 `AGENTS` 中登记。相对导入的名称避免使用独立的测试标记。避免业务包反向导入注册表。
6. [application.py](app/application.py) 与 [api.py](app/api.py) 按注册表装配三种入口。默认地址为 `/agents/<id>/runs`、`/api/<id>` 和 `/api/<id>/agui`。仅业务 JSON 使用 `TextRequest`，三种协议都要验证。自定义地址还需同步[前端代理](../frontend/README.md#自定义接口代理)和平台验收。
7. 通过公共工厂创建 [ValidatedAgent](app/agents/runner.py) 和 [ValidatedStreamAgent](app/agents/streaming.py)。Agno 2.5.5 下前者开启结构解析，负责 JSON 和原生表单。后者保留 `parse_response=False`，让 AG-UI 逐片发送。异常、取消、缺失完成事件或校验失败时不得报告成功。失败响应及回归用例见[后端契约](README.md#输出校验与失败处理)。

## JSON 请求映射

继承 [TextRequest](app/agents/runner.py) 添加业务字段时，在请求类覆盖 `to_agent_input() -> str`，显式选取已校验的字段生成用户消息。将该类传入 `AgentSpec.request`，保留执行器对 `biz_id` 的处理。禁止把整个请求展开成 Agno 运行参数或将令牌写入模型输入。用相同正文、不同选项和非法选项验证映射与 422 响应，另行核对原生表单和 AG-UI。参见[扩展 JSON 请求字段](../documents/Agent开发操作手册.md#扩展-json-请求字段)。

## 运行与配置

- 使用 Python 3.13、`uv sync --locked`、`uv run --locked python -m app.main`。按包导入，禁止依赖当前工作目录解析配置文件。
- 本地和 Compose 统一使用 `SPRING_PROFILES_ACTIVE`，只接受 `dev`、`test`、`prod`。预检与服务共用 `app/core/profile.py` 选择环境，保持该模块只依赖标准库。覆盖规则与凭据校验集中在 `app/core/config.py`。修改字段时同步 YAML、适用的三套 `.env.example` 和手册。生产使用 `azure` 或 `openai`，启用服务令牌和模型列表探测，不做静默回退。
- 新增[业务资源](README.md)只放非敏感 JSON 或 YAML，检查独立服务和镜像内相对路径。前端需要共享字段时显式更新 Vite 与 Docker 构建输入，避免把后端资源整体注入页面。
- Agent 实例不保留跨用户的可变状态、消息或临时凭据。使用请求范围的业务标识和关联 ID。日志只写必要元数据，避免密钥、原始异常消息、提示词、用户正文、模型输出及原始令牌。保留公共工厂对 Agno 日志的过滤，异常回归同时检查独立 Python 调用和 HTTP 入口。
- Azure 只在 [模型适配层](app/models.py) 调整发送给供应商的 JSON Schema。保留业务模型的完整校验、OpenAPI 约束和前端契约。改动后检查普通和流式请求实际发送的结构、嵌套字段及不合规响应。
- OpenAI 兼容接口使用 `OpenAILike` 和 JSON 对象模式。地址、模型和密钥只从当前环境的 `app/config/<环境>.openai.local.yml` 读取。禁止从进程环境补齐或覆盖其中的凭据。只提交[空密钥样例](app/config/openai.example.yml)。保留系统消息中的字段说明及两种实例的输出校验。自动化用例使用隔离目录和模拟传输。获准实测时只发送合成输入，限制输出和重试次数。
- 变更依赖后执行 `uv lock` 和 `uv export --locked --no-dev --no-emit-project --no-hashes --no-annotate -o requirements.txt`。提交 `pyproject.toml`、`uv.lock`、`requirements.txt` 的一致变更。

## 测试边界

测试类、`test_*` 函数、模拟模型、测试夹具和替身只放在 `backend/tests/`。平台验收放根目录 `tests/`。禁止在 `app/` 导入测试模块、添加仅供用例触发的路由或分支。离线模型和环境配置属于产品功能，禁止在其中嵌入测试逻辑。pytest 由 [tests/conftest.py](tests/conftest.py) 在收集用例前检查后端。

pytest 与 coverage 设置分别放在 [tests/pytest.ini](tests/pytest.ini) 和 [tests/.coveragerc](tests/.coveragerc)。`pyproject.toml` 只在开发依赖组中声明测试工具。发现越界立即停止写入、执行或提交，按[根规范](../AGENTS.md)弹窗说明路径、影响及推荐位置。仅在用户明确同意后执行列明的单次操作。无确认则停止，无法弹窗也停止。

## 按修改选测试

| 修改 | 命令 |
| --- | --- |
| 配置读取与选择 | `uv run --locked pytest -q tests/test_config.py` |
| Agent 注册、JSON 参数映射、路由冲突、普通与流式实例一致性 | `uv run --locked pytest -q tests/test_registry.py` |
| 输入输出、公共工厂和模型适配 | `uv run --locked pytest -q tests/test_agent.py` |
| 空项目、接口、公共鉴权、流式失败和文档 | `uv run --locked pytest -q tests/test_http.py` |
| Azure SDK 和生产启动 | `uv run --locked pytest -q tests/test_azure.py`，仅模拟传输 |
| OpenAI 兼容接口和生产启动 | `uv run --locked pytest -q tests/test_openai.py`，仅模拟传输 |
| 本地生产构建的静态页面 | 先在 `../frontend` 执行 `npm ci` 和 `npm run build`，回到此目录执行 `uv run --locked pytest -q tests/test_ui_assets.py` |

对修改的文件运行 `uv run --locked ruff check <路径>` 与 `uv run --locked black --check <路径>`。测试使用隔离配置，禁止为了通过测试加载开发者的真实环境文件。覆盖率目标为 80%，按实测范围说明，定向测试通过数不能替代覆盖率。
