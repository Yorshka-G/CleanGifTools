import type { MaskShape, Operation, Point } from './types'
import type { Locale } from './i18n'

export const clamp = (value: number, minimum = 0, maximum = 1) =>
  Math.min(maximum, Math.max(minimum, value))

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(bytes < 10 * 1024 ? 1 : 0)} KB`
  return `${(bytes / 1024 ** 2).toFixed(2)} MB`
}

export function isSupportedFile(file: File): boolean {
  return /\.(png|jpe?g|webp|gif|mp4)$/i.test(file.name)
}

export function isCompressibleFile(file: File): boolean {
  return /\.(png|gif|mp4)$/i.test(file.name)
}

export function operationLabel(operation: Operation, index: number, locale: Locale = 'zh'): string {
  const label = locale === 'zh'
    ? operation.kind === 'line' ? '黑色直线' : operation.kind === 'blur' ? '区域模糊' : '条块遮挡'
    : operation.kind === 'line' ? 'Black line' : operation.kind === 'blur' ? 'Area blur' : 'Solid cover'
  const shape = operation.kind === 'line'
    ? ''
    : operation.shape.type === 'rect'
      ? locale === 'zh' ? ' · 方框' : ' · Rectangle'
      : locale === 'zh' ? ' · 画笔' : ' · Brush'
  return `${index + 1}. ${label}${shape}`
}

function drawShape(context: CanvasRenderingContext2D, shape: MaskShape, width: number, height: number) {
  context.beginPath()
  if (shape.type === 'rect') {
    context.rect(shape.x * width, shape.y * height, shape.width * width, shape.height * height)
    return
  }
  const points = shape.points
  context.lineWidth = Math.max(1, shape.width * Math.min(width, height))
  context.lineCap = 'round'
  context.lineJoin = 'round'
  if (points.length === 1) {
    const radius = context.lineWidth / 2
    context.arc(points[0].x * width, points[0].y * height, radius, 0, Math.PI * 2)
    return
  }
  context.moveTo(points[0].x * width, points[0].y * height)
  for (const point of points.slice(1)) context.lineTo(point.x * width, point.y * height)
}

function fillOrStrokeShape(
  context: CanvasRenderingContext2D,
  shape: MaskShape,
  width: number,
  height: number,
) {
  drawShape(context, shape, width, height)
  if (shape.type === 'rect' || shape.points.length === 1) context.fill()
  else context.stroke()
}

function createCanvas(width: number, height: number): HTMLCanvasElement {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  return canvas
}

export function applyCanvasOperation(
  canvas: HTMLCanvasElement,
  context: CanvasRenderingContext2D,
  operation: Operation,
) {
  const { width, height } = canvas
  if (operation.kind === 'line') {
    context.save()
    context.beginPath()
    context.moveTo(operation.start.x * width, operation.start.y * height)
    context.lineTo(operation.end.x * width, operation.end.y * height)
    context.strokeStyle = '#000000'
    context.lineWidth = Math.max(1, operation.width * Math.min(width, height))
    context.lineCap = 'round'
    context.stroke()
    context.restore()
    return
  }

  if (operation.kind === 'cover') {
    context.save()
    context.fillStyle = operation.color
    context.strokeStyle = operation.color
    fillOrStrokeShape(context, operation.shape, width, height)
    context.restore()
    return
  }

  const effect = createCanvas(width, height)
  const effectContext = effect.getContext('2d')!
  effectContext.filter = `blur(${Math.max(0.5, operation.radius * Math.min(width, height))}px)`
  effectContext.drawImage(canvas, 0, 0)
  effectContext.filter = 'none'

  const mask = createCanvas(width, height)
  const maskContext = mask.getContext('2d')!
  maskContext.fillStyle = '#ffffff'
  maskContext.strokeStyle = '#ffffff'
  fillOrStrokeShape(maskContext, operation.shape, width, height)
  effectContext.globalCompositeOperation = 'destination-in'
  effectContext.drawImage(mask, 0, 0)
  effectContext.globalCompositeOperation = 'source-over'
  context.drawImage(effect, 0, 0)
}

function boundsForOperation(operation: Operation): { x: number; y: number; width: number; height: number } {
  if (operation.kind === 'line') {
    const padding = operation.width / 2
    const x = Math.min(operation.start.x, operation.end.x) - padding
    const y = Math.min(operation.start.y, operation.end.y) - padding
    return {
      x,
      y,
      width: Math.abs(operation.end.x - operation.start.x) + padding * 2,
      height: Math.abs(operation.end.y - operation.start.y) + padding * 2,
    }
  }
  if (operation.shape.type === 'rect') return operation.shape
  const xs = operation.shape.points.map((point) => point.x)
  const ys = operation.shape.points.map((point) => point.y)
  const padding = operation.shape.width / 2
  return {
    x: Math.min(...xs) - padding,
    y: Math.min(...ys) - padding,
    width: Math.max(...xs) - Math.min(...xs) + padding * 2,
    height: Math.max(...ys) - Math.min(...ys) + padding * 2,
  }
}

export function drawSelection(
  context: CanvasRenderingContext2D,
  operation: Operation,
  width: number,
  height: number,
) {
  const bounds = boundsForOperation(operation)
  context.save()
  context.strokeStyle = '#ffffff'
  context.lineWidth = 3
  context.setLineDash([7, 5])
  context.strokeRect(bounds.x * width, bounds.y * height, bounds.width * width, bounds.height * height)
  context.strokeStyle = '#6d5dfc'
  context.lineWidth = 1
  context.lineDashOffset = 0
  context.strokeRect(bounds.x * width, bounds.y * height, bounds.width * width, bounds.height * height)
  context.restore()
}

export function pointDistance(a: Point, b: Point): number {
  return Math.hypot(a.x - b.x, a.y - b.y)
}
