import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Camera, Plus, ShieldAlert, Trash2 } from 'lucide-react'
import { apiRequest, ApiError } from '@/api/client'
import {
  FaceCameraCapture,
  getFaceScanErrorLabel,
  type FaceScanStatus,
} from '@/components/biometric/FaceCameraCapture'
import { Badge, Button, Card, EmptyState, StatusAlert } from '@/components/common/ui'
import { StudentLayout } from '@/components/layout/StudentLayout'
import type { FaceBiometricProfile } from '@/types/api'

export function StudentSecurityPage() {
  const queryClient = useQueryClient()
  const [faceLabel, setFaceLabel] = useState('')
  const [showFaceCapture, setShowFaceCapture] = useState(false)
  const [faceScanStatus, setFaceScanStatus] = useState<FaceScanStatus>({
    state: 'idle',
    label: 'Ready to scan',
  })
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ tone: 'success' | 'danger'; text: string } | null>(null)

  const faceProfilesQuery = useQuery({
    queryKey: ['my-face-profiles'],
    queryFn: () => apiRequest<FaceBiometricProfile[]>('/face-biometrics/profiles'),
  })

  const handleEnrollFace = async (imageBase64: string) => {
    setMessage(null)
    setBusy(true)
    setFaceScanStatus({ state: 'scanning', label: 'Analyzing 106 facial landmarks...' })
    try {
      const profile = await apiRequest<FaceBiometricProfile>('/face-biometrics/enroll', {
        method: 'POST',
        body: JSON.stringify({
          image: imageBase64,
          device_label: faceLabel || 'Student Camera Profile',
        }),
      })
      setFaceScanStatus({
        state: 'verified',
        label: `Face Verified (Quality ${Math.round(profile.quality_score)}/100)`,
      })
      setFaceLabel('')
      setShowFaceCapture(false)
      setMessage({
        tone: 'success',
        text: `Facial biometric stored & analyzed (Quality ${profile.quality_score.toFixed(0)}/100).`,
      })
      await queryClient.invalidateQueries({ queryKey: ['my-face-profiles'] })
    } catch (err) {
      setFaceScanStatus({ state: 'failed', label: getFaceScanErrorLabel(err) })
      setMessage({
        tone: 'danger',
        text: err instanceof ApiError ? err.message : 'Unable to register face photo.',
      })
    } finally {
      setBusy(false)
    }
  }

  const handleRevokeFace = async (profileId: string) => {
    setMessage(null)
    setBusy(true)
    try {
      await apiRequest(`/face-biometrics/profiles/${profileId}`, {
        method: 'DELETE',
      })
      setMessage({ tone: 'success', text: 'Face biometric profile revoked.' })
      await queryClient.invalidateQueries({ queryKey: ['my-face-profiles'] })
    } catch (err) {
      setMessage({
        tone: 'danger',
        text: err instanceof ApiError ? err.message : 'Unable to revoke face biometric.',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <StudentLayout>
      <div className="space-y-5">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Biometric Security</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Manage facial biometric profiles bound to your USN
          </p>
        </div>

        {message && <StatusAlert tone={message.tone} message={message.text} />}

        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Camera className="h-4 w-4 text-indigo-600" />
              Facial Biometric Profiles (Server Analysis)
            </h2>
            <Button
              size="sm"
              variant={showFaceCapture ? 'outline' : 'primary'}
              onClick={() => setShowFaceCapture((v) => !v)}
            >
              <Plus className="h-3.5 w-3.5" />
              {showFaceCapture ? 'Close Camera' : 'Add Face Photo'}
            </Button>
          </div>

          {showFaceCapture && (
            <div className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50 p-3.5">
              <input
                type="text"
                value={faceLabel}
                onChange={(e) => setFaceLabel(e.target.value)}
                placeholder="Label (e.g. Indoor Lighting / Glasses)"
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
              />
              <FaceCameraCapture
                busy={busy}
                scanStatus={faceScanStatus}
                captureLabel="Analyze & Save Face Photo"
                onCapture={(img) => handleEnrollFace(img)}
                onCancel={() => {
                  setFaceScanStatus({ state: 'idle', label: 'Ready to scan' })
                  setShowFaceCapture(false)
                }}
              />
            </div>
          )}

          {faceProfilesQuery.data && faceProfilesQuery.data.length > 0 ? (
            <div className="space-y-3">
              {faceProfilesQuery.data.map((fp) => (
                <div
                  key={fp.id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 p-3.5"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <img
                      src={fp.image_url}
                      alt={fp.device_label || 'Face biometric'}
                      className="h-14 w-14 rounded-xl object-cover border border-slate-200 shrink-0"
                    />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <p className="text-sm font-semibold text-slate-900 truncate">
                          {fp.device_label || 'Camera Facial Biometric'}
                        </p>
                        {fp.revoked_at ? (
                          <Badge tone="danger">Revoked</Badge>
                        ) : (
                          <Badge tone="success">Quality {fp.quality_score.toFixed(0)}/100</Badge>
                        )}
                      </div>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        {String(fp.facial_features.landmark_points_count ?? 106)} landmarks · Symmetry{' '}
                        {typeof fp.facial_features.facial_contour_symmetry === 'number'
                          ? `${(fp.facial_features.facial_contour_symmetry * 100).toFixed(0)}%`
                          : 'Verified'}{' '}
                        · {fp.last_used_at ? `Last used ${new Date(fp.last_used_at).toLocaleString()}` : 'Never used'}
                      </p>
                    </div>
                  </div>
                  {!fp.revoked_at && (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busy}
                      onClick={() => handleRevokeFace(fp.id)}
                      title="Revoke face biometric"
                    >
                      <Trash2 className="h-3.5 w-3.5 text-red-600" />
                    </Button>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No facial biometric photo stored"
              description="Add a face photo so you can sign in and mark attendance via facial analysis."
            />
          )}

          <div className="mt-4 rounded-xl bg-amber-50 border border-amber-200 p-3 text-xs text-amber-900 flex items-start gap-2">
            <ShieldAlert className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
            <span>
              Need to replace your only active facial profile? Register a new face photo first, or
              contact your college administrator to reset your biometric enrollment.
            </span>
          </div>
        </Card>
      </div>
    </StudentLayout>
  )
}
