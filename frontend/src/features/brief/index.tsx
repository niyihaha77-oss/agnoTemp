import { FileTextOutlined } from '@ant-design/icons'
import { ActionList } from '../../components/ActionList'
import { defineAgent } from '../defineAgent'
import { briefSchema, type Brief } from './contract'

function BriefResult({ value }: { value: Brief }) {
  return (
    <article className="result-content">
      <h3>{value.title}</h3>
      <p className="summary">{value.summary}</p>
      <ActionList title="行动项" items={value.actions} />
    </article>
  )
}

export default defineAgent({
  id: 'brief',
  order: 1,
  name: '会议简报',
  icon: <FileTextOutlined />,
  description: '从会议记录中提取主题、结论和行动项，保留原有负责人和时间。',
  inputLabel: '会议记录',
  placeholder: '粘贴会议记录，用“待办：”标明后续任务…',
  example: '周五发布新版工作台，周四完成验收。\n待办：小李整理部署文档。\n待办：小周周四确认回归结果。',
  endpoints: { stream: '/agui', json: '/api/briefs' },
  schema: briefSchema,
  Result: BriefResult,
})
