import React, { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, ScanFace, ShieldCheck, Smartphone, UserPlus } from 'lucide-react'
import { apiRequest, ApiError } from '@/api/client'
import { useAuth } from '@/contexts/AuthContext'
import {
  FaceCameraCapture,
  getFaceScanErrorLabel,
  type FaceScanStatus,
} from '@/components/biometric/FaceCameraCapture'
import { Button, Card, StatusAlert } from '@/components/common/ui'
import type { FaceAuthVerifyResponse } from '@/types/api'

export function StudentLoginPage() {
  const [usn, setUsn] = useState('')
  const [showFaceCamera, setShowFaceCamera] = useState(false)
  const [scanStatus, setScanStatus] = useState<FaceScanStatus>({
    state: 'idle',
    label: 'Ready to scan',
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { setAuthenticatedUser } = useAuth()
  const navigate = useNavigate()

  const handleFaceLogin = async (primaryBase64: string, extraFrames: string[]) => {
    setError(null)
    const normalized = usn.replace(/\s+/g, '').toUpperCase()
    if (normalized.length < 5) {
      setError('Enter your valid University Seat Number (USN) before capturing your face.')
      return
    }
    setLoading(true)
    setScanStatus({ state: 'scanning', label: 'Analyzing 106 facial landmarks...' })
    try {
      const verified = await apiRequest<FaceAuthVerifyResponse>('/face-biometrics/auth/verify', {
        method: 'POST',
        body: JSON.stringify({
          usn: normalized,
          image: primaryBase64,
          frames: extraFrames,
          purpose: 'authentication',
        }),
      })
      setScanStatus({
        state: 'verified',
        label: `Verified (${Math.round(verified.similarity_score * 100)}% match)`,
      })
      if (verified.user && verified.csrf_token) {
        setAuthenticatedUser(verified.user, verified.csrf_token)
        navigate('/student/dashboard')
      }
    } catch (err) {
      setScanStatus({ state: 'failed', label: getFaceScanErrorLabel(err) })
      setError(err instanceof ApiError ? err.message : 'Face not recognised.')
    } finally {
      setLoading(false)
    }
  }

  const handleToggleCameraForm = (e: React.FormEvent) => {
    e.preventDefault()
    const normalized = usn.replace(/\s+/g, '').toUpperCase()
    if (normalized.length < 5) {
      setError('Enter your valid University Seat Number (USN).')
      return
    }
    setError(null)
    setShowFaceCamera((prev) => !prev)
  }

  return (
    <div className="min-h-dvh bg-gradient-to-b from-slate-900 via-slate-900 to-indigo-950 flex flex-col justify-between px-4 py-8 safe-top safe-bottom">
      <div className="mx-auto w-full max-w-md my-auto">
        <div className="mb-6 text-center text-white">
          <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-600 shadow-lg shadow-indigo-500/30">
            <ScanFace className="h-8 w-8 text-white" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight">CampusPulse</h1>
          <p className="mt-1 text-sm text-slate-300">
            Facial Biometric Attendance System
          </p>
        </div>

        <Card className="p-4 sm:p-6 shadow-2xl border-slate-800/10">
          <div className="mb-5">
            <h2 className="text-lg font-bold text-slate-900">Student Sign In</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Authenticate using server-side facial feature analysis.
            </p>
          </div>

          {error && (
            <div className="mb-4">
              <StatusAlert tone="danger" message={error} />
            </div>
          )}

          <form onSubmit={handleToggleCameraForm} className="space-y-4">
            <div>
              <label
                htmlFor="student-usn"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-600 mb-1.5"
              >
                University Seat Number (USN)
              </label>
              <input
                id="student-usn"
                type="text"
                autoComplete="username"
                autoCapitalize="characters"
                placeholder="e.g. 1MS22CS001"
                value={usn}
                onChange={(e) => setUsn(e.target.value.toUpperCase())}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-base font-semibold tracking-wide text-slate-900 placeholder:font-normal placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                required
              />
            </div>

            <div className="space-y-2.5">
              <Button
                type="submit"
                size="lg"
                variant="primary"
                loading={loading}
                className="w-full"
              >
                <ScanFace className="h-5 w-5 shrink-0" />
                <span>{showFaceCamera ? 'Hide Face Camera' : 'Sign In with Face Biometric Camera'}</span>
              </Button>

              {showFaceCamera && (
                <div className="rounded-2xl border border-slate-200 bg-slate-50 p-3">
                  <FaceCameraCapture
                    busy={loading}
                    multiFrameLiveness
                    scanStatus={scanStatus}
                    captureLabel="Verify Face & Sign In"
                    onCapture={handleFaceLogin}
                    onCancel={() => {
                      setScanStatus({ state: 'idle', label: 'Ready to scan' })
                      setShowFaceCamera(false)
                    }}
                  />
                </div>
              )}
            </div>
          </form>

          <div className="mt-6 border-t border-slate-100 pt-5 space-y-3">
            <Link
              to="/enroll"
              className="flex items-center justify-between rounded-xl border border-indigo-100 bg-indigo-50/70 px-4 py-3 text-sm font-semibold text-indigo-700 hover:bg-indigo-100/70 transition"
            >
              <span className="flex items-center gap-2.5">
                <UserPlus className="h-4 w-4" />
                First-time Student? Activate &amp; Register Biometric
              </span>
              <ArrowRight className="h-4 w-4" />
            </Link>

            <div className="flex items-center justify-between text-xs text-slate-500 pt-1">
              <span className="flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                ArcFace 106-landmark verification
              </span>
              <Link to="/admin/login" className="font-semibold text-slate-700 hover:text-indigo-600">
                Admin Portal →
              </Link>
            </div>
          </div>
        </Card>

        <div className="mt-5 flex items-center justify-center gap-2 text-xs text-slate-400">
          <Smartphone className="h-3.5 w-3.5" />
          <span>On iPhone Safari, tap Share → Add to Home Screen for app mode</span>
        </div>
      </div>
    </div>
  )
}
