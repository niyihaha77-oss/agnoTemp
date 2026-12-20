# 项目文件树

本清单覆盖 Git 中的 124 个文件。首次使用可先读[技术规范](README.md)与[开发操作手册](documents/Agent开发操作手册.md)。应用、服务和测试都使用真实源码目录。运行时生成的文件见末尾。

| 想修改什么 | 先看哪里 |
| --- | --- |
| 新增工单类别 | `backend/app/schemas/triage.py`、`domain/triage.py`、`prompts/triage.md` 和 `frontend/src/features/triage/contract.ts` |
| 注册新 Agent | [后端装配入口](backend/app/application.py)和[前端注册表](frontend/src/features/agents.ts) |
| 修改前端界面 | [工作台](frontend/src/pages/Workbench.tsx)、`components/` 和 `features/<id>/` |
| 排查端口或代理 | `backend/app/core/config.py`、`frontend/vite.config.ts`、`compose.yaml`、`deploy/nginx.conf` |
| 平台验收与测试隔离 | [测试工作包](tests/README.md)、[根规范](AGENTS.md)、`scripts/check_boundaries.py` |
| 独立服务与离线镜像 | `scripts/new_service.py`、`Dockerfile`、`build_.sh`、[打包准则](documents/Docker打包准则.md) |

