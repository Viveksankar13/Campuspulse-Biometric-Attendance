import React, { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Edit3, Search, X } from 'lucide-react'
import { apiRequest, ApiError } from '@/api/client'
import { Badge, Button, Card, EmptyState, StatusAlert } from '@/components/common/ui'
import { AdminLayout } from '@/components/layout/AdminLayout'
import type {
  AttendanceRecord,
  AttendanceStatus,
  Department,
  PaginatedResponse,
} from '@/types/api'

export function AdminAttendancePage() {
  const queryClient = useQueryClient()
  const [usnFilter, setUsnFilter] = useState('')
  const [dateFilter, setDateFilter] = useState('')
  const [deptFilter, setDeptFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [page, setPage] = useState(1)

  const [correcting, setCorrecting] = useState<AttendanceRecord | null>(null)
  const [nextStatus, setNextStatus] = useState<AttendanceStatus>('PRESENT')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const deptsQuery = useQuery({
    queryKey: ['admin-departments'],
    queryFn: () => apiRequest<Department[]>('/admin/departments'),
  })

  const params = new URLSearchParams({ page: String(page), page_size: '20' })
  if (usnFilter.trim()) params.set('usn', usnFilter.trim())
  if (dateFilter) params.set('attendance_date', dateFilter)
  if (deptFilter) params.set('department_id', deptFilter)
  if (statusFilter) params.set('attendance_status', statusFilter)

  const recordsQuery = useQuery({
    queryKey: ['admin-attendance', page, usnFilter, dateFilter, deptFilter, statusFilter],
    queryFn: () =>
      apiRequest<PaginatedResponse<AttendanceRecord>>(`/admin/attendance?${params.toString()}`),
  })

  const handleCorrect = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!correcting) return
    setBusy(true)
    setError(null)
    try {
      await apiRequest(`/admin/attendance/${correcting.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          attendance_status: nextStatus,
          correction_reason: reason,
        }),
      })
      setCorrecting(null)
      setReason('')
      await queryClient.invalidateQueries({ queryKey: ['admin-attendance'] })
      await queryClient.invalidateQueries({ queryKey: ['admin-dashboard'] })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to update attendance record.')
    } finally {
      setBusy(false)
    }
  }

  const totalPages = recordsQuery.data ? Math.max(1, Math.ceil(recordsQuery.data.total / 20)) : 1

  return (
    <AdminLayout
      title="Attendance Records"
      subtitle="Monitor campus check-ins, durations, and audited corrections"
    >
      <div className="space-y-5">
        {error && <StatusAlert tone="danger" message={error} />}

        <Card className="p-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <div className="relative">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="text"
                placeholder="Filter by USN..."
                value={usnFilter}
                onChange={(e) => { setUsnFilter(e.target.value.toUpperCase()); setPage(1) }}
                className="w-full rounded-xl border border-slate-200 pl-9 pr-3 py-2 text-sm"
              />
            </div>
            <input
              type="date"
              value={dateFilter}
              onChange={(e) => { setDateFilter(e.target.value); setPage(1) }}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            />
            <select
              value={deptFilter}
              onChange={(e) => { setDeptFilter(e.target.value); setPage(1) }}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="">All Departments</option>
              {deptsQuery.data?.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code}
                </option>
              ))}
            </select>
            <select
              value={statusFilter}
              onChange={(e) => { setStatusFilter(e.target.value); setPage(1) }}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="">All Statuses</option>
              <option value="PRESENT">Present</option>
              <option value="LATE">Late</option>
              <option value="ABSENT">Absent</option>
              <option value="EXCUSED">Excused</option>
            </select>
          </div>
        </Card>

        <Card className="overflow-hidden">
          {recordsQuery.data && recordsQuery.data.items.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-3">USN</th>
                    <th className="px-4 py-3">Student</th>
                    <th className="px-4 py-3">Dept</th>
                    <th className="px-4 py-3">Date / Session</th>
                    <th className="px-4 py-3">Check-In</th>
                    <th className="px-4 py-3">Check-Out</th>
                    <th className="px-4 py-3">Duration</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Correct</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {recordsQuery.data.items.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50/60">
                      <td className="px-4 py-3 font-mono font-semibold text-indigo-700">{r.usn}</td>
                      <td className="px-4 py-3 font-medium text-slate-900">{r.student_name}</td>
                      <td className="px-4 py-3 text-xs text-slate-600">{r.department_code}</td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        <p className="font-semibold text-slate-800">{r.attendance_date}</p>
                        <p>{r.session_name}</p>
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {r.check_in_at
                          ? new Date(r.check_in_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
                          : '--'}
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {r.check_out_at
                          ? new Date(r.check_out_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
                          : '--'}
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {r.duration_minutes != null ? `${r.duration_minutes}m` : '--'}
                      </td>
                      <td className="px-4 py-3">
                        <Badge
                          tone={
                            r.attendance_status === 'PRESENT'
                              ? 'success'
                              : r.attendance_status === 'LATE'
                                ? 'warning'
                                : r.attendance_status === 'EXCUSED'
                                  ? 'indigo'
                                  : 'danger'
                          }
                        >
                          {r.attendance_status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setCorrecting(r)
                            setNextStatus(r.attendance_status)
                            setReason(r.correction_reason || '')
                          }}
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6">
              <EmptyState
                title="No attendance records match"
                description="Try clearing filters or wait for students to submit campus check-ins."
              />
            </div>
          )}

          {totalPages > 1 && (
            <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs">
              <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Previous
              </Button>
              <span className="text-slate-500">
                Page {page} of {totalPages}
              </span>
              <Button
                size="sm"
                variant="outline"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          )}
        </Card>
      </div>

      {correcting && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <Card className="w-full max-w-md p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-bold text-slate-900">
                Correct Attendance ({correcting.usn})
              </h2>
              <button onClick={() => setCorrecting(null)} className="text-slate-400 cursor-pointer">
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={handleCorrect} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Status</label>
                <select
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value as AttendanceStatus)}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                >
                  <option value="PRESENT">PRESENT</option>
                  <option value="LATE">LATE</option>
                  <option value="EXCUSED">EXCUSED</option>
                  <option value="ABSENT">ABSENT</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Audit Reason (Required)
                </label>
                <textarea
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  required
                  minLength={5}
                  placeholder="e.g. Medical leave approved by HOD"
                  rows={3}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>
              <div className="flex justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setCorrecting(null)}>
                  Cancel
                </Button>
                <Button type="submit" loading={busy}>
                  Save Audited Correction
                </Button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </AdminLayout>
  )
}
