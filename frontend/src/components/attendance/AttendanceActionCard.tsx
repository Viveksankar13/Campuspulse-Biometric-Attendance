import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  CheckCircle2,
  Clock,
  Loader2,
  LogIn,
  LogOut,
  MapPin,
  ScanFace,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import { apiRequest, ApiError } from '@/api/client'
import {
  FaceCameraCapture,
  getFaceScanErrorLabel,
  type FaceScanStatus,
} from '@/components/biometric/FaceCameraCapture'
import { Badge, Button, Card, StatusAlert } from '@/components/common/ui'
import { getCurrentCampusPosition, haversineMeters, type CapturedGpsLocation } from '@/utils/geo'
import type { FaceAuthVerifyResponse, TodayAttendanceStatus } from '@/types/api'

function formatTime(iso: string | null, tz: string) {
  if (!iso) return '--:--'
  return new Date(iso).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: tz,
  })
}

export function AttendanceActionCard({
  statusData,
  studentUsn,
  selectedSessionId,
  onSelectSession,
}: {
  statusData: TodayAttendanceStatus
  studentUsn: string
  selectedSessionId?: string
  onSelectSession?: (sessionId: string) => void
}) {
  const storageKey = `biometric-accuracy:${studentUsn}:${statusData.today_date}:${statusData.active_session?.id ?? 'default'}`

  const loadSavedScanStatus = (): FaceScanStatus => {
    try {
      const raw = typeof window !== 'undefined' ? window.sessionStorage.getItem(storageKey) : null
      if (raw) {
        const parsed = JSON.parse(raw) as FaceScanStatus
        if (parsed?.state === 'verified' && parsed.label) return parsed
      }
    } catch {
      // Ignore storage errors
    }
    return { state: 'idle', label: 'Pending biometric scan' }
  }

  const queryClient = useQueryClient()
  const pendingGpsRef = useRef<Promise<CapturedGpsLocation> | null>(null)
  const [busyStep, setBusyStep] = useState<string | null>(null)
  const [pendingFaceAction, setPendingFaceAction] = useState<'check-in' | 'check-out' | null>(null)
  const [faceScanStatus, setFaceScanStatus] = useState<FaceScanStatus>(loadSavedScanStatus)

  useEffect(() => {
    setFaceScanStatus(loadSavedScanStatus())
    setPendingFaceAction(null)
    setVerifiedStepUp(null)
    setFeedback(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storageKey])
  const [verifiedStepUp, setVerifiedStepUp] = useState<{
    token: string
    similarity: number
    quality: number
    mode: 'check-in' | 'check-out'
  } | null>(null)
  const [gpsPreview, setGpsPreview] = useState<{
    location: CapturedGpsLocation
    distance: number
    inside: boolean
  } | null>(null)
  const [feedback, setFeedback] = useState<{ tone: 'success' | 'danger' | 'info'; message: string } | null>(null)

  const requireGps = statusData.require_gps_on_attendance ?? true

  const startSafeGpsPromise = (): Promise<CapturedGpsLocation> | null => {
    if (!requireGps) return null
    const p = getCurrentCampusPosition()
    // Prevent unhandled rejection if biometric verification throws before awaiting GPS.
    p.catch(() => undefined)
    return p
  }

  const completeAttendanceWithToken = async (
    mode: 'check-in' | 'check-out',
    stepUpToken?: string,
    gpsPromise?: Promise<CapturedGpsLocation> | null,
    matchAccuracyPct?: number
  ) => {
    let loc: CapturedGpsLocation | null = null
    if (requireGps) {
      setBusyStep('Acquiring campus GPS location...')
      loc = await (gpsPromise ?? getCurrentCampusPosition())
      const dist = haversineMeters(
        loc.latitude,
        loc.longitude,
        statusData.campus_latitude,
        statusData.campus_longitude
      )
      setGpsPreview({
        location: loc,
        distance: Math.round(dist),
        inside:
          dist <= statusData.permitted_radius_meters &&
          loc.accuracy <= statusData.max_gps_accuracy_meters,
      })
    }

    setBusyStep(mode === 'check-in' ? 'Recording check-in...' : 'Recording check-out...')
    const result = await apiRequest<{ message: string }>(
      mode === 'check-in' ? '/attendance/check-in' : '/attendance/check-out',
      {
        method: 'POST',
        body: JSON.stringify({
          location: loc,
          attendance_session_id: statusData.active_session?.id,
          step_up_token: stepUpToken,
        }),
      }
    )

    const accuracySuffix =
      typeof matchAccuracyPct === 'number' ? ` · Biometric accuracy ${matchAccuracyPct}%` : ''
    setFeedback({ tone: 'success', message: `${result.message}${accuracySuffix}` })
    setVerifiedStepUp(null)
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['attendance-today'] }),
      queryClient.invalidateQueries({ queryKey: ['student-summary'] }),
      queryClient.invalidateQueries({ queryKey: ['student-history'] }),
    ])
  }

  const handleFaceStepUpCapture = async (primaryBase64: string, extraFrames: string[]) => {
    if (!pendingFaceAction) return
    const mode = pendingFaceAction
    const gpsPromise = pendingGpsRef.current ?? startSafeGpsPromise()
    pendingGpsRef.current = null
    setFeedback(null)
    setFaceScanStatus({ state: 'scanning', label: 'Analyzing facial features...' })
    let faceVerifiedOk = false
    try {
      setBusyStep('Analyzing facial features...')
      const verified = await apiRequest<FaceAuthVerifyResponse>('/face-biometrics/auth/verify', {
        method: 'POST',
        body: JSON.stringify({
          usn: studentUsn,
          image: primaryBase64,
          frames: extraFrames,
          purpose: 'step_up',
        }),
      })
      faceVerifiedOk = true
      const token = verified.step_up_token ?? ''
      const matchPct = Math.round(verified.similarity_score * 100)
      const qualityPct = Math.round(verified.quality_score)
      const verifiedStatus: FaceScanStatus = {
        state: 'verified',
        label: `Face Verified (${matchPct}% match · Quality ${qualityPct}/100)`,
      }
      setVerifiedStepUp({
        token,
        similarity: verified.similarity_score,
        quality: verified.quality_score,
        mode,
      })
      setFaceScanStatus(verifiedStatus)
      try {
        window.sessionStorage.setItem(storageKey, JSON.stringify(verifiedStatus))
      } catch {
        // Ignore storage errors
      }
      setPendingFaceAction(null)
      await completeAttendanceWithToken(mode, token || undefined, gpsPromise, matchPct)
    } catch (err) {
      if (!faceVerifiedOk) {
        setFaceScanStatus({ state: 'failed', label: getFaceScanErrorLabel(err) })
      }
      setFeedback({
        tone: 'danger',
        message:
          err instanceof ApiError || err instanceof Error
            ? err.message
            : 'Unable to complete verification.',
      })
    } finally {
      setBusyStep(null)
    }
  }

  const handleRetryGpsWithVerifiedFace = async () => {
    if (!verifiedStepUp) return
    setFeedback(null)
    try {
      await completeAttendanceWithToken(
        verifiedStepUp.mode,
        verifiedStepUp.token,
        null,
        Math.round(verifiedStepUp.similarity * 100)
      )
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof ApiError || err instanceof Error
            ? err.message
            : 'Unable to acquire GPS or record attendance.',
      })
    } finally {
      setBusyStep(null)
    }
  }

  const handleAttendanceAction = async (mode: 'check-in' | 'check-out') => {
    setFeedback(null)
    if (statusData.require_biometric_on_attendance) {
      setFaceScanStatus({ state: 'idle', label: 'Pending biometric scan' })
      setPendingFaceAction(mode)
      return
    }
    try {
      await completeAttendanceWithToken(mode)
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof ApiError || err instanceof Error ? err.message : 'Unable to record attendance.',
      })
    } finally {
      setBusyStep(null)
    }
  }

  const { state, record, active_session } = statusData

  return (
    <Card className="overflow-hidden border-0 shadow-lg">
      <div className="bg-gradient-to-br from-slate-900 via-slate-900 to-indigo-900 p-5 text-white">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-indigo-300">
              {active_session ? active_session.name : 'Attendance Status'}
            </p>
            <h2 className="mt-1 text-xl font-bold tracking-tight">
              {state === 'NOT_CHECKED_IN' && 'Not Checked In'}
              {state === 'CHECKED_IN' && 'Checked In'}
              {state === 'COMPLETED' && 'Attendance Completed'}
              {state === 'NO_ACTIVE_SESSION' && 'No Active Session'}
            </h2>
          </div>
          {state === 'NOT_CHECKED_IN' && <Badge tone="warning">Pending</Badge>}
          {state === 'CHECKED_IN' && <Badge tone="indigo">Active</Badge>}
          {state === 'COMPLETED' && <Badge tone="success">Completed</Badge>}
          {state === 'NO_ACTIVE_SESSION' && <Badge tone="neutral">Off-Schedule</Badge>}
        </div>

        {active_session && (
          <p className="mt-2 text-xs text-slate-300 flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5 text-indigo-300" />
            <span>
              Check-in: {active_session.check_in_open_time.slice(0, 5)} –{' '}
              {active_session.check_in_close_time.slice(0, 5)} · Late after{' '}
              {active_session.late_threshold.slice(0, 5)}
            </span>
          </p>
        )}
      </div>

      <div className="p-5 space-y-4">
        {record && (
          <div className="grid grid-cols-3 gap-2.5 rounded-xl bg-slate-50 p-3 text-center border border-slate-100">
            <div>
              <p className="text-[11px] font-medium text-slate-500">Check In</p>
              <p className="mt-0.5 text-sm font-bold text-slate-900">
                {formatTime(record.check_in_at, statusData.timezone)}
              </p>
            </div>
            <div>
              <p className="text-[11px] font-medium text-slate-500">Check Out</p>
              <p className="mt-0.5 text-sm font-bold text-slate-900">
                {formatTime(record.check_out_at, statusData.timezone)}
              </p>
            </div>
            <div>
              <p className="text-[11px] font-medium text-slate-500">Duration</p>
              <p className="mt-0.5 text-sm font-bold text-slate-900">
                {record.duration_minutes != null ? `${record.duration_minutes}m` : '--'}
              </p>
            </div>
          </div>
        )}

        <div className="space-y-2 rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5 text-xs text-slate-600">
          {statusData.available_sessions && statusData.available_sessions.length > 0 && onSelectSession && (
            <div className="pb-2 border-b border-slate-200/70">
              <label
                htmlFor="student-session-select"
                className="block text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1"
              >
                Attendance Session ({statusData.available_sessions.length} available)
              </label>
              <select
                id="student-session-select"
                value={selectedSessionId || statusData.active_session?.id || ''}
                disabled={busyStep !== null}
                onChange={(e) => onSelectSession(e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs font-semibold text-slate-800 focus:border-indigo-500 focus:outline-none"
              >
                {statusData.available_sessions.map((sess) => (
                  <option key={sess.id} value={sess.id}>
                    {sess.name} ({sess.check_in_open_time.slice(0, 5)} – {sess.end_time.slice(0, 5)})
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 font-medium text-slate-800">
              <MapPin className="h-4 w-4 text-indigo-600" />
              {requireGps
                ? `${statusData.campus_name} (within ${Math.round(statusData.permitted_radius_meters)}m)`
                : statusData.campus_name}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2 text-slate-600">
            <span className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0" />
              <span>
                {statusData.require_biometric_on_attendance
                  ? requireGps
                    ? 'Requires facial biometric verification + live campus GPS'
                    : 'Requires facial biometric verification'
                  : requireGps
                    ? 'Requires live campus GPS verification'
                    : 'Ready for session check-in'}
              </span>
            </span>
          </div>
          {gpsPreview && (
            <p className={gpsPreview.inside ? 'text-emerald-700 font-semibold' : 'text-red-600 font-semibold'}>
              Current GPS: {gpsPreview.distance}m from campus (±{Math.round(gpsPreview.location.accuracy)}m accuracy) —{' '}
              {gpsPreview.inside ? 'Inside Campus Boundary' : 'Outside Permitted Zone'}
            </p>
          )}
          {statusData.require_biometric_on_attendance &&
            (state === 'NOT_CHECKED_IN' ||
              state === 'CHECKED_IN' ||
              faceScanStatus.state === 'verified') && (
              <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-200/70">
                <span className="flex items-center gap-1.5 font-medium">
                  {faceScanStatus.state === 'verified' ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                  ) : faceScanStatus.state === 'failed' ? (
                    <XCircle className="h-4 w-4 text-red-600 shrink-0" />
                  ) : faceScanStatus.state === 'scanning' ? (
                    <Loader2 className="h-4 w-4 text-indigo-600 shrink-0 animate-spin" />
                  ) : state === 'CHECKED_IN' ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                  ) : (
                    <ScanFace className="h-4 w-4 text-indigo-500 shrink-0" />
                  )}
                  <span
                    className={
                      faceScanStatus.state === 'verified' ||
                      (state === 'CHECKED_IN' && faceScanStatus.state === 'idle')
                        ? 'text-emerald-700 font-semibold'
                        : faceScanStatus.state === 'failed'
                          ? 'text-red-600 font-semibold'
                          : 'text-slate-600'
                    }
                  >
                    {state === 'CHECKED_IN' && faceScanStatus.state === 'idle'
                      ? 'Check-In Biometric Verified'
                      : faceScanStatus.label}
                  </span>
                </span>
                {(faceScanStatus.state === 'verified' ||
                  (state === 'CHECKED_IN' && faceScanStatus.state === 'idle')) && (
                  <Badge tone="success">Verified</Badge>
                )}
                {faceScanStatus.state === 'failed' && <Badge tone="danger">Not Verified</Badge>}
                {faceScanStatus.state === 'scanning' && <Badge tone="indigo">Scanning</Badge>}
              </div>
            )}
        </div>

        {feedback && <StatusAlert tone={feedback.tone} message={feedback.message} />}

        {verifiedStepUp && !pendingFaceAction && (state === 'NOT_CHECKED_IN' || state === 'CHECKED_IN') && (
          <div className="flex flex-wrap gap-2">
            <Button
              size="lg"
              variant="primary"
              loading={busyStep !== null}
              onClick={handleRetryGpsWithVerifiedFace}
              className="flex-1"
            >
              <CheckCircle2 className="h-5 w-5" />
              <span>
                {busyStep ||
                  (requireGps
                    ? `Retry GPS & Complete ${verifiedStepUp.mode === 'check-in' ? 'Check-In' : 'Check-Out'}`
                    : `Complete ${verifiedStepUp.mode === 'check-in' ? 'Check-In' : 'Check-Out'}`)}
              </span>
            </Button>
            <Button
              size="lg"
              variant="outline"
              disabled={busyStep !== null}
              onClick={() => {
                setVerifiedStepUp(null)
                setFaceScanStatus({ state: 'idle', label: 'Pending biometric scan' })
                setPendingFaceAction(verifiedStepUp.mode)
              }}
            >
              Re-scan
            </Button>
          </div>
        )}

        {pendingFaceAction && (
          <div className="rounded-2xl border border-indigo-200 bg-indigo-50/40 p-3 space-y-2">
            <p className="text-xs font-semibold text-indigo-900">
              Live Face Verification for {pendingFaceAction === 'check-in' ? 'Check-In' : 'Check-Out'}
            </p>
            <FaceCameraCapture
              busy={busyStep !== null}
              multiFrameLiveness
              scanStatus={faceScanStatus}
              captureLabel={`Verify Face & ${pendingFaceAction === 'check-in' ? 'Check In' : 'Check Out'}`}
              onBeforeCapture={() => {
                pendingGpsRef.current = startSafeGpsPromise()
              }}
              onCapture={handleFaceStepUpCapture}
              onCancel={() => {
                pendingGpsRef.current = null
                setPendingFaceAction(null)
              }}
            />
          </div>
        )}

        {state === 'NOT_CHECKED_IN' && !pendingFaceAction && !verifiedStepUp && (
          <Button
            size="lg"
            variant="primary"
            loading={busyStep !== null}
            onClick={() => handleAttendanceAction('check-in')}
            className="w-full"
          >
            {statusData.require_biometric_on_attendance ? (
              <ScanFace className="h-5 w-5 shrink-0" />
            ) : (
              <LogIn className="h-5 w-5 shrink-0" />
            )}
            <span>
              {busyStep ||
                (statusData.require_biometric_on_attendance
                  ? requireGps
                    ? 'Check In with Face Camera & GPS'
                    : 'Check In with Face Camera'
                  : requireGps
                    ? 'Check In with GPS'
                    : 'Check In Now')}
            </span>
          </Button>
        )}

        {state === 'CHECKED_IN' && !pendingFaceAction && !verifiedStepUp && (
          <Button
            size="lg"
            variant="secondary"
            loading={busyStep !== null}
            onClick={() => handleAttendanceAction('check-out')}
            className="w-full"
          >
            {statusData.require_biometric_on_attendance ? (
              <ScanFace className="h-5 w-5 shrink-0" />
            ) : (
              <LogOut className="h-5 w-5 shrink-0" />
            )}
            <span>{busyStep || 'Check Out Now'}</span>
          </Button>
        )}

        {state === 'COMPLETED' && (
          <div className="flex items-center justify-center gap-2 rounded-xl bg-emerald-50 border border-emerald-200 py-3 text-sm font-semibold text-emerald-800">
            <CheckCircle2 className="h-5 w-5 text-emerald-600" />
            <span>Today&apos;s attendance is recorded and complete</span>
          </div>
        )}

        {state === 'NO_ACTIVE_SESSION' && (
          <StatusAlert
            tone="info"
            message="No attendance session is scheduled for your department/semester right now."
          />
        )}
      </div>
    </Card>
  )
}
