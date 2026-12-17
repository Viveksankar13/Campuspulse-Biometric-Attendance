import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CalendarDays, Clock, MapPin } from 'lucide-react'
import { apiRequest } from '@/api/client'
import { Badge, Button, Card, EmptyState } from '@/components/common/ui'
import { StudentLayout } from '@/components/layout/StudentLayout'
import type { AttendanceRecord, PaginatedResponse, StudentAttendanceSummary } from '@/types/api'

export function StudentHistoryPage() {
  const [page, setPage] = useState(1)
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  const summaryQuery = useQuery({
    queryKey: ['student-summary'],
    queryFn: () => apiRequest<StudentAttendanceSummary>('/students/me/attendance/summary'),
  })

  const queryParams = new URLSearchParams({ page: String(page), page_size: '15' })
  if (dateFrom) queryParams.set('date_from', dateFrom)
  if (dateTo) queryParams.set('date_to', dateTo)

  const historyQuery = useQuery({
    queryKey: ['student-history', page, dateFrom, dateTo],
    queryFn: () =>
      apiRequest<PaginatedResponse<AttendanceRecord>>(`/students/me/attendance?${queryParams.toString()}`),
  })

  const totalPages = historyQuery.data ? Math.max(1, Math.ceil(historyQuery.data.total / 15)) : 1

  return (
    <StudentLayout>
      <div className="space-y-5">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Attendance History</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Monthly summary and verified session logs
          </p>
        </div>

        {summaryQuery.data && summaryQuery.data.monthly_breakdown.length > 0 && (
          <Card className="p-5">
            <h2 className="text-sm font-bold text-slate-900 mb-3 flex items-center gap-2">
              <CalendarDays className="h-4 w-4 text-indigo-600" />
              Monthly Breakdown
            </h2>
            <div className="space-y-2.5">
              {summaryQuery.data.monthly_breakdown.map((m) => (
                <div
                  key={m.month}
                  className="flex items-center justify-between rounded-xl bg-slate-50 px-3.5 py-2.5 border border-slate-100"
                >
                  <div>
                    <p className="text-sm font-bold text-slate-900">{m.month}</p>
                    <p className="text-[11px] text-slate-500">
                      Present: {m.present} · Late: {m.late} · Absent: {m.absent}
                    </p>
                  </div>
                  <Badge tone={m.percentage >= 75 ? 'success' : 'warning'}>{m.percentage}%</Badge>
                </div>
              ))}
            </div>
          </Card>
        )}

        <Card className="p-4">
          <div className="grid grid-cols-2 gap-3 mb-4">
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 mb-1">From</label>
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => {
                  setDateFrom(e.target.value)
                  setPage(1)
                }}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 mb-1">To</label>
              <input
                type="date"
                value={dateTo}
                onChange={(e) => {
                  setDateTo(e.target.value)
                  setPage(1)
                }}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
          </div>

          {historyQuery.data && historyQuery.data.items.length > 0 ? (
            <div className="divide-y divide-slate-100">
              {historyQuery.data.items.map((r) => (
                <div key={r.id} className="py-3 space-y-1">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-semibold text-slate-900">{r.session_name}</p>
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
                  </div>
                  <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500">
                    <span className="flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      {r.attendance_date}
                    </span>
                    {r.check_in_at && (
                      <span>
                        In: {new Date(r.check_in_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    )}
                    {r.check_out_at && (
                      <span>
                        Out: {new Date(r.check_out_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    )}
                    {r.duration_minutes != null && <span>{r.duration_minutes} min</span>}
                    {r.check_in_distance_meters != null && (
                      <span className="flex items-center gap-1">
                        <MapPin className="h-3 w-3" />
                        {Math.round(r.check_in_distance_meters)}m
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No attendance records found"
              description="Adjust your date filter or check in to your first session."
            />
          )}

          {totalPages > 1 && (
            <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
              <Button
                size="sm"
                variant="outline"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                Previous
              </Button>
              <span className="text-xs text-slate-500">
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
    </StudentLayout>
  )
}
