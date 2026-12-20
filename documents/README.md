# 项目文档入口

| 目标 | 阅读顺序 |
| --- | --- |
| 第一次拉取和运行 | [根 README](../README.md) → [环境预检](../scripts/check_env.py) → [开发操作手册](Agent开发操作手册.md) |
| 开发实际业务 | [新业务 Agent 开发检查清单](从零开发文档摘要Agent.md#新业务-agent-开发检查清单)，覆盖接口设计、资源、短输出及交付核对 |
| 创建独立服务 | [生成、迁出、建库、安装、开发和部署](从零开发文档摘要Agent.md#独立服务初始化) |
| 自定义接口和页面验收 | [Vite 代理](../frontend/README.md#自定义接口代理) → [页面正反例](从零开发文档摘要Agent.md#页面正反例) → [平台验收](../tests/README.md#本机平台验收) |
| 从零新建文档摘要 Agent | [完整开发步骤](从零开发文档摘要Agent.md) → [测试补丁](../examples/summary/01-tests.patch) → [实现补丁](../examples/summary/02-implementation.patch) |
| 查找代码 | [项目文件树](../README.md#项目文件树) → [后端分包](../backend/README.md) 或 [前端分包](../frontend/README.md) |
| 规范与评审 | [根规范](../AGENTS.md) → [Agno 专用](../backend/AGENTS.md) 或 [React 与 Ant Design 6 专用](../frontend/AGENTS.md) |
| 测试分层和越界确认 | [测试工作包与钩子启用](../tests/README.md) → [根规范](../AGENTS.md) |
| 构建离线镜像 | [Docker 打包准则](Docker打包准则.md) → [交付脚本](../build_.sh) |
| 给工单增加 VPN 分类 | [测试补丁](../examples/triage/01-tests.patch) → [实现补丁](../examples/triage/02-implementation.patch)，按手册在练习分支执行 |
