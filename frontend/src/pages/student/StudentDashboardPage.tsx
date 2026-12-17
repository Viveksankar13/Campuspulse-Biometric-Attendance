import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Calendar, CheckCircle, Clock, TrendingUp, XCircle } from 'lucide-react'
import { apiRequest } from '@/api/client'
import { AttendanceActionCard } from '@/components/attendance/AttendanceActionCard'
import { Badge, Card, EmptyState } from '@/components/common/ui'
import { StudentLayout } from '@/components/layout/StudentLayout'
import { useAuth } from '@/contexts/AuthContext'
import type {
  AttendanceRecord,
  PaginatedResponse,
  StudentAttendanceSummary,
  TodayAttendanceStatus,
} from '@/types/api'

export function StudentDashboardPage() {
  const { user } = useAuth()
  const [selectedSessionId, setSelectedSessionId] = useState<string | undefined>(undefined)

  const todayQuery = useQuery({
    queryKey: ['attendance-today', selectedSessionId ?? 'default'],
    queryFn: () =>
      apiRequest<TodayAttendanceStatus>(
        selectedSessionId
          ? `/attendance/today?session_id=${encodeURIComponent(selectedSessionId)}`
          : '/attendance/today'
      ),
  })

  const summaryQuery = useQuery({
    queryKey: ['student-summary'],
    queryFn: () => apiRequest<StudentAttendanceSummary>('/students/me/attendance/summary'),
  })

  const recentQuery = useQuery({
    queryKey: ['student-history', 1],
    queryFn: () => apiRequest<PaginatedResponse<AttendanceRecord>>('/students/me/attendance?page=1&page_size=5'),
  })

  const todayFormatted = new Date().toLocaleDateString(undefined, {
    weekday: 'long',
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })

  const summary = summaryQuery.data

  return (
    <StudentLayout>
      <div className="space-y-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
              {todayFormatted}
            </p>
            <h1 className="mt-0.5 text-xl font-bold text-slate-900">
              Welcome, {user?.full_name || 'Student'}
            </h1>
            <p className="text-xs text-slate-500 mt-0.5">
              {user?.usn} · {user?.department_code} · Sem {user?.semester} ({user?.section})
            </p>
          </div>
          <Badge tone="indigo">Enrolled</Badge>
        </div>

        {todayQuery.data && user?.usn && (
          <AttendanceActionCard
            statusData={todayQuery.data}
            studentUsn={user.usn}
            selectedSessionId={selectedSessionId}
            onSelectSession={setSelectedSessionId}
          />
        )}

        {todayQuery.isLoading && (
          <Card className="p-6 text-center text-sm text-slate-500">
            Loading today&apos;s campus schedule...
          </Card>
        )}

        <div className="grid grid-cols-3 gap-3">
          <Card className="p-4">
            <div className="flex items-center justify-between text-indigo-600">
              <TrendingUp className="h-4 w-4" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-900">
              {summary ? `${summary.attendance_percentage}%` : '--'}
            </p>
            <p className="text-[11px] font-medium text-slate-500">Attendance</p>
          </Card>

          <Card className="p-4">
            <div className="flex items-center justify-between text-emerald-600">
              <CheckCircle className="h-4 w-4" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-900">
              {summary ? summary.present_days + summary.late_days : '--'}
            </p>
            <p className="text-[11px] font-medium text-slate-500">Present Days</p>
          </Card>

          <Card className="p-4">
            <div className="flex items-center justify-between text-red-500">
              <XCircle className="h-4 w-4" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-900">
              {summary ? summary.absent_days : '--'}
            </p>
            <p className="text-[11px] font-medium text-slate-500">Absent Days</p>
          </Card>
        </div>

        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Calendar className="h-4 w-4 text-indigo-600" />
              Recent Attendance
            </h2>
          </div>

          {recentQuery.data && recentQuery.data.items.length > 0 ? (
            <div className="divide-y divide-slate-100">
              {recentQuery.data.items.map((rec) => (
                <div key={rec.id} className="flex items-center justify-between py-3">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{rec.session_name}</p>
                    <p className="text-xs text-slate-500 flex items-center gap-1.5 mt-0.5">
                      <Clock className="h-3 w-3" />
                      {rec.attendance_date} ·{' '}
                      {rec.check_in_at
                        ? new Date(rec.check_in_at).toLocaleTimeString([], {
                            hour: '2-digit',
                            minute: '2-digit',
                          })
                        : '--:--'}
                    </p>
                  </div>
                  <Badge
                    tone={
                      rec.attendance_status === 'PRESENT'
                        ? 'success'
                        : rec.attendance_status === 'LATE'
                          ? 'warning'
                          : rec.attendance_status === 'EXCUSED'
                            ? 'indigo'
                            : 'danger'
                    }
                  >
                    {rec.attendance_status}
                  </Badge>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No attendance history yet"
              description="Check in while on campus to see your verified attendance log here."
            />
          )}
        </Card>
      </div>
    </StudentLayout>
  )
}
