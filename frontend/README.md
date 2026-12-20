# 前端分包与调试入口

本机开发需安装 uv 与 Python 3.13，用于执行边界检查。从仓库根执行 `cd frontend`，使用 Node.js 22.22.2 以上的 22.x 或 24.15 以上的 24.x。先按[后端说明](../backend/README.md)启动本地服务，再运行以下命令。

```sh
npm ci
npm run dev
```

打开 [Agent 调试台](http://127.0.0.1:5173/home/)。后端默认地址是 `http://127.0.0.1:7777`。如需改端口，复制 `.env.example` 为 `.env`，改 `API_PROXY_TARGET` 并重启 Vite。浏览器继续使用相对路径。

## 从点击到展示

| 层 | 入口 | 适合修改的内容 |
| --- | --- | --- |
| 启动与主题 | [main.tsx](src/main.tsx)、[app/](src/app) | React 根节点、Ant Design 6 的中文区域和主题 |
| 页面 | [pages/Workbench.tsx](src/pages/Workbench.tsx) | Agent 切换、输入草稿、运行方式、快捷键和提交 |
| 业务包 | [features/triage/](src/features/triage)、[features/brief/](src/features/brief) | 每个 Agent 的示例、Zod 输出约定和独立结果组件 |
| 注册 | [features/agents.ts](src/features/agents.ts)、[features/defineAgent.tsx](src/features/defineAgent.tsx) | 发现业务包、确定顺序、推导地址并把校验后的值交给业务组件 |
| 请求状态 | [hooks/](src/hooks) | 健康检查、运行与取消、迟到响应隔离、错误及耗时 |
| 网络 | [api/](src/api) | `protocol.ts` 组织请求，`client.ts` 发送请求，`stream.ts` 处理 SSE |
| 共用视图 | [components/](src/components) | 连接状态、接口示例、输出选项卡、行动列表 |
| 页面样式 | [styles/workbench.css](src/styles/workbench.css) | 响应式布局、长文本与业务结果样式 |
| 测试 | [tests/](tests) | 流式字节边界、服务契约、组件交互及真实后端联调 |

新增 Agent 时可参考[文档摘要练习](../documents/从零开发文档摘要Agent.md)与 `features/triage/`。在 `features/<id>/contract.ts` 声明严格的 Zod 结构，`index.tsx` 使用 `export default defineAgent(...)`。Vite 会发现该目录并生成入口。目录名、`id` 与[后端注册](../backend/app/agents/registry.py)保持一致。`order` 越小越靠前，默认 100，同值按 ID 排序。现有工单为 0、简报为 1。

[defineAgent](src/features/defineAgent.tsx) 创建时按共享规则检查 ID 格式和保留字。定义和接口地址为只读对象。复用配置时，在调用工厂前合并参数，直接导出返回值。[自动注册](src/features/agents.ts)会拒绝手写对象、展开复制后的返回值、目录不匹配和重复地址。

默认 URL 是 `/api/<id>` 和 `/api/<id>/agui`。需要自定义地址时用 `endpoints` 同时指定两项，例如会议简报的 `/api/briefs` 与 `/agui`。其他前缀按[自定义接口代理](#自定义接口代理)配置。

工单分类共用[分诊规则表](../backend/app/resources/triage.json)。[Vite 配置](vite.config.ts)在启动和构建时只注入分类名与处理组，[Zod 契约](src/features/triage/contract.ts)据此校验分类和处理组是否匹配。前端安装、测试和构建时保留完整项目目录。规则变更后重启 Vite，发布前重新构建。

## 自定义接口代理

新业务优先沿用 `/api/<id>`。Vite 开发和预览服务器共用[代理清单](vite.config.ts)，默认代理 `/api`、`/agui`、`/agents`、`/health`、`/docs`、`/openapi.json` 及对应子路径。`API_PROXY_TARGET` 只改变后端地址。

前后端按[共享规则](../backend/app/resources/agent_id.json)校验业务接口。填写以单个 `/` 开头的同源固定路径，避免空路径段、尾斜杠、`.` 或 `..` 段、转义符、百分号编码、动态占位符、查询串和片段。`/home` 及其子路径留给调试台，`/health` 与 `/api/health` 留给健康检查。域名和令牌不得写入接口路径。

例如业务要求 `POST /business/review` 和 `POST /business/review/agui`，需同时完成以下配置。

| 位置 | 配置 |
| --- | --- |
| [后端注册](../backend/app/agents/registry.py) | `AgentSpec` 设置 `json_path="/business/review", agui_prefix="/business/review"`。后者由 Agno 追加 `/agui` 和 `/status` |
| 业务包 `index.tsx` | `endpoints: { json: '/business/review', stream: '/business/review/agui' }` |
| [Vite](vite.config.ts) | 将 `agentProxyPrefixes` 改为 `['/api', '/agui', '/business/review']`，按路径段匹配。前缀不带尾斜杠，两条路径分属不同前缀时分别登记 |
| [平台验收](../tests/integration/smoke.py) | 在对应的 `Sample` 上同时指定 `json_path="/business/review", stream_path="/business/review/agui"` |

重启后端和 Vite。在 `frontend/` 执行 `npm test -- tests/agents.test.ts`，再从根目录执行 `uv run --python 3.13 python -m tests platform --port 5173`。在浏览器切换两种调用，检查网络面板中的实际 POST 路径和流式事件。只改目标主机无法补齐缺失的前缀。

部署后 [Nginx](../deploy/nginx.conf) 将页面以外的请求交给后端。重建镜像并按[本机平台验收](../tests/README.md#本机平台验收)在容器端口执行 `platform --check-page`，分别验证开发与部署路径。

## 业务资源

在 `src/features/<id>/` 下用 `import labels from './labels.json'` 读取文案，用 `import iconUrl from './contract.svg'` 引用图片。Vite 会处理实际引用的资源，文件可能内联或改名。需要保留固定路径时，按需创建 `frontend/public/`。例如 `public/guide/brand.svg` 部署后可由 `/home/guide/brand.svg` 访问。

独立服务和 Docker 支持这两个目录中的 `.json`、`.svg`、`.png`、`.jpg`、`.jpeg`、`.gif`、`.webp`、`.avif`、`.ico`、`.woff`、`.woff2`、`.ttf`、`.otf`。仅放可公开内容，尤其不要把本机配置放到 `public/`，本地 Vite 会直接提供该目录的文件。使用 `secrets` 作 Agent ID 时，其业务包根目录只交付 `.ts`、`.tsx`、`.css` 源码。其他资源放到普通资源目录，遵循[资源交付范围](../README.md#资源交付范围)。

## 定向检查

正式应用由 `vite.config.ts` 和 `tsconfig.json` 构建。Vitest 只加载 [tests/vitest.config.ts](tests/vitest.config.ts)，测试类型使用 [tests/tsconfig.json](tests/tsconfig.json)。所有测试、夹具和模拟都放在 `tests/`，禁止写入 `src/`。开发、测试与构建入口会先检查前端边界，越界时需弹窗并由用户单次确认。跨端联调见[平台测试工作包](../tests/README.md)。

```sh
npm run typecheck:tests
npm test -- tests/agents.test.ts
npm test -- tests/contracts.test.ts
npm test -- tests/Workbench.test.tsx
npm run build
```

`npm run build` 先检查 TypeScript，再得到 `dist/index.html`、`index.js`、`index.css` 和 `assets/` 中的分块文件。保留完整目录，部署路径为 `/home/`。本地预览用 `npm run preview`，地址为 [4173 端口](http://127.0.0.1:4173/home/)。

输入框保留原始草稿，计数和发送统一去除首尾 Unicode 空白。正文按 Unicode 码点计数，允许 1 至 6000 个，内部空白计入长度。

真实联调需指定正在运行的本机端口，并让服务使用免令牌的 local 模型。

```powershell
$env:AGENT_TEST_PORT = "5173"
npm test -- tests/Workbench.live.test.tsx
Remove-Item Env:AGENT_TEST_PORT
```

Bash 可执行 `AGENT_TEST_PORT=5173 npm test -- tests/Workbench.live.test.tsx`。这是 jsdom 组件与真实服务的联调。上线前还需在目标浏览器确认视觉布局和键盘可用性。

部署验收从项目根目录运行 `uv run --python 3.13 python -m tests platform --port 18777 --check-page`，端口替换为容器实际映射端口。[浏览器用例](tests/Workbench.deployed.test.ts)通过 Playwright 操作容器提供的页面，核对每个 Agent 的示例、请求、预览与两种调用结果。浏览器准备和命令区别见[本机平台验收](../tests/README.md#本机平台验收)。

[Ant Design 专用规范](AGENTS.md) · [开发操作手册](../documents/Agent开发操作手册.md) · [项目文件树](../README.md#项目文件树)
