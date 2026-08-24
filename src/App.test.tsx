import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'

describe('App welcome workflow', () => {
  afterEach(() => cleanup())

  beforeEach(() => {
    window.localStorage.clear()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true }))
  })

  it('shows the local drop target and supported formats', () => {
    render(<App />)
    expect(screen.getByText('把图片拖到这里')).toBeInTheDocument()
    expect(screen.getByText(/PNG · JPG · WebP · GIF · MP4/)).toBeInTheDocument()
    expect(screen.getByText('仅在本机处理')).toBeInTheDocument()
  })

  it('rejects unsupported drops with a clear error', async () => {
    const { container } = render(<App />)
    const app = container.firstElementChild as HTMLElement
    const file = new File(['hello'], 'readme.txt', { type: 'text/plain' })
    fireEvent.drop(app, { dataTransfer: { files: [file] } })
    expect(await screen.findByText('仅支持 PNG、JPG/JPEG、WebP、GIF 和 MP4 文件。')).toBeInTheDocument()
  })

  it('switches the interface between Chinese and English', () => {
    const view = render(<App />)
    fireEvent.click(view.getByRole('button', { name: 'English' }))
    expect(view.getByText('Drop an image or video here')).toBeInTheDocument()
    expect(view.getByText('Processed locally')).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('en')

    fireEvent.click(view.getByRole('button', { name: '中文' }))
    expect(view.getByText('把图片拖到这里')).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('zh-CN')
  })
})
