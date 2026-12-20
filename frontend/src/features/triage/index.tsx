import { CustomerServiceOutlined } from '@ant-design/icons'
import { Tag } from 'antd'
import { ActionList } from '../../components/ActionList'
import { defineAgent } from '../defineAgent'
import { triageSchema, type Triage } from './contract'

const levels = { P1: ['red', '紧急'], P2: ['orange', '优先'], P3: ['blue', '常规'] } as const

function TriageResult({ value }: { value: Triage }) {
  const [color, label] = levels[value.priority]
  return (
    <article className="result-content">
      <div className="decision">
        <h3>{value.category}</h3>
        <Tag color={color}>{value.priority} · {label}</Tag>
      </div>
      <p className="summary">{value.summary}</p>
      <dl className="owner"><dt>建议处理组</dt><dd>{value.team}</dd></dl>
      <ActionList title="排查建议" items={value.next_steps} />
    </article>
  )
}

export const triage = defineAgent({
  id: 'triage',
  name: '工单分诊',
  icon: <CustomerServiceOutlined />,
  description: '根据报障内容判断问题类型和优先级，推荐处理组与排查步骤。',
  inputLabel: '工单内容',
  placeholder: '描述遇到的问题、异常提示和影响范围…',
  example: '全公司用户无法登录审批系统，提示验证码失效，影响今天的发版。',
  endpoints: { stream: '/api/triage/agui', json: '/api/triage' },
  schema: triageSchema,
  Result: TriageResult,
})