```text
agnoTemp/
├── AGENTS.md                                     # 团队与 Harness 的仓库级协作规范
├── README.md                                     # 技术规范、启动、配置和接口说明
├── README.en.md                                  # 英文快速开始与接口概览
├── PROJECT_TREE.md                               # 文件树与任务索引（本文）
├── backend/                                      # Agno 与 Python 运行工程
│   ├── .python-version                           # Python 3.13 版本选择
│   ├── AGENTS.md                                 # Agno 开发、配置、安全与定向验证规范
│   ├── README.md                                 # 后端分包、入口与调用链
│   ├── app/                                      # 服务源码包
│   │   ├── __init__.py                           # 声明 Python 包
│   │   ├── agents/                               # 每个 Agent 的 Agno 工厂
│   │   │   ├── __init__.py                       # 声明 Python 包
│   │   │   ├── brief.py                          # 会议简报工厂与提示词装载
│   │   │   ├── streaming.py                      # AG-UI 分片输出、完成校验与异常脱敏
│   │   │   └── triage.py                         # 工单分诊工厂与提示词装载
│   │   ├── api/                                  # 业务 HTTP 入口
│   │   │   ├── __init__.py                       # 声明 Python 包
│   │   │   └── router.py                         # 健康、兼容接口、简报与工单路由
│   │   ├── application.py                        # 组装 AgentOS、AG-UI、FastAPI 和中间件
│   │   ├── config/                               # 本机与部署环境文件样例
│   │   │   ├── dev.env.example                   # 开发配置样例，默认 local
│   │   │   ├── prod.env.example                  # Azure 部署与服务令牌占位
│   │   │   └── test.env.example                  # 隔离测试配置样例
│   │   ├── core/                                 # 跨模块基础能力
│   │   │   ├── __init__.py                       # 声明 Python 包
│   │   │   ├── config.py                         # 环境选择、配置合并与生产校验
│   │   │   └── observability.py                  # 服务鉴权、请求 ID 与结构化日志
│   │   ├── domain/                               # 不依赖 Agno 的业务规则
│   │   │   ├── __init__.py                       # 声明 Python 包
│   │   │   ├── brief.py                          # 离线摘要和行动项提取
│   │   │   └── triage.py                         # 离线关键词、优先级与建议
│   │   ├── infrastructure/                       # 本机与外部模型适配
│   │   │   ├── __init__.py                       # 声明 Python 包
│   │   │   ├── local.py                          # Agno 本地模型及流式分片
│   │   │   └── models.py                         # local / Azure 模型选择与客户端参数
│   │   ├── main.py                               # Python 模块入口与 Uvicorn 启动
│   │   ├── prompts/                              # 人工可审阅的 Agent 指令
│   │   │   ├── brief.md                          # 简报提取指令
│   │   │   └── triage.md                         # 分诊分类、处理组和等级约定
│   │   ├── resources/                            # 非敏感应用参数
│   │   │   ├── application-dev.yml               # 开发环境覆盖项
│   │   │   ├── application-prod.yml              # 生产环境覆盖项
│   │   │   ├── application-test.yml              # 测试环境覆盖项
│   │   │   └── application.yml                   # 所有环境的默认值
│   │   ├── schemas/                              # Pydantic 输入与结构化输出
│   │   │   ├── __init__.py                       # 声明 Python 包
│   │   │   ├── brief.py                          # 简报请求、标题、摘要和行动项
│   │   │   ├── common.py                         # 共用正文长度和业务 ID 校验
│   │   │   └── triage.py                         # 工单请求、分类、处理组和输出校验
│   │   └── services/                             # 业务用例与模型调用
│   │       ├── __init__.py                       # 声明 Python 包
│   │       └── runs.py                           # 执行、状态、类型校验、耗时和错误映射
│   ├── pyproject.toml                            # Python 依赖、pytest、Ruff 与 Black 配置
│   ├── requirements.txt                          # 镜像使用的锁定运行依赖
│   ├── tests/                                    # 定向后端验证
│   │   ├── conftest.py                           # 收集前边界检查、隔离配置与异步客户端
│   │   ├── test_agent.py                         # 简报规则和真实 Agno 调用
│   │   ├── test_azure.py                         # Azure SDK 模拟传输与生产探测
│   │   ├── test_config.py                        # 环境覆盖、隔离与失败策略
│   │   ├── test_http.py                          # 简报 API、鉴权、日志和流式兼容
│   │   ├── test_triage.py                        # 工单规则、结构和 Agno 运行
│   │   ├── test_triage_api.py                    # 分诊 JSON、原生、AG-UI 与异常路径
│   │   └── test_ui_assets.py                     # 构建页面、重定向与分块检查
│   └── uv.lock                                   # uv 完整依赖锁
├── frontend/                                     # React 与 npm 工程
│   ├── .env.example                              # Vite 本机 API 代理目标样例
│   ├── .nvmrc                                    # Node.js 22 系列选择
│   ├── AGENTS.md                                 # TypeScript 与 Ant Design 6 开发规范
│   ├── README.md                                 # 前端分包、调试和联调说明
│   ├── index.html                                # Vite HTML 入口
│   ├── package-lock.json                         # npm 跨平台依赖锁
│   ├── package.json                              # 前端依赖及带边界检查的开发、构建和测试命令
│   ├── src/                                      # 前端源码
│   │   ├── api/                                  # 网络与协议
│   │   │   ├── client.ts                         # 请求头、令牌、状态码与请求 ID
│   │   │   ├── protocol.ts                       # 请求体、健康响应和传输类型
│   │   │   └── stream.ts                         # UTF-8、SSE 拆帧和完成标记
│   │   ├── app/                                  # 应用级配置
│   │   │   ├── App.tsx                           # 中文 ConfigProvider 与 App 上下文
│   │   │   └── theme.ts                          # Ant Design 6 主题 token
│   │   ├── components/                           # 跨 Agent 的界面组件
│   │   │   ├── ActionList.tsx                    # 步骤与行动项列表
│   │   │   ├── Connection.tsx                    # 环境、重连和 API 文档入口
│   │   │   ├── OutputPanel.tsx                   # 预览、JSON、事件、耗时和请求 ID
│   │   │   └── RequestExample.tsx                # 按协议展示可复制的示例请求体
│   │   ├── features/                             # 按 Agent 分包
│   │   │   ├── agents.ts                         # Agent 列表与顺序
│   │   │   ├── brief/                            # 会议简报
│   │   │   │   ├── contract.ts                   # 简报输出 Zod 契约
│   │   │   │   └── index.tsx                     # 简报元数据、示例和结果组件
│   │   │   ├── defineAgent.tsx                   # 绑定接口、校验器与类型化结果组件
│   │   │   └── triage/                           # 工单分诊
│   │   │       ├── contract.ts                   # 分类、等级与处理组一致性校验
│   │   │       └── index.tsx                     # 工单元数据、示例与分诊结果组件
│   │   ├── hooks/                                # 请求生命周期和状态
│   │   │   ├── useAgentRun.ts                    # 运行、取消、迟到响应隔离及耗时
│   │   │   └── useHealth.ts                      # 连接检查和重试
│   │   ├── main.tsx                              # React 根节点与样式入口
│   │   ├── pages/                                # 页面编排
│   │   │   └── Workbench.tsx                     # 调试台选择器、输入、运行和结果区
│   │   └── styles/                               # 布局样式
│   │       └── workbench.css                     # 桌面、窄屏、长文本与结果视图
│   ├── tests/                                    # 前端定向验证
│   │   ├── Workbench.live.test.tsx               # React 组件与本机真实服务联调
│   │   ├── Workbench.test.tsx                    # 草稿、令牌、取消和异常交互
│   │   ├── contracts.test.ts                     # 接口形状和前端契约
│   │   ├── dom.ts                                # jsdom 布局 API 适配
│   │   ├── stream.test.ts                        # 分片边界和流式错误
│   │   ├── tsconfig.json                         # 独立检查测试文件的 TypeScript 类型
│   │   └── vitest.config.ts                      # 测试文件匹配、环境与模拟清理
│   ├── tsconfig.json                             # 正式应用与 Vite 配置的严格类型检查
│   └── vite.config.ts                            # 基路径、开发代理与生产构建分块
├── tests/                                        # 平台测试工作包
│   ├── README.md                                 # 分层、运行方式、越界确认与首次启用
│   ├── __init__.py                               # 声明 Python 包
│   ├── __main__.py                               # 指定模块、接口冒烟与平台联调统一入口
│   ├── governance/                               # 目录隔离和协作规则回归
│   │   ├── __init__.py                           # 声明 Python 包
│   │   └── test_boundaries.py                    # 模拟补丁、暂存内容、确认与超时拒绝
│   ├── integration/                              # 跨模块与部署验收
│   │   ├── __init__.py                           # 声明 Python 包
│   │   └── smoke.py                              # 本机双 Agent、页面和 VPN 练习冒烟
│   ├── packaging/                                # 镜像构建与归档回归
│   │   ├── __init__.py                           # 声明 Python 包
│   │   ├── test_build.py                         # 越界或构建失败中止、旧包保护与回灌检查
│   │   └── test_docker_archive.py                # 真实小型 TAR、引擎门槛、层顺序与损坏检测
│   └── scaffold/                                 # 独立服务生成回归
│       ├── __init__.py                           # 声明 Python 包
│       └── test_template.py                      # 模板复制范围、命名、测试包与防覆盖
├── .codex/                                       # 项目级 Codex 钩子，需用户审阅信任
│   └── hooks.json                                # PreToolUse 补丁及常见写入前检查定义
├── .githooks/                                    # 当前仓库的 Git 钩子
│   └── pre-commit                                # 提交前检查暂存区源码与重命名
├── deploy/                                       # 容器部署配置
│   ├── entrypoint.sh                             # AgentOS 和 Nginx 进程管理
│   └── nginx.conf                                # 静态文件、缓存、同源代理与 SSE
├── examples/                                     # 可复现实操示例
│   └── triage/                                   # VPN 分类需求的两个开发阶段
│       ├── 01-tests.patch                        # 增加会失败的前后端用例
│       └── 02-implementation.patch               # 补齐规则、指令、前端契约与示例
├── documents/                                    # 团队开发文档
│   ├── Agent开发操作手册.md                      # 工单分诊从克隆到部署与回退的完整练习
│   ├── Docker打包准则.md                         # 平台 legacy TAR 制作、复验与方式变更约定
│   ├── README.md                                 # 当前规范和历史材料索引
│   └── archive/                                  # 原始资料，仅供追溯
│       ├── 协作规范原稿.md                       # 历史原稿
│       ├── 技术要求规范-代码结构.md              # 历史原稿
│       ├── 技术要求规范-功能要求.md              # 历史原稿
│       ├── 技术要求规范-完整版.md                # 历史原稿
│       ├── 技术要求规范-技术规约简版.md          # 历史原稿
│       └── 技术要求规范-技术选项.md              # 历史原稿
├── scripts/                                      # 开发与交付辅助工具
│   ├── check_boundaries.py                       # 工作区或暂存区检查、越界弹窗及单次授权
│   ├── codex_boundary.py                         # 解析拟写入内容，未获同意时阻止工具调用
│   ├── docker_archive.py                         # Docker 服务端版本、归档转换与层校验
│   └── new_service.py                            # 按源码白名单创建独立服务
├── Dockerfile                                    # 源码边界检查、Node 构建和 Python 运行镜像
├── compose.yaml                                  # 服务编排、环境文件与宿主端口
├── build_.sh                                     # 构建、转换、逐层验证和回灌 legacy 镜像
├── .dockerignore                                 # 镜像构建白名单，排除凭据与本机依赖
├── .gitattributes                                # 跨平台文本与 LF 换行约定
└── .gitignore                                    # 本机配置、缓存、虚拟环境和归档排除规则
```

## 本机生成，不入版本库

| 目录或文件 | 来源 |
| --- | --- |
| `backend/.venv/` | `uv sync --locked` |
| `backend/app/config/*.env`、`frontend/.env` | 从样例创建的本地配置 |
| `frontend/node_modules/`、`frontend/dist/` | `npm ci`、`npm run build` |
| `dist/`、`*.tar` 和 `*.tar.*` | 源码 ZIP、镜像 TAR、校验值与复验报告 |

`scripts/new_service.py` 可额外在 `services/agent-<名称>-service/` 生成独立工程。生成内容由使用者决定如何纳入后续版本管理。
