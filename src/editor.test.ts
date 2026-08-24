import { describe, expect, it } from 'vitest'
import { clamp, formatBytes, isCompressibleFile, isSupportedFile, operationLabel, pointDistance } from './editor'
import type { Operation } from './types'

describe('editor utilities', () => {
  it('validates supported and compressible files', () => {
    expect(isSupportedFile(new File([], 'photo.JPEG'))).toBe(true)
    expect(isSupportedFile(new File([], 'animation.gif'))).toBe(true)
    expect(isSupportedFile(new File([], 'clip.mp4'))).toBe(true)
    expect(isSupportedFile(new File([], 'notes.txt'))).toBe(false)
    expect(isCompressibleFile(new File([], 'image.png'))).toBe(true)
    expect(isCompressibleFile(new File([], 'image.webp'))).toBe(false)
    expect(isCompressibleFile(new File([], 'clip.mp4'))).toBe(true)
  })

  it('formats sizes and clamps normalized coordinates', () => {
    expect(formatBytes(1024)).toBe('1.0 KB')
    expect(formatBytes(2 * 1024 * 1024)).toBe('2.00 MB')
    expect(clamp(-2)).toBe(0)
    expect(clamp(3)).toBe(1)
    expect(pointDistance({ x: 0, y: 0 }, { x: 0.3, y: 0.4 })).toBeCloseTo(0.5)
  })

  it('creates clear operation labels', () => {
    const operation: Operation = {
      id: '1',
      kind: 'blur',
      radius: 0.02,
      shape: { type: 'rect', x: 0, y: 0, width: 0.5, height: 0.5 },
    }
    expect(operationLabel(operation, 0)).toBe('1. 区域模糊 · 方框')
    expect(operationLabel(operation, 0, 'en')).toBe('1. Area blur · Rectangle')
  })
})
