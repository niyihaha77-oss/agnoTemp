# Agent 平台专项选型

从用户要完成的操作选择能力。单 Agent、Team 和 Workflow 都可以采用表单、搜索、文档、对话或其他界面。入口类型不决定页面结构。只使用产品已提供或用户明确要求的功能。

## AI 交互与结果

| 能力 | 首选 | 何时使用 |
| --- | --- | --- |
| AI 交互组件 | [Ant Design X](https://x.ant.design/components/overview/) · `@ant-design/x` | 需要专门的对话交互时按需引入。通用按钮、表单、表格等沿用 `antd`。 |
| 消息呈现 | `Bubble` | 有多轮消息或需要表达发言者。单次结构化结果可直接使用适合内容的视图。 |
| 消息输入 | `Sender` | 需要发送、停止和输入辅助。多字段参数仍选 Form。 |
| 会话列表 | `Conversations` | 展示和切换已有会话。会话记录的保存沿用项目能力。 |
| 快捷提示 | `Prompts` | 需要可选择的建议或快捷操作时，使用与当前上下文相关的选项。 |
| 执行过程 | [`ThoughtChain`](https://x.ant.design/components/thought-chain/) | 展示可公开的步骤、工具调用摘要和处理结果。简短进度用 Steps 或 Progress 即可。不得生成或展示模型隐式推理。 |
| Markdown | [X Markdown](https://x.ant.design/x-markdowns/introduce/) · `@ant-design/x-markdown` | 仅当产品允许富文本且内容需要格式化时启用。遵守宿主内容策略，默认按文本呈现。 |
| 流式展示 | 现有 SSE 与 AG-UI 适配 | Agent 和 Team 复用 AG-UI 事件，Workflow 复用步骤 SSE。视图消费现有状态，避免引入第二个请求客户端。 |

前六项中列出的 AI 组件来自同一套组件库。按所需交互组合即可，选择其中一个不会要求同时引入会话管理、消息列表或整套聊天界面。

## 专业内容与可视化

| 能力 | 首选 | 何时使用 |
| --- | --- | --- |
| Workflow 可视化 | [React Flow](https://reactflow.dev/learn) · `@xyflow/react` | 节点需要拖动、连线、缩放或交互式定位。只展示执行顺序时复用已有步骤组件。 |
| 多 Agent 拓扑 | 同一套 React Flow | 需要探索分工、委派或依赖关系时复用同一画布和节点样式。 |
| 代码编辑 | Monaco Editor · `monaco-editor` | 需要可编辑代码、补全或语法诊断。 |
| 代码高亮 | Shiki · `shiki` | 只读代码块需要语法着色。已有渲染器能满足需求时沿用原实现。 |
| 数学公式 | KaTeX · `katex` | 内容中确有数学表达式需要排版。 |
| 文本生成图示 | Mermaid · `mermaid` | 根据已有图示文本呈现流程、时序或关系，适用于以阅读为主的场景。 |
| PDF 预览 | PDF.js · `pdfjs-dist` | 需要在产品内翻页、缩放、定位原文或渲染选区。 |
| 文本差异 | Monaco Diff Editor · `monaco-editor` | 比较两版代码或文本，复用同一个编辑器依赖。版式文档需先明确比较内容。 |
| 长列表 | TanStack Virtual · `@tanstack/react-virtual` | 大量消息或结果使滚动变慢，且现有组件虚拟化能力不足时启用。 |
| 文件上传 | `antd` 的 `Upload` | 复用文件选择、进度及错误反馈。对话附件可以改变展示形式，沿用同一上传通道。 |

## 组合时避免重复

- 文本有格式再选 Markdown，有公式、图示或高亮需求再加对应渲染能力。先核对宿主已有插件，避免同一段内容经过两套渲染器。
- 查看流程说明可用 Mermaid，交互式节点画布用 React Flow。两者不需要同时装配。
- Monaco、PDF.js、图编辑器等按实际访问的视图加载。图示、代码和输出区都沿用[产品视觉规范](design-system.md)。
