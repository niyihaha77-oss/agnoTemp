# 核心技术选型

按能力查表。先看项目当前的依赖清单、锁文件与已有封装。基础项沿用脚手架，扩展项只在触发条件成立时使用。所有选择均允许通过公开 API 定制视觉表现。

## 基础技术

| 能力 | 首选 | 使用边界 |
| --- | --- | --- |
| 页面框架 | React 19、React DOM | 函数组件和 Hooks 复用交互逻辑，组件由同一 React 应用管理。 |
| 类型系统 | TypeScript 严格模式 | 为组件属性、状态与结果显式建模。 |
| 通用 UI | Ant Design 6 · `antd` | 优先用真实组件和已有封装。定制视图可以组合语义化 HTML、CSS、SVG 或 Canvas。 |
| 通用图标 | `@ant-design/icons` | 常规动作与状态复用同一图标集，品牌标识和专业图形可独立绘制。 |
| 样式与主题 | Ant Design Design Token、CSS 变量 | `ConfigProvider` 管理主题，组件局部使用公开的 `styles`、`classNames` 或作用域 CSS。 |
| 可调分栏 | `antd` 的 `Splitter` | 仅用户需要拖动分隔线调节空间时启用。静态排版用 CSS 即可。 |
| 表单 | `Form`、`Form.Item`、`Form.useForm` | 由表单维护字段值和校验，避免在全局状态中再存相同值。 |
| HTTP 请求 | 现有请求封装、`fetch` 与 `AbortController` | 通用请求沿用项目客户端，专用展示组件复用已有请求结果。 |
| 数据契约 | Zod 4 · `zod` | 对外部数据做运行时校验，组件消费已校验的值。 |
| 前端构建 | Vite、`@vitejs/plugin-react` | 沿用宿主的 React 编译与资源加载方式。 |
| 包管理 | pnpm | 以 `packageManager` 和 `pnpm-lock.yaml` 为准。直接导入的包须显式声明。 |

## 按需扩展

| 能力 | 首选 | 何时引入 |
| --- | --- | --- |
| 动画编排 | Motion · `motion`，从 `motion/react` 导入 | 需要手势联动、跨视图过渡或多段编排。简单反馈沿用组件动效或 CSS。 |
| 拖拽排序 | [dnd-kit](https://dndkit.com/react/quickstart/) · `@dnd-kit/react` | 列表排序、跨区域拖放或命中检测。旧工程沿用已有兼容版本，避免混用两代 API。 |
| 全局客户端状态 | Zustand · `zustand` | 多个独立视图频繁读写同一份客户端状态。局部状态先用 `useState`、`useReducer` 或 Context。 |
| 服务端状态 | TanStack Query · `@tanstack/react-query` | 需要跨视图缓存、分页、去重或失效刷新。不要让重新聚焦或自动重试重复发起任务。 |
| 页面路由 | React Router · `react-router` | 需要可分享地址、嵌套页面或浏览器前进后退。已有 `react-router-dom` 工程沿用其兼容入口。 |
| 日期处理 | Day.js · `dayjs` | 需要日期运算、解析或与日期控件交换值。简单本地化展示用 `Intl`。 |
| 数据图表 | Ant Design Charts · `@ant-design/charts` | 用统计图表达数值、趋势或分布。流程节点与依赖关系见 [Agent 专项选型](agent-stack.md)。 |

## 容易重复选型的地方

- 表单字段归 Form，跨视图偏好归客户端状态，远端列表归查询缓存。每份数据只保留一个可写来源。
- 调尺寸用 Splitter，改顺序用 dnd-kit。已有节点编辑器负责画布内拖动时，避免再引入通用拖拽层。
- 选型结果可以只有“复用现有组件，无新增依赖”。不要为预想中的后续需求预装扩展库。
