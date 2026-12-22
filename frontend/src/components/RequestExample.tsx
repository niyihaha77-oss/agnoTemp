import { CodeOutlined } from '@ant-design/icons'
import { Button, Drawer, Typography } from 'antd'
import { useState } from 'react'
import { requestBody, type Mode } from '../api/protocol'
import type { Entry } from '../features/catalog'

export function RequestExample({ agent, mode, auth }: {
  agent: Entry
  mode: Mode
  auth: boolean
}) {
  const [open, setOpen] = useState(false)
  const json = JSON.stringify(requestBody(mode, agent.example || '请输入正文', 'demo-001', agent.protocol), null, 2)
  return (
    <>
      <Button type="link" icon={<CodeOutlined />} onClick={() => setOpen(true)}>请求示例</Button>
      <Drawer title={agent.name + ' · 请求示例'} open={open} onClose={() => setOpen(false)}>
        <Typography.Paragraph copyable>POST {agent.endpoints[mode]}</Typography.Paragraph>
        <p>Content-Type: application/json</p>
        {auth && <p>Authorization: Bearer &lt;服务令牌&gt;</p>}
        <Typography.Paragraph copyable={{ text: json }}>示例请求体</Typography.Paragraph>
        <pre className="request-code">{json}</pre>
        <p>{mode === 'stream' && agent.protocol === 'events'
          ? '发送与 JSON 接口相同的请求体。按步骤事件展示进度，收到 RUN_FINISHED 后再解析最终结果。'
          : mode === 'stream'
          ? '每次调用使用新的 runId。拼接 TEXT_MESSAGE_CONTENT 的 delta，收到 RUN_FINISHED 后再解析 JSON。'
          : '成功时返回结构化 JSON。响应头 X-Correlation-ID 可用于查询请求日志。'}</p>
      </Drawer>
    </>
  )
}
