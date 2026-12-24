import { vi } from 'vitest'

export function installLayoutMocks() {
  vi.stubGlobal('matchMedia', (media: string) => ({
    media, matches: false, addListener() {}, removeListener() {},
    addEventListener() {}, removeEventListener() {}, dispatchEvent: () => false,
  }))
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
}

// jsdom 只核对 DOM 顺序与分段。实际排版和空白折叠由浏览器的 innerText 验收。
export function previewText(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent ?? ''
  if (!(node instanceof HTMLElement) || node.hidden) return ''
  if (node.tagName === 'BR') return '\n'
  const { display } = getComputedStyle(node)
  if (display === 'none') return ''
  const text = Array.from(node.childNodes, previewText).join('')
  return ['block', 'list-item', 'table-cell', 'flex', 'grid'].includes(display)
    ? '\n' + text + '\n' : text
}
