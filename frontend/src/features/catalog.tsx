import { ApartmentOutlined, ApiOutlined, TeamOutlined } from '@ant-design/icons'
import { z } from 'zod'
import {
  defineAgent, validateAgentId, validateRoutes, type AgentFeature,
} from './defineAgent'

const entrySchema = z.strictObject({
  id: z.string(),
  name: z.string().trim().min(1),
  kind: z.enum(['agent', 'team', 'workflow']),
  description: z.string(),
  json_path: z.string(),
  stream_path: z.string(),
  protocol: z.enum(['agui', 'events']),
}).refine(({ kind, protocol }) => (kind === 'workflow') === (protocol === 'events'))

type Metadata = z.infer<typeof entrySchema>
export type Entry = AgentFeature & Pick<Metadata, 'kind' | 'protocol'>
export const kindNames = { agent: 'Agent', team: 'Team', workflow: 'Workflow' }
const icons = { agent: <ApiOutlined />, team: <TeamOutlined />, workflow: <ApartmentOutlined /> }

function genericFeature(item: Metadata) {
  return defineAgent({
    id: item.id, name: item.name, description: item.description, icon: icons[item.kind],
    inputLabel: '输入正文', placeholder: '输入要处理的文本', example: '',
    schema: z.record(z.string(), z.json()),
    Result: ({ value }) => <pre>{JSON.stringify(value, null, 2)}</pre>,
  })
}

// 服务端决定可运行的入口与协议，前端只为选中的 ID 覆盖交互和展示。
export function resolveCatalog(raw: unknown, features: AgentFeature[]): Entry[] {
  const local = new Map(features.map((item) => [item.id, item]))
  const ids = new Set<string>()
  const paths = new Set<string>()
  const names = new Map<string, number>()
  const entries = z.array(entrySchema).parse(raw).map((item) => {
    validateAgentId(item.id)
    if (ids.has(item.id)) throw new Error('重复的入口 ID')
    ids.add(item.id)
    const endpoints = { json: item.json_path, stream: item.stream_path }
    validateRoutes(endpoints)
    for (const path of Object.values(endpoints)) {
      if (paths.has(path)) throw new Error('重复的入口地址')
      paths.add(path)
    }
    const feature = local.get(item.id) ?? genericFeature(item)
    if (feature.customRoutes && (feature.endpoints.json !== endpoints.json
      || feature.endpoints.stream !== endpoints.stream)) throw new Error('入口地址与服务端不一致')
    names.set(feature.name, (names.get(feature.name) ?? 0) + 1)
    return { ...feature, endpoints, kind: item.kind, protocol: item.protocol }
  }).sort((a, b) => a.order - b.order)
  // 定制组件也能覆盖名称，按最终展示名区分同名入口。
  for (const entry of entries) {
    if (names.get(entry.name) !== 1) entry.name += ' · ' + entry.id
  }
  return entries
}
