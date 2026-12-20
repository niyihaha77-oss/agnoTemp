import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import 'antd/dist/reset.css'
import './styles/workbench.css'
import { App } from './app/App'

const root = document.getElementById('root')
if (!root) throw new Error('缺少挂载节点 #root')
createRoot(root).render(<StrictMode><App /></StrictMode>)
