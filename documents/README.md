# 项目文档入口

| 目标 | 阅读顺序 |
| --- | --- |
| 第一次拉取和运行 | [根 README](../README.md) → [开发操作手册](Agent开发操作手册.md) |
| 查找代码 | [文件树](../PROJECT_TREE.md) → [后端分包](../backend/README.md) 或 [前端分包](../frontend/README.md) |
| 规范与评审 | [根规范](../AGENTS.md) → [Agno 专用](../backend/AGENTS.md) 或 [React 与 Ant Design 6 专用](../frontend/AGENTS.md) |
| 测试分层和越界确认 | [测试工作包与钩子启用](../tests/README.md) → [根规范](../AGENTS.md) |
| 构建离线镜像 | [Docker 打包准则](Docker打包准则.md) → [交付脚本](../build_.sh) |
| 给工单增加 VPN 分类 | [测试补丁](../examples/triage/01-tests.patch) → [实现补丁](../examples/triage/02-implementation.patch)，按手册在练习分支执行 |

## 历史原稿

`archive/` 保存迁移前的资料，供需求追溯。当前前端统一使用 React、TypeScript、Ant Design 6。历史文件中的框架候选、旧路径、数据库和业务设想不作为本脚手架的实现要求。

| 原稿 | 保留用途 |
| --- | --- |
| [协作规范原稿](archive/协作规范原稿.md) | 追溯 Python、Agno、AgentOS、Azure 与结构化输出约定 |
| [技术要求完整版](archive/技术要求规范-完整版.md) | 环境、日志、流式协议与质量要求的背景 |
| [技术规约简版](archive/技术要求规范-技术规约简版.md) | 文档解析、模板、导出与溯源方向 |
| [代码结构](archive/技术要求规范-代码结构.md) | 了解早期服务分离设想 |
| [技术选项](archive/技术要求规范-技术选项.md) | 了解早期技术候选与讨论 |
| [功能要求](archive/技术要求规范-功能要求.md) | 原文件只有标题，业务验收条件以当前需求为准 |
