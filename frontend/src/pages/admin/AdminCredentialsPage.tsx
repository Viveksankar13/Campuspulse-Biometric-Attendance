import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Camera, Search, ShieldOff } from 'lucide-react'
import { apiRequest } from '@/api/client'
import { Badge, Button, Card, EmptyState } from '@/components/common/ui'
import { AdminLayout } from '@/components/layout/AdminLayout'
import type { AdminFaceProfileItem } from '@/types/api'

export function AdminCredentialsPage() {
  const queryClient = useQueryClient()
  const [usnFilter, setUsnFilter] = useState('')

  const faceProfilesQuery = useQuery({
    queryKey: ['admin-face-biometrics', usnFilter],
    queryFn: () =>
      apiRequest<AdminFaceProfileItem[]>(
        `/admin/face-biometrics${usnFilter.trim() ? `?usn=${encodeURIComponent(usnFilter.trim())}` : ''}`
      ),
  })

  const handleRevokeFace = async (id: string) => {
    await apiRequest(`/admin/face-biometrics/${id}?reason=Revoked%20by%20administrator`, {
      method: 'DELETE',
    })
    await queryClient.invalidateQueries({ queryKey: ['admin-face-biometrics'] })
  }

  return (
    <AdminLayout
      title="Facial Biometrics"
      subtitle="Inspect stored student facial biometric photos and 106-landmark feature analysis"
    >
      <div className="space-y-5">
        <Card className="p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="relative w-full max-w-sm">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search by USN..."
              value={usnFilter}
              onChange={(e) => setUsnFilter(e.target.value.toUpperCase())}
              className="w-full rounded-xl border border-slate-200 pl-9 pr-3 py-2 text-sm"
            />
          </div>
          <div className="inline-flex items-center gap-1.5 rounded-xl bg-slate-100 px-3 py-2 text-xs font-semibold text-indigo-700">
            <Camera className="h-3.5 w-3.5" />
            Face Biometrics ({faceProfilesQuery.data?.length ?? 0})
          </div>
        </Card>

        <Card className="overflow-hidden">
          {faceProfilesQuery.data && faceProfilesQuery.data.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-200">
                    <tr>
                      <th className="px-4 py-3">Photo</th>
                      <th className="px-4 py-3">USN</th>
                      <th className="px-4 py-3">Student</th>
                      <th className="px-4 py-3">Facial Analysis</th>
                      <th className="px-4 py-3">Last Used</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {faceProfilesQuery.data.map((fp) => (
                      <tr key={fp.id}>
                        <td className="px-4 py-3">
                          <img
                            src={fp.image_url}
                            alt={fp.usn}
                            className="h-12 w-12 rounded-xl object-cover border border-slate-200"
                          />
                        </td>
                        <td className="px-4 py-3 font-mono font-semibold text-indigo-700">{fp.usn}</td>
                        <td className="px-4 py-3">
                          <p className="font-medium text-slate-900">{fp.student_name}</p>
                          <p className="text-xs text-slate-500">
                            {fp.department_code} · {fp.device_label || 'Camera'}
                          </p>
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-600">
                          <p className="font-semibold text-slate-800">
                            Quality {fp.quality_score.toFixed(0)}/100 ·{' '}
                            {String(fp.facial_features.landmark_points_count ?? 106)} landmarks
                          </p>
                          <p className="text-[11px] text-slate-500">
                            Symmetry{' '}
                            {typeof fp.facial_features.facial_contour_symmetry === 'number'
                              ? `${(fp.facial_features.facial_contour_symmetry * 100).toFixed(0)}%`
                              : 'N/A'}{' '}
                            · Sharpness {String(fp.facial_features.sharpness_laplacian ?? '--')}
                          </p>
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-500">
                          {fp.last_used_at ? new Date(fp.last_used_at).toLocaleString() : 'Never'}
                        </td>
                        <td className="px-4 py-3">
                          {fp.revoked_at ? <Badge tone="danger">Revoked</Badge> : <Badge tone="success">Active</Badge>}
                        </td>
                        <td className="px-4 py-3 text-right">
                          {!fp.revoked_at && (
                            <Button size="sm" variant="danger" onClick={() => handleRevokeFace(fp.id)}>
                              <ShieldOff className="h-3.5 w-3.5" />
                              Revoke
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
          ) : (
            <div className="p-6">
              <EmptyState
                title="No facial biometric images registered"
                description="Student facial photos and 106-landmark analysis appear here once enrolled."
              />
            </div>
          )}
        </Card>
      </div>
    </AdminLayout>
  )
}
