import React, { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, KeyRound, ShieldCheck } from 'lucide-react'
import { apiRequest, ApiError } from '@/api/client'
import { useAuth } from '@/contexts/AuthContext'
import {
  FaceCameraCapture,
  getFaceScanErrorLabel,
  type FaceScanStatus,
} from '@/components/biometric/FaceCameraCapture'
import { Badge, Button, Card, StatusAlert } from '@/components/common/ui'
import type { FaceBiometricProfile, UserProfile, VerifyUsnResponse } from '@/types/api'

export function EnrollmentPage() {
  const [step, setStep] = useState<'verify' | 'biometric' | 'done'>('verify')
  const [usn, setUsn] = useState('')
  const [enrollmentCode, setEnrollmentCode] = useState('')
  const [deviceLabel, setDeviceLabel] = useState('Front Camera Face Biometric')
  const [verifiedInfo, setVerifiedInfo] = useState<VerifyUsnResponse | null>(null)
  const [enrolledFaceProfile, setEnrolledFaceProfile] = useState<FaceBiometricProfile | null>(null)
  const [faceScanStatus, setFaceScanStatus] = useState<FaceScanStatus>({
    state: 'idle',
    label: 'Ready to scan',
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { setAuthenticatedUser } = useAuth()
  const navigate = useNavigate()

  const handleVerifyUsn = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      const data = await apiRequest<VerifyUsnResponse>('/enrollment/verify-usn', {
        method: 'POST',
        body: JSON.stringify({
          usn: usn.replace(/\s+/g, '').toUpperCase(),
          enrollment_code: enrollmentCode.trim().toUpperCase(),
        }),
      })
      setVerifiedInfo(data)
      setStep('biometric')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to verify enrollment.')
    } finally {
      setLoading(false)
    }
  }

  const handleRegisterFace = async (imageBase64: string) => {
    setError(null)
    setLoading(true)
    setFaceScanStatus({ state: 'scanning', label: 'Analyzing 106 facial landmarks...' })
    try {
      const profile = await apiRequest<FaceBiometricProfile>('/face-biometrics/enroll', {
        method: 'POST',
        headers: { 'X-Auth-Mode': 'enrollment' },
        body: JSON.stringify({
          image: imageBase64,
          device_label: deviceLabel || 'Camera Facial Biometric',
        }),
      })
      setEnrolledFaceProfile(profile)
      setFaceScanStatus({
        state: 'verified',
        label: `Face Verified (Quality ${Math.round(profile.quality_score)}/100)`,
      })

      const completed = await apiRequest<{
        enrolled: boolean
        user: UserProfile
        csrf_token: string
      }>('/enrollment/complete', {
        method: 'POST',
      })

      setAuthenticatedUser(completed.user, completed.csrf_token)
      setStep('done')
    } catch (err) {
      setFaceScanStatus({ state: 'failed', label: getFaceScanErrorLabel(err) })
      setError(err instanceof ApiError ? err.message : 'Unable to register facial biometric.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-dvh bg-gradient-to-b from-slate-900 via-slate-900 to-indigo-950 px-4 py-8 flex items-center justify-center safe-top safe-bottom">
      <div className="w-full max-w-md">
        <Link
          to="/login"
          className="mb-4 inline-flex items-center gap-1.5 text-xs font-semibold text-slate-300 hover:text-white"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Student Sign In
        </Link>

        <Card className="p-4 sm:p-6 shadow-2xl">
          <div className="mb-5 flex items-center justify-between gap-2">
            <div>
              <h1 className="text-lg font-bold text-slate-900">Student Enrollment</h1>
              <p className="text-xs text-slate-500">
                Activate your USN and register your facial biometric profile
              </p>
            </div>
            <Badge tone="indigo">
              Step {step === 'verify' ? '1 of 2' : step === 'biometric' ? '2 of 2' : 'Done'}
            </Badge>
          </div>

          {error && (
            <div className="mb-4">
              <StatusAlert tone="danger" message={error} />
            </div>
          )}

          {step === 'verify' && (
            <form onSubmit={handleVerifyUsn} className="space-y-4">
              <StatusAlert
                tone="info"
                message="Enter your University Seat Number (USN) and the one-time enrollment code issued by your college administrator."
              />

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-600 mb-1">
                  University Seat Number (USN)
                </label>
                <input
                  type="text"
                  value={usn}
                  onChange={(e) => setUsn(e.target.value.toUpperCase())}
                  placeholder="e.g. 1MS22CS001"
                  required
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm font-semibold text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-600 mb-1">
                  One-Time Enrollment Code
                </label>
                <input
                  type="text"
                  value={enrollmentCode}
                  onChange={(e) => setEnrollmentCode(e.target.value.toUpperCase())}
                  placeholder="8-character code (e.g. AB34CD78)"
                  required
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm font-mono font-semibold tracking-widest text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
              </div>

              <Button type="submit" size="lg" loading={loading} className="w-full">
                <KeyRound className="h-4 w-4" />
                Verify USN & Continue
              </Button>
            </form>
          )}

          {step === 'biometric' && verifiedInfo && (
            <div className="space-y-4">
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4">
                <p className="text-sm font-bold text-emerald-900">
                  Welcome, {verifiedInfo.student_first_name} ({verifiedInfo.usn})
                </p>
                <p className="text-xs text-emerald-700 mt-1">
                  {verifiedInfo.department_name} · Semester {verifiedInfo.semester} · Section{' '}
                  {verifiedInfo.section}
                </p>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-600 mb-1">
                  Device Label
                </label>
                <input
                  type="text"
                  value={deviceLabel}
                  onChange={(e) => setDeviceLabel(e.target.value)}
                  placeholder="e.g. Aarav iPhone 15"
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
              </div>

              <div className="space-y-3">
                <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 text-xs text-slate-600 flex items-start gap-2.5">
                  <ShieldCheck className="h-4 w-4 text-indigo-600 shrink-0 mt-0.5" />
                  <span>
                    Your reference face photo is stored securely on the college server and analyzed using 106 anatomical facial landmarks &amp; a 512-d ArcFace feature vector calibrated for all skin tones.
                  </span>
                </div>

                <FaceCameraCapture
                  busy={loading}
                  scanStatus={faceScanStatus}
                  captureLabel="Capture & Register Face Biometric"
                  onCapture={(img) => handleRegisterFace(img)}
                />
              </div>
            </div>
          )}

          {step === 'done' && (
            <div className="py-4 text-center space-y-4">
              <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-100 text-emerald-600">
                <CheckCircle2 className="h-8 w-8" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-slate-900">Biometric Setup Complete</h2>
                <p className="text-xs text-slate-500 mt-1">
                  {enrolledFaceProfile
                    ? `Facial image stored & analyzed (Quality ${enrolledFaceProfile.quality_score.toFixed(0)}/100, ${String(enrolledFaceProfile.facial_features.landmark_points_count ?? 106)} landmarks).`
                    : 'Your facial biometric profile is bound to your USN and your student session is now active.'}
                </p>
              </div>
              <Button size="lg" className="w-full" onClick={() => navigate('/student/dashboard')}>
                Go to Attendance Dashboard
              </Button>
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}
