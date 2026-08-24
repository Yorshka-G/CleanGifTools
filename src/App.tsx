import {
  AlertTriangle,
  Brush,
  Check,
  ChevronDown,
  Download,
  Droplets,
  FileImage,
  Film,
  Focus,
  ImagePlus,
  Layers3,
  LoaderCircle,
  Minus,
  Pause,
  Play,
  Redo2,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  Undo2,
  UploadCloud,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  applyCanvasOperation,
  clamp,
  drawSelection,
  formatBytes,
  isCompressibleFile,
  isSupportedFile,
  operationLabel,
  pointDistance,
} from './editor'
import {
  localizeBackendError,
  localizeBackendText,
  translate,
  type Locale,
  type TranslationKey,
} from './i18n'
import type {
  DecodedGif,
  JobManifestV1,
  JobState,
  MaskShape,
  Operation,
  OutputResult,
  Point,
  ShapeKind,
  ToolKind,
  VideoOptions,
} from './types'

const ACCEPT = '.png,.jpg,.jpeg,.webp,.gif,.mp4'

function makeId() {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`
}

function sleep(milliseconds: number) {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds))
}

async function readError(response: Response, fallback: string, locale: Locale) {
  try {
    const payload = await response.json()
    if (locale === 'en') return localizeBackendError(locale, payload.error?.code, fallback)
    return payload.error?.message ?? fallback
  } catch {
    return fallback
  }
}

function App() {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const viewportRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const draftRef = useRef<Operation | null>(null)
  const pointerStartRef = useRef<Point | null>(null)
  const activeJobRef = useRef<string | null>(null)
  const [locale, setLocale] = useState<Locale>(() => window.localStorage.getItem('yinge-locale') === 'en' ? 'en' : 'zh')
  const t = useCallback((key: TranslationKey) => translate(locale, key), [locale])

  const [file, setFile] = useState<File | null>(null)
  const [fileUrl, setFileUrl] = useState<string | null>(null)
  const [imageElement, setImageElement] = useState<HTMLImageElement | null>(null)
  const [videoElement, setVideoElement] = useState<HTMLVideoElement | null>(null)
  const [videoDuration, setVideoDuration] = useState(0)
  const [videoPlaying, setVideoPlaying] = useState(false)
  const [videoTick, setVideoTick] = useState(0)
  const [gif, setGif] = useState<DecodedGif | null>(null)
  const [gifFrame, setGifFrame] = useState(0)
  const [gifPlaying, setGifPlaying] = useState(true)
  const [sourceSize, setSourceSize] = useState({ width: 0, height: 0 })
  const [loadingLabel, setLoadingLabel] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [serviceReady, setServiceReady] = useState<boolean | null>(null)

  const [tool, setTool] = useState<ToolKind>('line')
  const [shapeKind, setShapeKind] = useState<ShapeKind>('rect')
  const [lineWidth, setLineWidth] = useState(0.018)
  const [brushWidth, setBrushWidth] = useState(0.06)
  const [blurRadius, setBlurRadius] = useState(0.018)
  const [coverColor, setCoverColor] = useState('#000000')
  const [videoStart, setVideoStart] = useState('0')
  const [videoEnd, setVideoEnd] = useState('10')
  const [videoFps, setVideoFps] = useState(12)
  const [videoWidth, setVideoWidth] = useState(640)
  const [videoColors, setVideoColors] = useState(128)
  const [videoLoop, setVideoLoop] = useState(0)
  const [draft, setDraft] = useState<Operation | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [history, setHistory] = useState<Operation[][]>([[]])
  const [historyIndex, setHistoryIndex] = useState(0)
  const operations = history[historyIndex] ?? []

  const [viewportSize, setViewportSize] = useState({ width: 900, height: 640 })
  const [zoom, setZoom] = useState(1)
  const [targetValue, setTargetValue] = useState('500')
  const [targetUnit, setTargetUnit] = useState<'KB' | 'MB'>('KB')
  const [outputScalePercent, setOutputScalePercent] = useState(100)
  const [gifCompressionMode, setGifCompressionMode] = useState<'balanced' | 'lossless'>('balanced')
  const [gifLossyLevel, setGifLossyLevel] = useState(75)
  const [job, setJob] = useState<JobState | null>(null)
  const [result, setResult] = useState<OutputResult | null>(null)

  const isGif = Boolean(file && /\.gif$/i.test(file.name))
  const isVideo = Boolean(file && /\.mp4$/i.test(file.name))
  const canCompress = Boolean(file && isCompressibleFile(file))
  const busy = job?.state === 'queued' || job?.state === 'running'
  const compressionBaseSize = useMemo(() => {
    if (!sourceSize.width || !sourceSize.height) return { width: 0, height: 0 }
    if (!isVideo) return sourceSize
    const requestedWidth = Math.min(Math.max(2, Math.round(videoWidth)), sourceSize.width)
    const width = Math.max(2, requestedWidth - requestedWidth % 2)
    const rawHeight = Math.max(2, Math.round(sourceSize.height * width / sourceSize.width))
    return { width, height: Math.max(2, rawHeight - rawHeight % 2) }
  }, [isVideo, sourceSize, videoWidth])
  const compressedOutputSize = useMemo(() => ({
    width: Math.max(1, Math.round(compressionBaseSize.width * outputScalePercent / 100)),
    height: Math.max(1, Math.round(compressionBaseSize.height * outputScalePercent / 100)),
  }), [compressionBaseSize, outputScalePercent])

  useEffect(() => {
    window.localStorage.setItem('yinge-locale', locale)
    document.documentElement.lang = locale === 'zh' ? 'zh-CN' : 'en'
    document.title = locale === 'zh' ? '隐格 · 图片与 GIF 打码工具' : 'Yinge · Image & GIF Privacy Toolkit'
  }, [locale])

  useEffect(() => {
    fetch('/api/health')
      .then((response) => setServiceReady(response.ok))
      .catch(() => setServiceReady(false))
  }, [])

  useEffect(() => {
    const viewport = viewportRef.current
    if (!viewport) return
    const observer = new ResizeObserver(([entry]) => {
      setViewportSize({ width: entry.contentRect.width, height: entry.contentRect.height })
    })
    observer.observe(viewport)
    return () => observer.disconnect()
  }, [file])

  useEffect(() => {
    if (!gif || !gifPlaying) return
    const delay = gif.frames[gifFrame]?.delay ?? 100
    const timer = window.setTimeout(() => setGifFrame((index) => (index + 1) % gif.frames.length), delay)
    return () => window.clearTimeout(timer)
  }, [gif, gifFrame, gifPlaying])

  useEffect(() => {
    if (!videoElement || !videoPlaying) return
    let animationFrame = 0
    const renderVideo = () => {
      const rangeStart = Math.max(0, Number(videoStart) || 0)
      const rangeEnd = Math.min(videoDuration, Number(videoEnd) || videoDuration)
      if (rangeEnd > rangeStart && videoElement.currentTime >= rangeEnd) videoElement.currentTime = rangeStart
      setVideoTick((tick) => tick + 1)
      animationFrame = requestAnimationFrame(renderVideo)
    }
    animationFrame = requestAnimationFrame(renderVideo)
    return () => cancelAnimationFrame(animationFrame)
  }, [videoElement, videoPlaying, videoStart, videoEnd, videoDuration])

  useEffect(() => {
    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      if (operations.length > 0 || busy) event.preventDefault()
    }
    window.addEventListener('beforeunload', handleBeforeUnload)
    return () => window.removeEventListener('beforeunload', handleBeforeUnload)
  }, [operations.length, busy])

  const commitOperations = useCallback(
    (next: Operation[]) => {
      setHistory((current) => [...current.slice(0, historyIndex + 1), next])
      setHistoryIndex(historyIndex + 1)
      setSelectedId(null)
    },
    [historyIndex],
  )

  const undo = useCallback(() => {
    setHistoryIndex((index) => Math.max(0, index - 1))
    setSelectedId(null)
  }, [])

  const redo = useCallback(() => {
    setHistoryIndex((index) => Math.min(history.length - 1, index + 1))
    setSelectedId(null)
  }, [history.length])

  const deleteSelected = useCallback(() => {
    if (!selectedId) return
    commitOperations(operations.filter((operation) => operation.id !== selectedId))
  }, [commitOperations, operations, selectedId])

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement
      if (target.matches('input, select, textarea')) return
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {
        event.preventDefault()
        if (event.shiftKey) redo()
        else undo()
      } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'y') {
        event.preventDefault()
        redo()
      } else if (event.key === 'Delete' || event.key === 'Backspace') {
        deleteSelected()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [deleteSelected, redo, undo])

  const fitScale = useMemo(() => {
    if (!sourceSize.width || !sourceSize.height) return 1
    return Math.min(
      Math.max(120, viewportSize.width - 64) / sourceSize.width,
      Math.max(120, viewportSize.height - 64) / sourceSize.height,
      1,
    )
  }, [sourceSize, viewportSize])

  const displaySize = useMemo(() => {
    const rawWidth = Math.max(1, Math.round(sourceSize.width * fitScale * zoom))
    const rawHeight = Math.max(1, Math.round(sourceSize.height * fitScale * zoom))
    const limitingScale = Math.min(1, 8192 / rawWidth, 8192 / rawHeight)
    return { width: Math.round(rawWidth * limitingScale), height: Math.round(rawHeight * limitingScale) }
  }, [sourceSize, fitScale, zoom])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas || !file || !displaySize.width || !displaySize.height) return
    canvas.width = displaySize.width
    canvas.height = displaySize.height
    const context = canvas.getContext('2d')
    if (!context) return
    context.clearRect(0, 0, canvas.width, canvas.height)
    context.imageSmoothingEnabled = true
    context.imageSmoothingQuality = 'high'

    if (videoElement) {
      context.drawImage(videoElement, 0, 0, canvas.width, canvas.height)
    } else if (gif && gif.frames.length > 0) {
      const sourceCanvas = document.createElement('canvas')
      sourceCanvas.width = gif.width
      sourceCanvas.height = gif.height
      const sourceContext = sourceCanvas.getContext('2d')!
      const pixels = gif.frames[gifFrame % gif.frames.length].pixels
      sourceContext.putImageData(new ImageData(pixels, gif.width, gif.height), 0, 0)
      context.drawImage(sourceCanvas, 0, 0, canvas.width, canvas.height)
    } else if (imageElement) {
      context.drawImage(imageElement, 0, 0, canvas.width, canvas.height)
    } else {
      return
    }

    for (const operation of operations) applyCanvasOperation(canvas, context, operation)
    if (draft) applyCanvasOperation(canvas, context, draft)
    const selected = operations.find((operation) => operation.id === selectedId)
    if (selected) drawSelection(context, selected, canvas.width, canvas.height)
  }, [displaySize, draft, file, gif, gifFrame, imageElement, operations, selectedId, videoElement, videoTick])

  const clearResult = useCallback(() => {
    setResult((current) => {
      if (current) URL.revokeObjectURL(current.url)
      return null
    })
  }, [])

  const decodeGif = useCallback(async (selectedFile: File) => {
    setLoadingLabel(t('parsingGif'))
    const worker = new Worker(new URL('./gif.worker.ts', import.meta.url), { type: 'module' })
    try {
      const buffer = await selectedFile.arrayBuffer()
      const decoded = await new Promise<DecodedGif>((resolve, reject) => {
        worker.onmessage = (event) => {
          if (!event.data.ok) {
            reject(new Error(locale === 'zh' && event.data.message ? event.data.message : t('gifDecodeFailed')))
            return
          }
          resolve({
            width: event.data.width,
            height: event.data.height,
            frames: event.data.frames.map((frame: { pixels: ArrayBuffer; delay: number }) => ({
              pixels: new Uint8ClampedArray(frame.pixels),
              delay: frame.delay,
            })),
          })
        }
        worker.onerror = () => reject(new Error(t('gifWorkerStopped')))
        worker.postMessage({ buffer }, [buffer])
      })
      setGif(decoded)
      setSourceSize({ width: decoded.width, height: decoded.height })
      setGifFrame(0)
      setGifPlaying(true)
    } finally {
      worker.terminate()
      setLoadingLabel(null)
    }
  }, [locale, t])

  const openFile = useCallback(
    async (selectedFile: File) => {
      if (!isSupportedFile(selectedFile)) {
        setError(t('unsupportedFile'))
        return
      }
      if ((operations.length > 0 || result) && !window.confirm(t('unsavedConfirm'))) return
      if (busy) {
        setError(t('cancelBeforeOpen'))
        return
      }

      setError(null)
      clearResult()
      if (videoElement) {
        videoElement.pause()
        videoElement.removeAttribute('src')
        videoElement.load()
      }
      setImageElement(null)
      setVideoElement(null)
      setVideoDuration(0)
      setVideoPlaying(false)
      setGif(null)
      setHistory([[]])
      setHistoryIndex(0)
      setSelectedId(null)
      setZoom(1)
      setOutputScalePercent(100)
      setJob(null)
      setFile(selectedFile)

      if (fileUrl) URL.revokeObjectURL(fileUrl)
      const nextUrl = URL.createObjectURL(selectedFile)
      setFileUrl(nextUrl)

      try {
        if (/\.mp4$/i.test(selectedFile.name)) {
          setLoadingLabel(t('readingMp4'))
          const video = document.createElement('video')
          video.preload = 'auto'
          video.muted = true
          video.playsInline = true
          await new Promise<void>((resolve, reject) => {
            video.onloadeddata = () => resolve()
            video.onerror = () => reject(new Error(t('mp4Unreadable')))
            video.src = nextUrl
          })
          const duration = Number.isFinite(video.duration) ? video.duration : 0
          if (duration <= 0) throw new Error(t('mp4DurationFailed'))
          setVideoElement(video)
          setVideoDuration(duration)
          setVideoStart('0')
          setVideoEnd(Math.min(duration, 10).toFixed(2).replace(/\.00$/, ''))
          setVideoWidth(Math.max(64, Math.min(640, video.videoWidth)))
          setSourceSize({ width: video.videoWidth, height: video.videoHeight })
          setLoadingLabel(null)
        } else if (/\.gif$/i.test(selectedFile.name)) {
          await decodeGif(selectedFile)
        } else {
          setLoadingLabel(t('readingImage'))
          const image = new Image()
          image.decoding = 'async'
          await new Promise<void>((resolve, reject) => {
            image.onload = () => resolve()
            image.onerror = () => reject(new Error(t('imageUnreadable')))
            image.src = nextUrl
          })
          setImageElement(image)
          setSourceSize({ width: image.naturalWidth, height: image.naturalHeight })
          setLoadingLabel(null)
        }
      } catch (reason) {
        setLoadingLabel(null)
        setError(reason instanceof Error ? reason.message : t('fileReadFailed'))
        URL.revokeObjectURL(nextUrl)
        setFileUrl(null)
        setFile(null)
      }
    },
    [busy, clearResult, decodeGif, fileUrl, operations.length, result, t, videoElement],
  )

  const handleFiles = useCallback(
    (files: FileList | File[]) => {
      if (files.length > 1) setError(t('firstFileOnly'))
      const selectedFile = files[0]
      if (selectedFile) void openFile(selectedFile)
    },
    [openFile, t],
  )

  const pointerPoint = (event: React.PointerEvent<HTMLCanvasElement>): Point => {
    const rect = event.currentTarget.getBoundingClientRect()
    return {
      x: clamp((event.clientX - rect.left) / rect.width),
      y: clamp((event.clientY - rect.top) / rect.height),
    }
  }

  const updateDraft = (operation: Operation | null) => {
    draftRef.current = operation
    setDraft(operation)
  }

  const handlePointerDown = (event: React.PointerEvent<HTMLCanvasElement>) => {
    if (busy || loadingLabel) return
    event.currentTarget.setPointerCapture(event.pointerId)
    const point = pointerPoint(event)
    pointerStartRef.current = point
    setSelectedId(null)
    let operation: Operation
    if (tool === 'line') {
      operation = { id: makeId(), kind: 'line', start: point, end: point, width: lineWidth }
    } else {
      const shape: MaskShape =
        shapeKind === 'rect'
          ? { type: 'rect', x: point.x, y: point.y, width: 0, height: 0 }
          : { type: 'brush', points: [point], width: brushWidth }
      operation =
        tool === 'blur'
          ? { id: makeId(), kind: 'blur', shape, radius: blurRadius }
          : { id: makeId(), kind: 'cover', shape, color: coverColor }
    }
    updateDraft(operation)
  }

  const handlePointerMove = (event: React.PointerEvent<HTMLCanvasElement>) => {
    const current = draftRef.current
    const start = pointerStartRef.current
    if (!current || !start) return
    const point = pointerPoint(event)
    if (current.kind === 'line') {
      updateDraft({ ...current, end: point })
      return
    }
    if (current.shape.type === 'rect') {
      updateDraft({
        ...current,
        shape: {
          type: 'rect',
          x: Math.min(start.x, point.x),
          y: Math.min(start.y, point.y),
          width: Math.abs(point.x - start.x),
          height: Math.abs(point.y - start.y),
        },
      })
      return
    }
    const points = current.shape.points
    if (pointDistance(points[points.length - 1], point) > 0.002) {
      updateDraft({ ...current, shape: { ...current.shape, points: [...points, point] } })
    }
  }

  const handlePointerUp = (event: React.PointerEvent<HTMLCanvasElement>) => {
    const current = draftRef.current
    if (!current) return
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId)
    const isMeaningful =
      current.kind === 'line'
        ? pointDistance(current.start, current.end) > 0.003
        : current.shape.type === 'brush'
          ? current.shape.points.length > 0
          : current.shape.width > 0.003 && current.shape.height > 0.003
    if (isMeaningful) commitOperations([...operations, current])
    updateDraft(null)
    pointerStartRef.current = null
  }

  const runJob = async (withCompression: boolean) => {
    if (!file || busy) return
    setError(null)
    clearResult()
    let compression: JobManifestV1['compression'] = null
    let videoOptions: VideoOptions | null = null
    if (isVideo) {
      const startSeconds = Number(videoStart)
      const endSeconds = Number(videoEnd)
      if (!Number.isFinite(startSeconds) || startSeconds < 0 || !Number.isFinite(endSeconds) || endSeconds <= startSeconds) {
        setError(t('invalidVideoRange'))
        return
      }
      if (endSeconds > videoDuration + 0.05) {
        setError(t('endAfterDuration'))
        return
      }
      if (Math.ceil((endSeconds - startSeconds) * videoFps) > 900) {
        setError(t('tooManyFrames'))
        return
      }
      videoOptions = {
        startSeconds,
        endSeconds,
        fps: videoFps,
        width: videoWidth,
        colors: videoColors,
        loop: videoLoop,
      }
    }
    if (withCompression) {
      if (!canCompress) {
        setError(t('compressionUnsupported'))
        return
      }
      const numeric = Number(targetValue)
      if (!Number.isFinite(numeric) || numeric <= 0) {
        setError(t('targetPositive'))
        return
      }
      compression = {
        targetBytes: Math.round(numeric * (targetUnit === 'MB' ? 1024 ** 2 : 1024)),
        scalePercent: outputScalePercent,
        gifMode: gifCompressionMode,
        gifLossyLevel,
      }
    }

    const cleanOperations = operations.map(({ id: _id, ...operation }) => operation)
    const manifest: JobManifestV1 = { version: 1, operations: cleanOperations, compression, video: videoOptions }
    const body = new FormData()
    body.append('file', file, file.name)
    body.append('manifest', JSON.stringify(manifest))

    try {
      const response = await fetch('/api/jobs', { method: 'POST', body })
      if (!response.ok) throw new Error(await readError(response, t('createJobFailed'), locale))
      let status = (await response.json()) as JobState
      activeJobRef.current = status.id
      setJob(status)

      while (activeJobRef.current === status.id && !['completed', 'failed', 'cancelled'].includes(status.state)) {
        await sleep(350)
        if (activeJobRef.current !== status.id) return
        const statusResponse = await fetch(`/api/jobs/${status.id}`)
        if (!statusResponse.ok) throw new Error(await readError(statusResponse, t('readStatusFailed'), locale))
        status = (await statusResponse.json()) as JobState
        setJob(status)
      }

      if (status.state === 'failed') throw new Error(localizeBackendError(locale, status.error?.code, status.error?.message ?? t('processingFailed')))
      if (status.state !== 'completed' || !status.result) return
      const resultResponse = await fetch(`/api/jobs/${status.id}/result`)
      if (!resultResponse.ok) throw new Error(await readError(resultResponse, t('downloadFailed'), locale))
      const blob = await resultResponse.blob()
      const url = URL.createObjectURL(blob)
      setResult({
        url,
        blob,
        filename: status.result.filename,
        bytes: status.result.bytes,
        width: status.result.width,
        height: status.result.height,
        frames: status.result.frames,
        targetReached: status.result.targetReached,
        warnings: status.warnings,
      })
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t('processingFailed'))
      setJob(null)
    } finally {
      activeJobRef.current = null
    }
  }

  const cancelJob = async () => {
    const jobId = activeJobRef.current
    if (!jobId) return
    activeJobRef.current = null
    setJob((current) => (current ? { ...current, state: 'cancelled', phase: t('cancelled') } : null))
    try {
      await fetch(`/api/jobs/${jobId}`, { method: 'DELETE' })
    } catch {
      // The local process may have stopped; the UI is already cancelled.
    }
  }

  const toggleVideoPlayback = async () => {
    if (!videoElement) return
    if (videoPlaying) {
      videoElement.pause()
      setVideoPlaying(false)
      return
    }
    const rangeStart = Math.max(0, Number(videoStart) || 0)
    const rangeEnd = Math.min(videoDuration, Number(videoEnd) || videoDuration)
    if (videoElement.currentTime < rangeStart || videoElement.currentTime >= rangeEnd) {
      videoElement.currentTime = rangeStart
    }
    try {
      await videoElement.play()
      setVideoPlaying(true)
    } catch {
      setError(t('videoPlayBlocked'))
    }
  }

  const shortEdge = Math.min(sourceSize.width, sourceSize.height)

  return (
    <div
      className="app"
      onDragEnter={(event) => {
        event.preventDefault()
        setIsDragging(true)
      }}
      onDragOver={(event) => event.preventDefault()}
      onDragLeave={(event) => {
        if (event.currentTarget === event.target) setIsDragging(false)
      }}
      onDrop={(event) => {
        event.preventDefault()
        setIsDragging(false)
        handleFiles(event.dataTransfer.files)
      }}
    >
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark"><Focus size={22} strokeWidth={2.3} /></div>
          <div>
            <strong>{locale === 'zh' ? '隐格' : 'Yinge'}</strong>
            <span>{t('brandSubtitle')}</span>
          </div>
        </div>
        <div className="topbar-actions">
          <div className="language-switch" role="group" aria-label="Language / 语言">
            <button className={locale === 'zh' ? 'active' : ''} onClick={() => setLocale('zh')}>中文</button>
            <button className={locale === 'en' ? 'active' : ''} onClick={() => setLocale('en')}>English</button>
          </div>
          <div className={`privacy-pill ${serviceReady === false ? 'offline' : ''}`}>
            <ShieldCheck size={16} />
            {serviceReady === false ? t('serviceOffline') : t('privateProcessing')}
          </div>
        </div>
      </header>

      {!file ? (
        <main className="welcome">
          <section className="welcome-copy">
            <div className="eyebrow"><Sparkles size={15} /> {t('welcomeEyebrow')}</div>
            <h1>{t('welcomeLead')}<br /><em>{t('welcomeAccent')}</em>{t('welcomeTail')}</h1>
            <p>{t('welcomeDescription')}</p>
            <div className="feature-row">
              <span><Minus size={17} /> {t('straightLine')}</span>
              <span><Droplets size={17} /> {t('regionBlur')}</span>
              <span><Layers3 size={17} /> {t('colorCover')}</span>
            </div>
          </section>
          <button className={`drop-card ${isDragging ? 'dragging' : ''}`} onClick={() => fileInputRef.current?.click()}>
            <div className="drop-icon"><UploadCloud size={32} /></div>
            <strong>{isDragging ? t('dropRelease') : t('dropHere')}</strong>
            <span>{t('chooseFile')}</span>
            <small>{t('supportedHelp')}</small>
          </button>
          <div className="local-note"><ShieldCheck size={17} /> {t('localPrivacy')}</div>
        </main>
      ) : (
        <main className="editor-layout">
          <aside className="tool-rail" aria-label={t('editTools')}>
            <ToolButton active={tool === 'line'} icon={<Minus />} label={t('line')} onClick={() => setTool('line')} />
            <ToolButton active={tool === 'blur'} icon={<Droplets />} label={t('blur')} onClick={() => setTool('blur')} />
            <ToolButton active={tool === 'cover'} icon={<Layers3 />} label={t('cover')} onClick={() => setTool('cover')} />
            <div className="rail-divider" />
            <ToolButton disabled={historyIndex === 0} icon={<Undo2 />} label={t('undo')} onClick={undo} />
            <ToolButton disabled={historyIndex >= history.length - 1} icon={<Redo2 />} label={t('redo')} onClick={redo} />
          </aside>

          <section className="stage-column">
            <div className="file-bar">
              <div className="file-identity">
                <div className="file-thumb"><FileImage size={19} /></div>
                <div><strong title={file.name}>{file.name}</strong><span>{sourceSize.width} × {sourceSize.height} · {formatBytes(file.size)}{gif ? ` · ${gif.frames.length} ${t('framesSuffix')}` : ''}{isVideo ? ` · ${videoDuration.toFixed(1)} ${t('secondsSuffix')}` : ''}</span></div>
              </div>
              <button className="quiet-button" disabled={busy} onClick={() => fileInputRef.current?.click()}><ImagePlus size={17} /> {t('changeFile')}</button>
            </div>

            <div className="canvas-viewport" ref={viewportRef}>
              <div className="canvas-pad" style={{ width: displaySize.width + 48, height: displaySize.height + 48 }}>
                <canvas
                  ref={canvasRef}
                  className={`editor-canvas tool-${tool}`}
                  style={{ width: displaySize.width, height: displaySize.height }}
                  onPointerDown={handlePointerDown}
                  onPointerMove={handlePointerMove}
                  onPointerUp={handlePointerUp}
                  onPointerCancel={handlePointerUp}
                />
              </div>
              {loadingLabel && <div className="canvas-loading"><LoaderCircle className="spin" />{loadingLabel}</div>}
              {isDragging && <div className="drop-overlay"><UploadCloud size={34} /><strong>{t('dropNewFile')}</strong></div>}
            </div>

            <div className="stage-controls">
              {videoElement ? (
                <button className="icon-button" title={videoPlaying ? t('pauseVideo') : t('playVideo')} onClick={() => void toggleVideoPlayback()}>
                  {videoPlaying ? <Pause size={16} /> : <Play size={16} />}
                </button>
              ) : gif ? (
                <button className="icon-button" title={gifPlaying ? t('pauseAnimation') : t('playAnimation')} onClick={() => setGifPlaying((value) => !value)}>
                  {gifPlaying ? <Pause size={16} /> : <Play size={16} />}
                </button>
              ) : <span />}
              <div className="zoom-controls">
                <button className="icon-button" title={t('zoomOut')} onClick={() => setZoom((value) => clamp(value - 0.2, 0.25, 4))}><ZoomOut size={16} /></button>
                <button className="zoom-value" title={t('fitWindow')} onClick={() => setZoom(1)}>{Math.round(zoom * 100)}%</button>
                <button className="icon-button" title={t('zoomIn')} onClick={() => setZoom((value) => clamp(value + 0.2, 0.25, 4))}><ZoomIn size={16} /></button>
                <button className="icon-button" title={t('fitWindow')} onClick={() => setZoom(1)}><Focus size={16} /></button>
              </div>
            </div>
          </section>

          <aside className="inspector">
            {isVideo && (
              <section className="panel-section video-settings">
                <div className="section-heading video-heading">
                  <div><span>{t('mp4ToGif')}</span><h2>{t('conversionSettings')}</h2></div>
                  <div className="video-icon"><Film size={17} /></div>
                </div>
                <div className="time-fields">
                  <label><span>{t('startTime')}</span><div><input type="number" min="0" max={videoDuration} step="0.1" value={videoStart} onChange={(event) => setVideoStart(event.target.value)} /><i>{t('secondsSuffix')}</i></div></label>
                  <label><span>{t('endTime')}</span><div><input type="number" min="0.1" max={videoDuration} step="0.1" value={videoEnd} onChange={(event) => setVideoEnd(event.target.value)} /><i>{t('secondsSuffix')}</i></div></label>
                </div>
                <div className="video-option-grid">
                  <label><span>{t('frameRate')}</span><select value={videoFps} onChange={(event) => setVideoFps(Number(event.target.value))}>{[5, 8, 10, 12, 15, 20, 24, 30].map((fps) => <option key={fps} value={fps}>{fps} FPS</option>)}</select></label>
                  <label><span>{t('outputWidth')}</span><div className="number-with-unit"><input type="number" min="64" max="1920" step="2" value={videoWidth} onChange={(event) => setVideoWidth(Math.max(64, Math.min(1920, Number(event.target.value) || 64)))} /><i>px</i></div></label>
                  <label><span>{t('colorCount')}</span><select value={videoColors} onChange={(event) => setVideoColors(Number(event.target.value))}>{[256, 128, 64, 32, 16].map((colors) => <option key={colors} value={colors}>{colors} {t('colorsSuffix')}</option>)}</select></label>
                  <label><span>{t('loop')}</span><select value={videoLoop} onChange={(event) => setVideoLoop(Number(event.target.value))}><option value={0}>{t('infiniteLoop')}</option><option value={1}>{t('loopOnce')}</option><option value={3}>{t('loopThreeTimes')}</option></select></label>
                </div>
                <div className="frame-estimate"><Film size={14} /><span>{t('estimatedFrames')} <strong>{Math.max(0, Math.ceil(((Number(videoEnd) || 0) - (Number(videoStart) || 0)) * videoFps))}</strong> {t('framesSuffix')}</span><small>{t('frameLimit')}</small></div>
              </section>
            )}
            <section className="panel-section tool-settings">
              <div className="section-heading"><div><span>{t('currentTool')}</span><h2>{tool === 'line' ? t('blackLine') : tool === 'blur' ? t('regionBlur') : t('blockCover')}</h2></div><span className={`tool-dot ${tool}`} /></div>
              {tool !== 'line' && (
                <div className="segmented" role="group" aria-label={t('drawingMode')}>
                  <button className={shapeKind === 'rect' ? 'active' : ''} onClick={() => setShapeKind('rect')}><Square size={15} /> {t('rectangle')}</button>
                  <button className={shapeKind === 'brush' ? 'active' : ''} onClick={() => setShapeKind('brush')}><Brush size={15} /> {t('brush')}</button>
                </div>
              )}
              {tool === 'line' ? (
                <RangeField label={t('lineWidth')} value={lineWidth} min={0.002} max={0.12} step={0.002} onChange={setLineWidth} suffix={`${Math.max(1, Math.round(lineWidth * shortEdge))} px`} />
              ) : (
                <>
                  {shapeKind === 'brush' && <RangeField label={t('brushSize')} value={brushWidth} min={0.005} max={0.2} step={0.005} onChange={setBrushWidth} suffix={`${Math.max(1, Math.round(brushWidth * shortEdge))} px`} />}
                  {tool === 'blur' && <RangeField label={t('blurStrength')} value={blurRadius} min={0.002} max={0.08} step={0.002} onChange={setBlurRadius} suffix={`${Math.max(1, Math.round(blurRadius * shortEdge))} px`} />}
                  {tool === 'cover' && (
                    <label className="color-field"><span>{t('coverColor')}</span><div><input type="color" value={coverColor} onChange={(event) => setCoverColor(event.target.value)} /><code>{coverColor.toUpperCase()}</code></div></label>
                  )}
                </>
              )}
              <p className="tool-hint">{tool === 'line' ? t('lineHint') : shapeKind === 'rect' ? t('rectHint') : t('brushHint')}</p>
            </section>

            <section className="panel-section operations-section">
              <div className="section-title-row"><h3>{t('operationHistory')} <span>{operations.length}</span></h3>{operations.length > 0 && <button className="text-button danger" onClick={() => commitOperations([])}>{t('clearAll')}</button>}</div>
              {operations.length === 0 ? (
                <div className="empty-operations"><Brush size={19} /><span>{t('startDrawing')}</span></div>
              ) : (
                <div className="operation-list">
                  {operations.map((operation, index) => (
                    <button key={operation.id} className={selectedId === operation.id ? 'selected' : ''} onClick={() => setSelectedId(operation.id)}>
                      <span className={`operation-swatch ${operation.kind}`} style={operation.kind === 'cover' ? { background: operation.color } : undefined} />
                      <span>{operationLabel(operation, index, locale)}</span>
                      {selectedId === operation.id && <Check size={15} />}
                    </button>
                  ))}
                </div>
              )}
              <button className="delete-operation" disabled={!selectedId} onClick={deleteSelected}><Trash2 size={15} /> {t('deleteSelected')}</button>
            </section>

            <section className="panel-section export-section">
              <div className="section-title-row"><h3>{isVideo ? t('convertCompress') : t('exportCompress')}</h3><span className="format-badge">{isVideo ? 'GIF' : file.name.split('.').pop()?.toUpperCase()}</span></div>
              <label className={`target-field ${!canCompress ? 'disabled' : ''}`}>
                <span>{t('targetFileSize')}</span>
                <div><input value={targetValue} disabled={!canCompress || busy} inputMode="decimal" onChange={(event) => setTargetValue(event.target.value)} /><select value={targetUnit} disabled={!canCompress || busy} onChange={(event) => setTargetUnit(event.target.value as 'KB' | 'MB')}><option>KB</option><option>MB</option></select><ChevronDown size={14} /></div>
              </label>
              {canCompress && <RangeField label={t('outputDimensions')} value={outputScalePercent} min={10} max={100} step={5} disabled={busy} onChange={setOutputScalePercent} suffix={`${outputScalePercent}% · ${compressedOutputSize.width} × ${compressedOutputSize.height} px`} />}
              {canCompress && (isGif || isVideo) && (
                <>
                  <div className="segmented compression-mode" role="group" aria-label={t('gifCompressionMode')}>
                    <button className={gifCompressionMode === 'balanced' ? 'active' : ''} onClick={() => setGifCompressionMode('balanced')}>{t('balanced')}</button>
                    <button className={gifCompressionMode === 'lossless' ? 'active' : ''} onClick={() => setGifCompressionMode('lossless')}>{t('lossless')}</button>
                  </div>
                  {gifCompressionMode === 'balanced' && <RangeField label={t('maxLossiness')} value={gifLossyLevel} min={10} max={200} step={5} onChange={setGifLossyLevel} suffix={gifLossyLevel === 75 ? `75 · ${t('recommended')}` : String(gifLossyLevel)} />}
                </>
              )}
              {canCompress && (isGif || isVideo) && gifCompressionMode === 'balanced' && <p className="compression-note">{t('balancedNote')}</p>}
              {canCompress && (isGif || isVideo) && gifCompressionMode === 'lossless' && <p className="compression-note">{t('losslessNote')}</p>}
              {canCompress && !isGif && !isVideo && <p className="compression-note">{t('pngNote')}</p>}
              {!canCompress && <p className="compression-note">{t('staticNote')}</p>}
              <button className="primary-button" disabled={busy || (!isVideo && operations.length === 0)} onClick={() => void runJob(false)}>{busy ? <LoaderCircle className="spin" /> : isVideo ? <Film /> : <Download />} {isVideo ? t('convertToGif') : t('exportOnly')}</button>
              <button className="secondary-button" disabled={!canCompress || busy} onClick={() => void runJob(true)}>{busy ? <LoaderCircle className="spin" /> : <Sparkles />} {isVideo ? t('compressConvert') : t('compressExport')}</button>
            </section>

            {job && busy && (
              <section className="job-card">
                <div><LoaderCircle className="spin" /><span><strong>{localizeBackendText(locale, job.phase)}</strong><small>{Math.round(job.progress * 100)}%</small></span></div>
                <div className="progress-track"><i style={{ width: `${Math.max(3, job.progress * 100)}%` }} /></div>
                <button onClick={() => void cancelJob()}><X size={14} /> {t('cancelJob')}</button>
              </section>
            )}

            {result && (
              <section className="result-card">
                <div className="result-status"><div><Check size={18} /></div><span><strong>{result.targetReached === false ? t('bestResult') : t('processComplete')}</strong><small>{result.filename}</small></span></div>
                <img src={result.url} alt={t('resultPreview')} />
                <div className="result-stats"><span><small>{t('outputFileSize')}</small><strong>{formatBytes(result.bytes)}</strong></span><span><small>{t('dimensions')}</small><strong>{result.width} × {result.height}</strong></span>{result.frames > 1 && <span><small>{t('frameCount')}</small><strong>{result.frames}</strong></span>}</div>
                {result.targetReached === false && <div className="warning"><AlertTriangle size={15} /> {t('targetUnreached')}</div>}
                {result.warnings.map((warning) => <div className="warning" key={warning}><AlertTriangle size={15} /> {localizeBackendText(locale, warning)}</div>)}
                <a className="download-button" href={result.url} download={result.filename}><Download size={17} /> {t('downloadResult')}</a>
              </section>
            )}
          </aside>
        </main>
      )}

      {error && <div className="toast error-toast"><AlertTriangle size={18} /><span>{error}</span><button onClick={() => setError(null)}><X size={16} /></button></div>}
      {isDragging && !file && <div className="global-drop-glow" />}
      <input
        ref={fileInputRef}
        className="visually-hidden"
        type="file"
        accept={ACCEPT}
        onChange={(event) => {
          if (event.target.files) handleFiles(event.target.files)
          event.target.value = ''
        }}
      />
    </div>
  )
}

function ToolButton({ active = false, disabled = false, icon, label, onClick }: { active?: boolean; disabled?: boolean; icon: React.ReactNode; label: string; onClick: () => void }) {
  return <button className={`tool-button ${active ? 'active' : ''}`} disabled={disabled} onClick={onClick}>{icon}<span>{label}</span></button>
}

function RangeField({ label, value, min, max, step, suffix, disabled = false, onChange }: { label: string; value: number; min: number; max: number; step: number; suffix: string; disabled?: boolean; onChange: (value: number) => void }) {
  const progress = ((value - min) / (max - min)) * 100
  return <label className={`range-field ${disabled ? 'disabled' : ''}`}><span><b>{label}</b><output>{suffix}</output></span><input type="range" value={value} min={min} max={max} step={step} disabled={disabled} style={{ '--range-progress': `${progress}%` } as React.CSSProperties} onChange={(event) => onChange(Number(event.target.value))} /></label>
}

export default App
