# 项目文件树

从根目录的 [README.md](README.md) 开始。研发或代码助手修改项目前，阅读 [AGENTS.md](AGENTS.md)。

```text
agnoTemp/
├── AGENTS.md                              # Harness 平台与团队协作、代码开发和验证规范
├── README.md                              # 技术基线、启动、配置、接口与交付
├── PROJECT_TREE.md                        # 本文件，按路径标注职责
├── README.en.md                           # 英文快速入口
├── compose.yaml                           # 根目录一键启动基线服务
├── .gitattributes                         # 源码与容器脚本换行符
├── .gitignore                             # 排除凭据、环境、缓存和归档
├── scripts/
│   ├── new_service.py                     # 生成独立服务，拒绝重名与非法路径
│   └── smoke.py                           # 本机验证 Agent 注册及两种响应的一致性
├── documents/
│   ├── README.md                          # 规范索引与选型说明
│   └── archive/                           # 原始资料，供追溯
│       ├── 协作规范原稿.md
│       ├── 技术要求规范-代码结构.md
│       ├── 技术要求规范-功能要求.md
│       ├── 技术要求规范-技术规约简版.md
│       ├── 技术要求规范-技术选项.md
│       └── 技术要求规范-完整版.md
└── zhonghang-service/
    ├── readme.md                          # 服务命名与复制流程
    └── agent-aaa-service/                 # 可独立构建的基线项目
        ├── .dockerignore                  # 限定镜像构建上下文
        ├── Dockerfile                     # Python 3.13、Nginx 与健康检查
        ├── entrypoint.sh                  # 双进程管理、信号转发与超时退出
        ├── build_.sh                      # 构建成功后原子替换镜像归档
        ├── basic-service/                 # Python 项目，uv 命令工作目录
        │   ├── .python-version            # 解释器版本
        │   ├── pyproject.toml             # 直接依赖、开发工具和测试配置
        │   ├── uv.lock                    # 跨平台锁定依赖
        │   ├── requirements.txt           # 从锁文件导出，供 Docker 与 pip 安装
        │   ├── app/
        │   │   ├── main.py                # Python 进程入口
        │   │   ├── config/                # 复制所需样例，去掉 .example 后填写
        │   │   │   ├── dev.env.example
        │   │   │   ├── test.env.example
        │   │   │   └── prod.env.example
        │   │   ├── resources/
        │   │   │   ├── application.yml    # 公共非敏感默认值
        │   │   │   ├── application-dev.yml
        │   │   │   ├── application-test.yml
        │   │   │   └── application-prod.yml
        │   │   ├── prompts/
        │   │   │   └── brief.md           # 会议简报提示词
        │   │   └── src/
        │   │       ├── __init__.py
        │   │       ├── application.py      # 装配 FastAPI、AgentOS、AG-UI 与启动检查
        │   │       ├── config.py           # 环境选择、配置合并与强校验
        │   │       ├── api.py              # HTTP 业务路由和健康探针
        │   │       ├── schemas.py          # 结构化输入输出
        │   │       ├── observability.py    # 请求关联、访问令牌和日志
        │   │       ├── agents/
        │   │       │   ├── __init__.py
        │   │       │   └── brief.py        # Agent 工厂与流式输出校验
        │   │       ├── services/
        │   │       │   ├── __init__.py
        │   │       │   └── brief.py        # 异步业务调用及异常映射
        │   │       └── infrastructure/
        │   │           ├── __init__.py
        │   │           ├── local.py        # 离线规则与本地模型适配
        │   │           └── models.py       # 统一创建本地或 Azure 模型
        │   └── tests/
        │       ├── conftest.py             # 隔离配置，避免读取真实密钥
        │       ├── test_config.py          # 环境、优先级与非法配置
        │       ├── test_agent.py           # Agno 调用、结构与会话隔离
        │       ├── test_http.py            # API、鉴权、页面与 AG-UI
        │       └── test_azure.py           # 模拟 Azure SDK 请求及生产启动
        └── web/
            ├── nginx/
            │   └── nginx.conf              # 同源静态资源、反向代理和无缓冲 SSE
            └── app/
                ├── index.html              # 静态首页跳转
                └── home/
                    ├── index.html          # 调试页布局
                    ├── index.css           # 响应式样式
                    └── index.js            # HTTP、流式解析、取消和结果展示
```

生成业务副本后，`zhonghang-service/agent-<业务名>-service/` 还会包含一份独立的 `compose.yaml`。虚拟环境、真实环境文件、构建产物和缓存不属于交付源码。
