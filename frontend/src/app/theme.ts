import type { ThemeConfig } from 'antd'

export const theme: ThemeConfig = {
  token: {
    colorPrimary: '#126e61',
    colorInfo: '#126e61',
    colorText: '#1d3035',
    colorTextSecondary: '#60727a',
    colorBorder: '#d8e1e3',
    borderRadius: 9,
    fontSize: 14,
    fontFamily: 'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
  },
  components: {
    Button: { primaryShadow: 'none', controlHeightLG: 44, paddingInlineLG: 22 },
    Segmented: { trackBg: '#eaf0f1', trackPadding: 4, itemSelectedColor: '#0e675a' },
    Tabs: { horizontalMargin: '0', horizontalItemGutter: 26 },
  },
}
