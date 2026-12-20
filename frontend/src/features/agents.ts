import { validateAgentId, type AgentFeature } from './defineAgent'

const modules = import.meta.glob<AgentFeature>('./*/index.tsx', { eager: true, import: 'default' })

function discoverAgents(): [AgentFeature, ...AgentFeature[]] {
  const routes = new Set<string>()
  const features = Object.entries(modules).map(([path, feature]) => {
    if (!feature || feature.id !== path.split('/')[1]) {
      throw new Error(path + ' 需要默认导出与目录 ID 一致的 Agent')
    }
    validateAgentId(feature.id)
    for (const route of Object.values(feature.endpoints)) {
      if (routes.has(route)) throw new Error('重复的 Agent 地址 ' + route)
      routes.add(route)
    }
    return feature
  })
  const [first, ...others] = features.sort((a, b) => a.order - b.order || a.id.localeCompare(b.id))
  if (!first) throw new Error('未找到 Agent 业务包')
  return [first, ...others]
}

export const agents = discoverAgents()
