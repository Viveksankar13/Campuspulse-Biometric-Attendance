import React, { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { LocateFixed, MapPin, Save } from 'lucide-react'
import { apiRequest, ApiError } from '@/api/client'
import { Button, Card, StatusAlert } from '@/components/common/ui'
import { AdminLayout } from '@/components/layout/AdminLayout'
import { getCurrentCampusPosition } from '@/utils/geo'
import type { CampusSettings } from '@/types/api'

export function AdminCampusSettingsPage() {
  const queryClient = useQueryClient()
  const [form, setForm] = useState({
    campus_name: 'JAIN University Head Office, Banashankari',
    latitude: 12.925002,
    longitude: 77.570149,
    permitted_radius: 150,
    max_gps_accuracy: 100,
    max_location_age_seconds: 120,
    require_biometric_on_attendance: true,
    require_gps_on_attendance: true,
    allow_check_out_outside_geofence: false,
    timezone: 'Asia/Kolkata',
  })
  const [busy, setBusy] = useState(false)
  const [feedback, setFeedback] = useState<{ tone: 'success' | 'danger'; msg: string } | null>(null)

  const settingsQuery = useQuery({
    queryKey: ['campus-settings'],
    queryFn: () => apiRequest<CampusSettings>('/admin/campus-settings'),
  })

  useEffect(() => {
    if (settingsQuery.data) {
      setForm({
        campus_name: settingsQuery.data.campus_name,
        latitude: settingsQuery.data.latitude,
        longitude: settingsQuery.data.longitude,
        permitted_radius: settingsQuery.data.permitted_radius,
        max_gps_accuracy: settingsQuery.data.max_gps_accuracy,
        max_location_age_seconds: settingsQuery.data.max_location_age_seconds,
        require_biometric_on_attendance: settingsQuery.data.require_biometric_on_attendance,
        require_gps_on_attendance: settingsQuery.data.require_gps_on_attendance ?? true,
        allow_check_out_outside_geofence: settingsQuery.data.allow_check_out_outside_geofence,
        timezone: settingsQuery.data.timezone,
      })
    }
  }, [settingsQuery.data])

  const handleUseCurrentLocation = async () => {
    setFeedback(null)
    try {
      const pos = await getCurrentCampusPosition()
      setForm((f) => ({
        ...f,
        latitude: Number(pos.latitude.toFixed(6)),
        longitude: Number(pos.longitude.toFixed(6)),
      }))
      setFeedback({
        tone: 'success',
        msg: `Captured current GPS coordinates (±${Math.round(pos.accuracy)}m accuracy). Click Save Settings to apply.`,
      })
    } catch (err) {
      setFeedback({
        tone: 'danger',
        msg: err instanceof Error ? err.message : 'Unable to capture GPS coordinates.',
      })
    }
  }

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setFeedback(null)
    try {
      await apiRequest('/admin/campus-settings', {
        method: 'PUT',
        body: JSON.stringify(form),
      })
      setFeedback({ tone: 'success', msg: 'Campus geofence and attendance rules saved.' })
      await queryClient.invalidateQueries({ queryKey: ['campus-settings'] })
    } catch (err) {
      setFeedback({
        tone: 'danger',
        msg: err instanceof ApiError ? err.message : 'Unable to save settings.',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <AdminLayout
      title="Campus Settings & Geofence"
      subtitle="Configure campus center coordinates, permitted radius, GPS accuracy & biometric policy"
    >
      <div className="max-w-3xl space-y-5">
        {feedback && <StatusAlert tone={feedback.tone} message={feedback.msg} />}

        <Card className="p-6">
          <form onSubmit={handleSave} className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
              <div className="flex items-center gap-2.5">
                <MapPin className="h-5 w-5 text-indigo-600" />
                <h2 className="text-base font-bold text-slate-900">Geofence Configuration</h2>
              </div>
              <Button type="button" size="sm" variant="outline" onClick={handleUseCurrentLocation}>
                <LocateFixed className="h-4 w-4" />
                Use My Current GPS
              </Button>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-600 mb-1">Campus Name</label>
                <input
                  type="text"
                  value={form.campus_name}
                  onChange={(e) => setForm({ ...form, campus_name: e.target.value })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Latitude</label>
                <input
                  type="number"
                  step="any"
                  value={form.latitude}
                  onChange={(e) => setForm({ ...form, latitude: Number(e.target.value) })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Longitude</label>
                <input
                  type="number"
                  step="any"
                  value={form.longitude}
                  onChange={(e) => setForm({ ...form, longitude: Number(e.target.value) })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Permitted Radius (metres)
                </label>
                <input
                  type="number"
                  min={10}
                  max={5000}
                  value={form.permitted_radius}
                  onChange={(e) => setForm({ ...form, permitted_radius: Number(e.target.value) })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Max Accepted GPS Accuracy (metres)
                </label>
                <input
                  type="number"
                  min={5}
                  max={1000}
                  value={form.max_gps_accuracy}
                  onChange={(e) => setForm({ ...form, max_gps_accuracy: Number(e.target.value) })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Max GPS Reading Age (seconds)
                </label>
                <input
                  type="number"
                  min={15}
                  max={600}
                  value={form.max_location_age_seconds}
                  onChange={(e) =>
                    setForm({ ...form, max_location_age_seconds: Number(e.target.value) })
                  }
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  College Timezone
                </label>
                <input
                  type="text"
                  value={form.timezone}
                  onChange={(e) => setForm({ ...form, timezone: e.target.value })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div className="space-y-3 border-t border-slate-100 pt-4 text-sm">
              <label className="flex items-center gap-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.require_biometric_on_attendance}
                  onChange={(e) =>
                    setForm({ ...form, require_biometric_on_attendance: e.target.checked })
                  }
                  className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
                <span className="font-medium text-slate-800">
                  Require live facial biometric verification on every Check-In and Check-Out
                </span>
              </label>

              <label className="flex items-center gap-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.require_gps_on_attendance}
                  onChange={(e) =>
                    setForm({ ...form, require_gps_on_attendance: e.target.checked })
                  }
                  className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
                <span className="font-medium text-slate-800">
                  Require GPS campus geofence verification on Check-In and Check-Out
                </span>
              </label>

              <label className="flex items-center gap-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.allow_check_out_outside_geofence}
                  onChange={(e) =>
                    setForm({ ...form, allow_check_out_outside_geofence: e.target.checked })
                  }
                  className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
                <span className="font-medium text-slate-800">
                  Allow students to check out outside campus geofence
                </span>
              </label>
            </div>

            <div className="flex justify-end">
              <Button type="submit" loading={busy}>
                <Save className="h-4 w-4" />
                Save Campus Settings
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </AdminLayout>
  )
}
