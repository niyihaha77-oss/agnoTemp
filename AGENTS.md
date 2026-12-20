# 中航 Agent 开发包协作规范

本文件供团队成员和 Harness、Codex 等代码助手在仓库内共同使用。服务基线位于 `zhonghang-service/agent-aaa-service`。启动、环境变量和接口契约见 [README.md](README.md)，定位文件见 [项目文件树](PROJECT_TREE.md)。`documents/archive/` 只保存原始材料。

## 接到任务时

1. 明确目标服务、输入输出、错误处理和验收示例。先检查现有改动，保留他人工作。需求涉及多个服务时，列出共享接口和修改范围。
2. 新业务用 `scripts/new_service.py` 创建独立副本。只在改进公共基线时直接修改 `agent-aaa-service`。已有服务保持稳定的 Agent ID、路由和请求字段，兼容性变化在交付说明中列明。
3. 涉及 Agno 时先查[官方文档](https://docs.agno.com/)，再对照项目锁定的 2.5.5 接口和现有测试。使用 Python 3.13 的隔离环境。升级 Python 或 Agno 需单独评估兼容性、流式事件和模型行为，并取得项目负责人确认。
4. 将可独立回退的变更分开，先复现问题，再实现最小改动。并行协作时先约定文件归属，由同一个人整合配置、入口和依赖锁。

## 开发约定

下列路径相对各服务的 `basic-service/`。

- `app/src/application.py` 负责装配和注册。Agent 单一职责，跨 Agent 编排使用 Team。AG-UI 入口使用 Agent 或 Team。
- `app/src/agents/` 放工厂，`app/prompts/` 放可评审的 Markdown 提示词。业务判断、外部调用和数据访问分别落在服务与基础设施代码中。模型不直接决定权限。
- `app/src/schemas.py` 明确输入与结构化输出。模型、工具和 HTTP 输入都视为外部数据。用 Pydantic 校验结果，流式响应在结束事件前验证完整内容。失败应报告错误，不能伪造完成事件。
- 使用异步 I/O 并明确超时、限次重试和失败返回。按请求隔离用户和会话。跨请求共享的 Agent 实例不保存用户输入、可变业务状态或凭据。
- 非敏感默认值写入 `app/resources/`，调整字段时同步配置模型与三套 `.env.example`。只编辑样例，在运行环境注入真实值。开发和测试不读取生产凭据。
- 日志记录 correlation_id、耗时、必要的业务标识及错误类别，避免输出密钥、令牌、提示词、原始输入或整段模型结果。浏览器按纯文本展示模型结果。
- 修改依赖时先改 `pyproject.toml`，再执行 README 中的锁定和导出步骤。提交可复现的 `uv.lock` 与 `requirements.txt`，应用运行时不安装依赖。

## 验证与交付

从目标服务的 `basic-service/` 执行定向检查。按实际改动选择对应行。

| 改动 | 首选检查 |
| --- | --- |
| YAML、环境选择、参数覆盖 | `uv run --locked pytest -q tests/test_config.py` |
| 提示词、Agent、输入输出 | `uv run --locked pytest -q tests/test_agent.py` |
| 服务路由、鉴权、AG-UI | `uv run --locked pytest -q tests/test_http.py` |
| Azure 适配与生产启动 | `uv run --locked pytest -q tests/test_azure.py`，使用模拟传输 |
| Nginx、镜像、入口或前端 | 从仓库根执行 README 的 Compose 与冒烟检查，验证代理、页面和停止行为 |

- 测试失败后先定位到具体文件或用例，保留断言和超时。修复后复验该文件，只有明确依赖受影响才扩大范围。复用有效结果。只有用户本轮明确要求时才执行一次无筛选全量。
- 对修改过的 Python 文件执行 `uv run --locked ruff check <路径>` 与 `uv run --locked black --check <路径>`。项目覆盖率目标为 80%，按实际测量范围报告。
- 交付时列出变更文件、使用方式、实际执行的校验、未覆盖范围和需要调用方适配的地方。API、环境变量或目录变化时同步 README 和项目文件树。
