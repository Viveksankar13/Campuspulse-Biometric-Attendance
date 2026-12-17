import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Building2,
  CalendarClock,
  CheckCircle2,
  Clock,
  TrendingUp,
  Users,
  XCircle,
} from 'lucide-react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiRequest } from '@/api/client'
import { Card, EmptyState } from '@/components/common/ui'
import { AdminLayout } from '@/components/layout/AdminLayout'
import type { DashboardOverview } from '@/types/api'

export function AdminDashboardPage() {
  const [trendMode, setTrendMode] = useState<'daily' | 'weekly' | 'monthly'>('daily')

  const { data, isLoading } = useQuery({
    queryKey: ['admin-dashboard'],
    queryFn: () => apiRequest<DashboardOverview>('/admin/dashboard'),
    refetchInterval: 30000,
  })

  const stats = data
    ? [
        { label: 'Total Students', value: data.total_students, icon: Users, tone: 'text-indigo-600 bg-indigo-50' },
        { label: 'Present Today', value: data.present_today, icon: CheckCircle2, tone: 'text-emerald-600 bg-emerald-50' },
        { label: 'Absent Today', value: data.absent_today, icon: XCircle, tone: 'text-red-600 bg-red-50' },
        { label: 'Late Today', value: data.late_today, icon: Clock, tone: 'text-amber-600 bg-amber-50' },
        { label: 'Attendance %', value: `${data.attendance_percentage}%`, icon: TrendingUp, tone: 'text-indigo-600 bg-indigo-50' },
        { label: 'Active Depts', value: data.active_departments, icon: Building2, tone: 'text-slate-700 bg-slate-100' },
        { label: 'Active Sessions', value: data.active_sessions, icon: CalendarClock, tone: 'text-emerald-700 bg-emerald-50' },
      ]
    : []

  const trendData =
    !data
      ? []
      : trendMode === 'daily'
        ? data.daily_trend
        : trendMode === 'weekly'
          ? data.weekly_trend
          : data.monthly_trend

  const trendXKey = trendMode === 'daily' ? 'date' : trendMode === 'weekly' ? 'week' : 'month'

  return (
    <AdminLayout
      title="Administrator Dashboard"
      subtitle={data ? `Live metrics for ${data.today_date} (${data.timezone})` : 'Loading live PostgreSQL analytics...'}
    >
      {isLoading && !data ? (
        <Card className="p-10 text-center text-sm text-slate-500">
          Loading real-time attendance analytics...
        </Card>
      ) : data ? (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-7">
            {stats.map((item) => {
              const Icon = item.icon
              return (
                <Card key={item.label} className="p-4">
                  <div className="flex items-center justify-between">
                    <span className={`rounded-xl p-2 ${item.tone}`}>
                      <Icon className="h-4 w-4" />
                    </span>
                  </div>
                  <p className="mt-3 text-2xl font-bold text-slate-900">{item.value}</p>
                  <p className="text-xs font-medium text-slate-500 mt-0.5">{item.label}</p>
                </Card>
              )
            })}
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <Card className="p-5 lg:col-span-2">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-slate-900">Attendance Trends</h2>
                  <p className="text-xs text-slate-500">Live records aggregated by period</p>
                </div>
                <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1 text-xs font-semibold">
                  {(['daily', 'weekly', 'monthly'] as const).map((m) => (
                    <button
                      key={m}
                      onClick={() => setTrendMode(m)}
                      className={`rounded-lg px-3 py-1 capitalize transition cursor-pointer ${
                        trendMode === m ? 'bg-indigo-600 text-white shadow-xs' : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {m}
                    </button>
                  ))}
                </div>
              </div>

              {trendData.length > 0 ? (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={trendData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey={trendXKey} tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Area type="monotone" dataKey="present" stackId="1" stroke="#10B981" fill="#A7F3D0" name="Present" />
                      <Area type="monotone" dataKey="late" stackId="1" stroke="#F59E0B" fill="#FDE68A" name="Late" />
                      <Area type="monotone" dataKey="absent" stackId="1" stroke="#EF4444" fill="#FECACA" name="Absent" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No trend records yet"
                  description="Attendance trend charts will populate automatically once students begin checking in."
                />
              )}
            </Card>

            <Card className="p-5">
              <h2 className="text-sm font-bold text-slate-900">Today&apos;s Distribution</h2>
              <p className="text-xs text-slate-500 mb-4">Present vs Late vs Absent</p>
              {data.status_distribution.length > 0 ? (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={data.status_distribution}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="45%"
                        innerRadius={55}
                        outerRadius={85}
                        paddingAngle={3}
                      >
                        {data.status_distribution.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip />
                      <Legend />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No students enrolled"
                  description="Add students to view today's attendance distribution."
                />
              )}
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card className="p-5">
              <h2 className="text-sm font-bold text-slate-900">Department-Wise Attendance (Today)</h2>
              <p className="text-xs text-slate-500 mb-4">Breakdown across academic departments</p>
              {data.department_breakdown.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.department_breakdown}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="department" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="present" fill="#10B981" name="Present" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="late" fill="#F59E0B" name="Late" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="absent" fill="#EF4444" name="Absent" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No department data"
                  description="Add departments and students to compare department attendance."
                />
              )}
            </Card>

            <Card className="p-5">
              <h2 className="text-sm font-bold text-slate-900">Semester-Wise Attendance (Today)</h2>
              <p className="text-xs text-slate-500 mb-4">Distribution across active semesters</p>
              {data.semester_breakdown.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.semester_breakdown}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="semester" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="present" fill="#4F46E5" name="Present" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="late" fill="#F59E0B" name="Late" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="absent" fill="#EF4444" name="Absent" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No semester data"
                  description="Add students across semesters to view semester analytics."
                />
              )}
            </Card>
          </div>
        </div>
      ) : null}
    </AdminLayout>
  )
}
