import { App as AntApp, ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { Workbench } from '../pages/Workbench'
import { theme } from './theme'

export function App() {
  return (
    <ConfigProvider locale={zhCN} theme={theme}>
      <AntApp><Workbench /></AntApp>
    </ConfigProvider>
  )
}
