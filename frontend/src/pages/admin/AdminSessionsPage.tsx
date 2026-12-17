import React, { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, Plus, Trash2 } from 'lucide-react'
import { apiRequest, ApiError } from '@/api/client'
import { Badge, Button, Card, EmptyState, StatusAlert } from '@/components/common/ui'
import { AdminLayout } from '@/components/layout/AdminLayout'
import type { AttendanceSessionAdmin, Department } from '@/types/api'

export function AdminSessionsPage() {
  const queryClient = useQueryClient()
  const [error, setError] = useState<string | null>(null)
  const [listFeedback, setListFeedback] = useState<{ tone: 'success' | 'danger'; msg: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({
    name: 'Morning Campus Session',
    department_id: '',
    semester: '',
    section: '',
    start_time: '09:00',
    end_time: '17:00',
    check_in_open_time: '08:30',
    late_threshold: '09:15',
    check_in_close_time: '11:30',
    check_out_time: '12:00',
    min_duration_minutes: 30,
  })

  const deptsQuery = useQuery({
    queryKey: ['admin-departments'],
    queryFn: () => apiRequest<Department[]>('/admin/departments'),
  })

  const sessionsQuery = useQuery({
    queryKey: ['admin-sessions'],
    queryFn: () => apiRequest<AttendanceSessionAdmin[]>('/admin/sessions'),
  })

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await apiRequest('/admin/sessions', {
        method: 'POST',
        body: JSON.stringify({
          name: form.name,
          department_id: form.department_id || null,
          semester: form.semester ? Number(form.semester) : null,
          section: form.section.trim() || null,
          start_time: `${form.start_time}:00`,
          end_time: `${form.end_time}:00`,
          check_in_open_time: `${form.check_in_open_time}:00`,
          late_threshold: `${form.late_threshold}:00`,
          check_in_close_time: `${form.check_in_close_time}:00`,
          check_out_time: `${form.check_out_time}:00`,
          min_duration_minutes: Number(form.min_duration_minutes),
          is_active: true,
        }),
      })
      await queryClient.invalidateQueries({ queryKey: ['admin-sessions'] })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to create schedule.')
    } finally {
      setBusy(false)
    }
  }

  const toggleSession = async (s: AttendanceSessionAdmin) => {
    setListFeedback(null)
    try {
      await apiRequest(`/admin/sessions/${s.id}`, {
        method: 'PUT',
        body: JSON.stringify({ is_active: !s.is_active }),
      })
      await queryClient.invalidateQueries({ queryKey: ['admin-sessions'] })
    } catch (err) {
      setListFeedback({
        tone: 'danger',
        msg: err instanceof ApiError ? err.message : 'Unable to update schedule.',
      })
    }
  }

  const deleteSession = async (s: AttendanceSessionAdmin) => {
    if (!window.confirm(`Delete schedule "${s.name}"? This cannot be undone.`)) return
    setListFeedback(null)
    setBusy(true)
    try {
      const res = await apiRequest<{ message: string }>(`/admin/sessions/${s.id}`, {
        method: 'DELETE',
      })
      setListFeedback({ tone: 'success', msg: res.message })
      await queryClient.invalidateQueries({ queryKey: ['admin-sessions'] })
    } catch (err) {
      setListFeedback({
        tone: 'danger',
        msg: err instanceof ApiError ? err.message : 'Unable to delete schedule.',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <AdminLayout
      title="Attendance Sessions"
      subtitle="Configure class schedules, check-in windows, late thresholds & duration rules"
    >
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="p-5 h-fit">
          <h2 className="text-sm font-bold text-slate-900 mb-4 flex items-center gap-2">
            <Plus className="h-4 w-4 text-indigo-600" />
            Create Schedule
          </h2>
          {error && (
            <div className="mb-3">
              <StatusAlert tone="danger" message={error} />
            </div>
          )}
          <form onSubmit={handleCreate} className="space-y-3 text-xs">
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Session Name</label>
              <input
                type="text"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                required
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Department</label>
                <select
                  value={form.department_id}
                  onChange={(e) => setForm({ ...form, department_id: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-2.5 py-2 text-sm"
                >
                  <option value="">All Depts</option>
                  {deptsQuery.data?.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.code}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Semester</label>
                <input
                  type="number"
                  min={1}
                  max={12}
                  placeholder="All"
                  value={form.semester}
                  onChange={(e) => setForm({ ...form, semester: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Class Start</label>
                <input
                  type="time"
                  value={form.start_time}
                  onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-2.5 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Class End</label>
                <input
                  type="time"
                  value={form.end_time}
                  onChange={(e) => setForm({ ...form, end_time: e.target.value })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-2.5 py-2 text-sm"
                />
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Check-In Open</label>
                <input
                  type="time"
                  value={form.check_in_open_time}
                  onChange={(e) => setForm({ ...form, check_in_open_time: e.target.value })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-2 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Late After</label>
                <input
                  type="time"
                  value={form.late_threshold}
                  onChange={(e) => setForm({ ...form, late_threshold: e.target.value })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-2 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Check-In Close</label>
                <input
                  type="time"
                  value={form.check_in_close_time}
                  onChange={(e) => setForm({ ...form, check_in_close_time: e.target.value })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-2 py-2 text-xs"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Check-Out Opens</label>
                <input
                  type="time"
                  value={form.check_out_time}
                  onChange={(e) => setForm({ ...form, check_out_time: e.target.value })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-2.5 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Min Duration (min)</label>
                <input
                  type="number"
                  min={0}
                  max={720}
                  value={form.min_duration_minutes}
                  onChange={(e) => setForm({ ...form, min_duration_minutes: Number(e.target.value) })}
                  required
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <Button type="submit" loading={busy} className="w-full">
              Create Attendance Session
            </Button>
          </form>
        </Card>

        <Card className="p-5 lg:col-span-2">
          <h2 className="text-sm font-bold text-slate-900 mb-4 flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-indigo-600" />
            Configured Schedules
          </h2>
          {listFeedback && (
            <div className="mb-3">
              <StatusAlert tone={listFeedback.tone} message={listFeedback.msg} />
            </div>
          )}
          {sessionsQuery.data && sessionsQuery.data.length > 0 ? (
            <div className="space-y-3">
              {sessionsQuery.data.map((s) => (
                <div
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-4"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <p className="text-sm font-bold text-slate-900">{s.name}</p>
                      <Badge tone={s.is_active ? 'success' : 'neutral'}>
                        {s.is_active ? 'Active' : 'Paused'}
                      </Badge>
                      <Badge tone="indigo">{s.department_code || 'All Depts'}</Badge>
                    </div>
                    <p className="text-xs text-slate-500 mt-1">
                      Check-in: {s.check_in_open_time.slice(0, 5)} – {s.check_in_close_time.slice(0, 5)} (Late
                      after {s.late_threshold.slice(0, 5)}) · Check-out from {s.check_out_time.slice(0, 5)} · Min{' '}
                      {s.min_duration_minutes}m
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy}
                      onClick={() => toggleSession(s)}
                      className={
                        s.is_active
                          ? 'bg-[#FFEE8C] text-slate-900 hover:bg-[#f5e173] active:bg-[#ebd55e] shadow-xs'
                          : 'bg-[#80EF80] text-slate-900 hover:bg-[#6fe26f] active:bg-[#5fd45f] shadow-xs'
                      }
                    >
                      {s.is_active ? 'Pause' : 'Activate'}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy}
                      onClick={() => deleteSession(s)}
                      title="Delete schedule"
                      className="bg-[#FA5053] text-white hover:bg-[#eb4144] active:bg-[#dc3538] shadow-xs"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No attendance sessions"
              description="Create a schedule so students can check in."
            />
          )}
        </Card>
      </div>
    </AdminLayout>
  )
}
