import { CodeOutlined } from '@ant-design/icons'
import { Button, Drawer, Typography } from 'antd'
import { useState } from 'react'
import { prepareText, requestBody, type Health, type Mode, type RunCapabilities } from '../api/protocol'
import { kindNames, type Entry } from '../features/catalog'

export function RequestExample({ agent, mode, health, capabilities }: {
  agent: Entry
  mode: Mode
  health: Health
  capabilities: RunCapabilities
}) {
  const [open, setOpen] = useState(false)
  const { canCancel, timeoutSeconds, keepalive, stepIds } = capabilities
  const workflow = agent.protocol === 'events'
  const json = JSON.stringify(requestBody(mode, prepareText(agent.example).submitted || '请输入正文',
    '00000000-0000-4000-8000-000000000001', agent.protocol, {}, '00000000-0000-4000-8000-000000000002'), null, 2)
  return (
    <>
      <Button type="link" icon={<CodeOutlined aria-hidden="true" />} onClick={() => setOpen(true)}>请求示例</Button>
      <Drawer title={agent.name + ' · 请求示例'} open={open} onClose={() => setOpen(false)}>
        <Typography.Title level={5}>入口能力</Typography.Title>
        <Typography.Paragraph>
          {kindNames[agent.kind]} · HTTP JSON 与{workflow ? '步骤流 SSE' : ' AG-UI'}。
          {workflow ? '两种方式都接受入口声明的附加参数。' : 'AG-UI 仅发送正文，附加参数请用 JSON。'}
          {workflow && stepIds && '按 stepId 区分同名或并行步骤。'}
        </Typography.Paragraph>
        <Typography.Paragraph>
          服务端时限{timeoutSeconds === null ? '已关闭' : timeoutSeconds ? '为 ' + timeoutSeconds + ' 秒' : '未声明'}。
          {keepalive && '流式连接空闲时发送心跳。'}
          {canCancel ? '支持请求取消，以原调用的终态为准。' : '仅停止接收，服务端可能继续运行。'}
        </Typography.Paragraph>
        <Typography.Paragraph copyable>POST {agent.endpoints[mode]}</Typography.Paragraph>
        <p>Content-Type: application/json</p>
        <p>Accept: {mode === 'stream' ? 'text/event-stream' : 'application/json'}</p>
        {health.auth_required && <p>Authorization: Bearer &lt;服务令牌&gt;</p>}
        {canCancel && <Typography.Paragraph>
          如需取消，每次新建独立的 X-Run-ID 和随机的 X-Run-Key，仅通过请求头传递凭证。
          {mode === 'stream' && !workflow && '请求体 runId 与 X-Run-ID 保持一致。'}
          X-Correlation-ID 用于关联单次 HTTP 请求。
        </Typography.Paragraph>}
        <Typography.Paragraph copyable={{ text: json }}>示例请求体</Typography.Paragraph>
        <pre className="request-code">{json}</pre>
        {(mode === 'json' || workflow) && <Typography.Paragraph>
          示例仅包含正文。请
          {health.profile !== 'prod' && !health.auth_required
            ? <>在 <a href="/docs" target="_blank" rel="noreferrer">OpenAPI 文档</a> 中按上方 POST 路径查找请求结构，核对</>
            : '向接口维护者核对'}
          必填字段，在「附加参数」中补齐正文以外的字段。
        </Typography.Paragraph>}
        <p>{mode === 'stream' && agent.protocol === 'events'
          ? '发送与 JSON 接口相同的请求体。按步骤事件展示进度，收到 RUN_FINISHED 后再解析最终结果。'
          : mode === 'stream'
          ? '每次调用使用新的 runId。独立生成 threadId。拼接 TEXT_MESSAGE_CONTENT 的 delta，收到 RUN_FINISHED 后再解析 JSON。'
          : '成功时返回结构化 JSON。响应头 X-Correlation-ID 可用于查询请求日志。'}</p>
      </Drawer>
    </>
  )
}
