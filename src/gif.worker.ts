/// <reference lib="webworker" />

import { decompressFrames, parseGIF } from 'gifuct-js'

type DecodeRequest = { buffer: ArrayBuffer }

self.onmessage = (event: MessageEvent<DecodeRequest>) => {
  try {
    const gif = parseGIF(event.data.buffer)
    const rawFrames = decompressFrames(gif, true)
    const width = Number(gif.lsd.width)
    const height = Number(gif.lsd.height)
    let composed = new Uint8ClampedArray(width * height * 4)
    const frames: Array<{ pixels: ArrayBuffer; delay: number }> = []
    const transfers: Transferable[] = []

    for (const frame of rawFrames) {
      const before = frame.disposalType === 3 ? composed.slice() : null
      const { left, top, width: patchWidth, height: patchHeight } = frame.dims
      const patch = frame.patch as Uint8ClampedArray

      for (let y = 0; y < patchHeight; y += 1) {
        for (let x = 0; x < patchWidth; x += 1) {
          const source = (y * patchWidth + x) * 4
          const targetX = left + x
          const targetY = top + y
          if (targetX < 0 || targetY < 0 || targetX >= width || targetY >= height) continue
          const target = (targetY * width + targetX) * 4
          if (patch[source + 3] !== 0) {
            composed[target] = patch[source]
            composed[target + 1] = patch[source + 1]
            composed[target + 2] = patch[source + 2]
            composed[target + 3] = patch[source + 3]
          }
        }
      }

      const snapshot = composed.slice()
      frames.push({ pixels: snapshot.buffer, delay: Math.max(20, Number(frame.delay) || 100) })
      transfers.push(snapshot.buffer)

      if (frame.disposalType === 2) {
        for (let y = 0; y < patchHeight; y += 1) {
          const rowStart = ((top + y) * width + left) * 4
          composed.fill(0, rowStart, rowStart + patchWidth * 4)
        }
      } else if (frame.disposalType === 3 && before) {
        composed = before
      }
    }

    self.postMessage({ ok: true, width, height, frames }, transfers)
  } catch (error) {
    self.postMessage({
      ok: false,
      message: error instanceof Error ? error.message : 'GIF 解码失败',
    })
  }
}

