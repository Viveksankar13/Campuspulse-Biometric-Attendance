import React, { useCallback, useEffect, useRef, useState } from 'react'
import { CheckCircle2, Loader2, RefreshCw, ScanFace, Upload, VideoOff, XCircle } from 'lucide-react'
import { ApiError } from '@/api/client'
import { Button, StatusAlert } from '@/components/common/ui'

export interface FaceScanStatus {
  state: 'idle' | 'scanning' | 'verified' | 'failed'
  label: string
}

const FACE_ERROR_LABELS: Record<string, string> = {
  NO_FACE_DETECTED: 'No face detected — bring your face into the frame',
  FACE_VERIFICATION_FAILED: 'Face not recognised — features do not match enrolled profile',
  MULTIPLE_FACES_DETECTED: 'Multiple faces detected — only one person allowed',
  FACE_TOO_SMALL: 'Move closer — face too far from camera',
  IMAGE_TOO_DARK: 'Too dark — move to a well-lit area',
  IMAGE_OVEREXPOSED: 'Too bright — avoid glare or strong backlight',
  LOW_CONTRAST_FACE: 'Low contrast — adjust lighting and retry',
  IMAGE_TOO_BLURRY: 'Image too blurry — hold steady and retry',
  HEAD_TILT_TOO_LARGE: 'Keep your head level with the camera',
  FACE_NOT_FRONTAL: 'Look directly into the camera',
  STATIC_FRAME_REPLAY: 'Live camera movement required — hold steady and retry',
  INCONSISTENT_LIVE_FRAMES: 'Keep your face steady during capture',
}

export function getFaceScanErrorLabel(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code && FACE_ERROR_LABELS[err.code]) {
      return FACE_ERROR_LABELS[err.code]
    }
    if (err.status >= 500) {
      return 'Server is restarting or temporarily busy — please retry in a few seconds'
    }
  }
  return 'Face not recognised or biometric check failed'
}

interface FaceCameraCaptureProps {
  busy?: boolean
  captureLabel?: string
  multiFrameLiveness?: boolean
  scanStatus?: FaceScanStatus
  onBeforeCapture?: () => void
  onCapture: (primaryBase64: string, extraFrames: string[]) => Promise<void> | void
  onCancel?: () => void
}

function readFileAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || ''))
    reader.onerror = () => reject(new Error('Unable to read selected image file.'))
    reader.readAsDataURL(file)
  })
}

