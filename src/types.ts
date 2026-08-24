export type Point = { x: number; y: number }

export type RectShape = {
  type: 'rect'
  x: number
  y: number
  width: number
  height: number
}

export type BrushShape = {
  type: 'brush'
  points: Point[]
  width: number
}

export type MaskShape = RectShape | BrushShape

export type LineOperation = {
  id: string
  kind: 'line'
  start: Point
  end: Point
  width: number
}

export type BlurOperation = {
  id: string
  kind: 'blur'
  shape: MaskShape
  radius: number
}

export type CoverOperation = {
  id: string
  kind: 'cover'
  shape: MaskShape
  color: string
}

export type Operation = LineOperation | BlurOperation | CoverOperation
export type ToolKind = Operation['kind']
export type ShapeKind = MaskShape['type']

export type JobManifestV1 = {
  version: 1
  operations: OmitId<Operation>[]
  compression: CompressionOptions | null
  video: VideoOptions | null
}

export type CompressionOptions = {
  targetBytes: number
  scalePercent: number
  gifMode: 'balanced' | 'lossless'
  gifLossyLevel: number
}

export type VideoOptions = {
  startSeconds: number
  endSeconds: number
  fps: number
  width: number
  colors: number
  loop: number
}

export type OmitId<T> = T extends unknown ? Omit<T, 'id'> : never

export type GifFrame = {
  pixels: Uint8ClampedArray
  delay: number
}

export type DecodedGif = {
  width: number
  height: number
  frames: GifFrame[]
}

export type JobState = {
  id: string
  state: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
  phase: string
  progress: number
  warnings: string[]
  error?: { code: string; message: string }
  result?: {
    filename: string
    bytes: number
    width: number
    height: number
    frames: number
    targetReached: boolean | null
    mimeType: string
  }
}

export type OutputResult = {
  url: string
  blob: Blob
  filename: string
  bytes: number
  width: number
  height: number
  frames: number
  targetReached: boolean | null
  warnings: string[]
}