export function FaceCameraCapture({
  busy = false,
  captureLabel = 'Capture & Analyze Face',
  multiFrameLiveness = false,
  scanStatus,
  onBeforeCapture,
  onCapture,
  onCancel,
}: FaceCameraCaptureProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const [cameraReady, setCameraReady] = useState(false)
  const [cameraError, setCameraError] = useState<string | null>(null)
  const [capturing, setCapturing] = useState(false)

  const stopStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop())
      streamRef.current = null
    }
    setCameraReady(false)
  }, [])

  const startCamera = useCallback(async () => {
    setCameraError(null)
    stopStream()
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError('Live camera preview is unavailable in this browser. Use "Take / Upload Photo" below.')
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: 'user',
          width: { ideal: 960 },
          height: { ideal: 720 },
        },
        audio: false,
      })
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play()
      }
      setCameraReady(true)
    } catch {
      setCameraError(
        'Camera permission denied or unavailable. Grant camera access or use "Take / Upload Photo" below.'
      )
    }
  }, [stopStream])

  useEffect(() => {
    void startCamera()
    return () => stopStream()
  }, [startCamera, stopStream])

  const grabFrameBase64 = (): string => {
    const video = videoRef.current
    if (!video || video.videoWidth === 0 || video.videoHeight === 0) {
      throw new Error('Camera feed is not ready yet.')
    }
    const maxDim = 960
    const scale = Math.min(1, maxDim / Math.max(video.videoWidth, video.videoHeight))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(video.videoWidth * scale)
    canvas.height = Math.round(video.videoHeight * scale)
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('Canvas 2D context unavailable.')
    // Un-mirror horizontal preview so server sees natural orientation
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
    return canvas.toDataURL('image/jpeg', 0.92)
  }

  const handleSnap = async () => {
    onBeforeCapture?.()
    setCapturing(true)
    setCameraError(null)
    try {
      const first = grabFrameBase64()
      const extras: string[] = []
      if (multiFrameLiveness) {
        await new Promise((r) => setTimeout(r, 260))
        extras.push(grabFrameBase64())
      }
      await onCapture(first, extras)
    } catch (err) {
      setCameraError(err instanceof Error ? err.message : 'Unable to capture face photo.')
    } finally {
      setCapturing(false)
    }
  }

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setCapturing(true)
    setCameraError(null)
    try {
      const dataUrl = await readFileAsDataUrl(file)
      await onCapture(dataUrl, [])
    } catch (err) {
      setCameraError(err instanceof Error ? err.message : 'Unable to process selected photo.')
    } finally {
      setCapturing(false)
    }
  }

  const isWorking = busy || capturing

  return (
    <div className="space-y-3">
      {cameraError && <StatusAlert tone="warning" message={cameraError} />}

      <div className="relative overflow-hidden rounded-2xl bg-slate-950 aspect-[4/3] flex items-center justify-center border border-slate-800">
        <video
          ref={videoRef}
          autoPlay
          playsInline
          muted
          className={`h-full w-full object-cover -scale-x-100 ${cameraReady ? 'opacity-100' : 'opacity-0'}`}
        />
        {!cameraReady && (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-slate-400 gap-2 p-4 text-center">
            <VideoOff className="h-8 w-8 text-slate-500" />
            <p className="text-xs">Camera preview inactive</p>
          </div>
        )}
        {cameraReady && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <div
              className={`h-40 w-32 sm:h-52 sm:w-40 rounded-full border-2 border-dashed shadow-[0_0_0_9999px_rgba(2,6,23,0.35)] transition-colors ${
                scanStatus?.state === 'verified'
                  ? 'border-emerald-400'
                  : scanStatus?.state === 'failed'
                    ? 'border-red-400'
                    : 'border-emerald-400/80'
              }`}
            />
          </div>
        )}
        {scanStatus && scanStatus.state !== 'idle' && (
          <div
            className={`absolute top-3 left-3 right-3 flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold backdrop-blur-md shadow-lg ${
              scanStatus.state === 'verified'
                ? 'bg-emerald-600/90 text-white'
                : scanStatus.state === 'failed'
                  ? 'bg-red-600/90 text-white'
                  : 'bg-slate-900/85 text-indigo-100'
            }`}
          >
            {scanStatus.state === 'verified' && <CheckCircle2 className="h-4 w-4 shrink-0" />}
            {scanStatus.state === 'failed' && <XCircle className="h-4 w-4 shrink-0" />}
            {scanStatus.state === 'scanning' && <Loader2 className="h-4 w-4 shrink-0 animate-spin" />}
            <span className="truncate">{scanStatus.label}</span>
          </div>
        )}
      </div>

      <p className="text-[11px] text-slate-500 text-center">
        Look straight at the camera in clear light. Server analyzes 106 facial landmarks &amp; structural geometry across all skin tones.
      </p>

      <div className="flex flex-col sm:flex-row sm:items-center gap-2">
        <Button
          type="button"
          size="lg"
          loading={isWorking}
          disabled={!cameraReady}
          onClick={handleSnap}
          className="w-full sm:w-auto sm:flex-1"
        >
          <ScanFace className="h-4 w-4 shrink-0" />
          <span>{captureLabel}</span>
        </Button>

        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          capture="user"
          onChange={handleFileChange}
          className="hidden"
        />
        <div className="flex items-center gap-2 sm:shrink-0">
          <Button
            type="button"
            size="lg"
            variant="outline"
            disabled={isWorking}
            onClick={() => fileInputRef.current?.click()}
            title="Use device camera app or upload a photo"
            className="flex-1 sm:flex-initial"
          >
            <Upload className="h-4 w-4 shrink-0" />
            <span>Photo</span>
          </Button>

          <Button
            type="button"
            size="lg"
            variant="ghost"
            disabled={isWorking}
            onClick={() => void startCamera()}
            title="Restart camera"
            aria-label="Restart camera"
          >
            <RefreshCw className="h-4 w-4 shrink-0" />
          </Button>

          {onCancel && (
            <Button
              type="button"
              size="lg"
              variant="ghost"
              disabled={isWorking}
              onClick={onCancel}
            >
              Cancel
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
