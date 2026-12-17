import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Download, FileSpreadsheet, FileText } from 'lucide-react'
import { apiRequest } from '@/api/client'
import { Badge, Button, Card, EmptyState, StatusAlert } from '@/components/common/ui'
import { AdminLayout } from '@/components/layout/AdminLayout'
import type { Department, ReportResponse } from '@/types/api'

const REPORT_TYPES = [
  { value: 'daily', label: 'Daily Attendance Report' },
  { value: 'weekly', label: 'Weekly Attendance Report' },
  { value: 'monthly', label: 'Monthly Attendance Report' },
  { value: 'student', label: 'Individual Student Report' },
  { value: 'department', label: 'Department Summary Report' },
  { value: 'semester', label: 'Semester Summary Report' },
  { value: 'absent', label: 'Absent Students Report' },
  { value: 'late', label: 'Late Arrivals Report' },
  { value: 'percentage', label: 'Attendance Percentage Report' },
]

export function AdminReportsPage() {
  const [reportType, setReportType] = useState('daily')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [deptId, setDeptId] = useState('')
  const [semester, setSemester] = useState('')
  const [usn, setUsn] = useState('')
  const [exporting, setExporting] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const deptsQuery = useQuery({
    queryKey: ['admin-departments'],
    queryFn: () => apiRequest<Department[]>('/admin/departments'),
  })

  const params = new URLSearchParams({ report_type: reportType })
  if (dateFrom) params.set('date_from', dateFrom)
  if (dateTo) params.set('date_to', dateTo)
  if (deptId) params.set('department_id', deptId)
  if (semester) params.set('semester', semester)
  if (usn.trim()) params.set('usn', usn.trim())

  const reportQuery = useQuery({
    queryKey: ['admin-reports', reportType, dateFrom, dateTo, deptId, semester, usn],
    queryFn: () => apiRequest<ReportResponse>(`/admin/reports?${params.toString()}`),
  })

  const handleExport = async (fmt: 'csv' | 'xlsx' | 'pdf') => {
    setError(null)
    setExporting(fmt)
    try {
      const response = await apiRequest<Response>('/admin/reports/export', {
        method: 'POST',
        skipJson: true,
        body: JSON.stringify({
          report_type: reportType,
          export_format: fmt,
          date_from: dateFrom || null,
          date_to: dateTo || null,
          department_id: deptId || null,
          semester: semester ? Number(semester) : null,
          usn: usn.trim() || null,
        }),
      })
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `attendance_${reportType}.${fmt}`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to export report.')
    } finally {
      setExporting(null)
    }
  }

  const report = reportQuery.data
  const isSummaryMode = ['percentage', 'department', 'semester'].includes(reportType)

  return (
    <AdminLayout
      title="Reports & Exports"
      subtitle="Generate PostgreSQL-backed attendance reports and export to CSV, Excel, or PDF"
      actions={
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" loading={exporting === 'csv'} onClick={() => handleExport('csv')}>
            <Download className="h-4 w-4" />
            CSV
          </Button>
          <Button size="sm" variant="outline" loading={exporting === 'xlsx'} onClick={() => handleExport('xlsx')}>
            <FileSpreadsheet className="h-4 w-4" />
            Excel
          </Button>
          <Button size="sm" variant="primary" loading={exporting === 'pdf'} onClick={() => handleExport('pdf')}>
            <FileText className="h-4 w-4" />
            PDF
          </Button>
        </div>
      }
    >
      <div className="space-y-5">
        {error && <StatusAlert tone="danger" message={error} />}

        <Card className="p-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm lg:col-span-2"
            >
              {REPORT_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            />
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            />
            <select
              value={deptId}
              onChange={(e) => setDeptId(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="">All Depts</option>
              {deptsQuery.data?.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code}
                </option>
              ))}
            </select>
            <input
              type="text"
              placeholder="USN (optional)"
              value={usn}
              onChange={(e) => setUsn(e.target.value.toUpperCase())}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="mt-3 flex items-center gap-3">
            <select
              value={semester}
              onChange={(e) => setSemester(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs"
            >
              <option value="">All Semesters</option>
              {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                <option key={n} value={n}>
                  Semester {n}
                </option>
              ))}
            </select>
          </div>
        </Card>

        {report && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <Card className="p-4">
              <p className="text-xs text-slate-500">Records</p>
              <p className="text-xl font-bold text-slate-900 mt-1">{report.summary.total_rows}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">Present</p>
              <p className="text-xl font-bold text-emerald-600 mt-1">{report.summary.present_count}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">Late</p>
              <p className="text-xl font-bold text-amber-600 mt-1">{report.summary.late_count}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">Absent</p>
              <p className="text-xl font-bold text-red-600 mt-1">{report.summary.absent_count}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">Overall %</p>
              <p className="text-xl font-bold text-indigo-600 mt-1">
                {report.summary.overall_attendance_percentage}%
              </p>
            </Card>
          </div>
        )}

        <Card className="overflow-hidden">
          {report && report.rows.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-200">
                  {isSummaryMode ? (
                    <tr>
                      <th className="px-4 py-3">USN</th>
                      <th className="px-4 py-3">Name</th>
                      <th className="px-4 py-3">Dept / Sem</th>
                      <th className="px-4 py-3">Present</th>
                      <th className="px-4 py-3">Late</th>
                      <th className="px-4 py-3">Absent</th>
                      <th className="px-4 py-3">Attendance %</th>
                    </tr>
                  ) : (
                    <tr>
                      <th className="px-4 py-3">USN</th>
                      <th className="px-4 py-3">Name</th>
                      <th className="px-4 py-3">Dept</th>
                      <th className="px-4 py-3">Date</th>
                      <th className="px-4 py-3">Session</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Duration</th>
                    </tr>
                  )}
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {report.rows.map((r, idx) =>
                    isSummaryMode ? (
                      <tr key={`${r.usn}-${idx}`}>
                        <td className="px-4 py-3 font-mono font-semibold text-indigo-700">{r.usn}</td>
                        <td className="px-4 py-3 font-medium">{r.student_name}</td>
                        <td className="px-4 py-3 text-xs text-slate-600">
                          {r.department_code} · Sem {r.semester} ({r.section})
                        </td>
                        <td className="px-4 py-3 text-emerald-700 font-semibold">{r.present_count}</td>
                        <td className="px-4 py-3 text-amber-700 font-semibold">{r.late_count}</td>
                        <td className="px-4 py-3 text-red-700 font-semibold">{r.absent_count}</td>
                        <td className="px-4 py-3">
                          <Badge tone={(r.attendance_percentage || 0) >= 75 ? 'success' : 'warning'}>
                            {r.attendance_percentage}%
                          </Badge>
                        </td>
                      </tr>
                    ) : (
                      <tr key={`${r.usn}-${idx}`}>
                        <td className="px-4 py-3 font-mono font-semibold text-indigo-700">{r.usn}</td>
                        <td className="px-4 py-3 font-medium">{r.student_name}</td>
                        <td className="px-4 py-3 text-xs text-slate-600">{r.department_code}</td>
                        <td className="px-4 py-3 text-xs">{r.attendance_date || '-'}</td>
                        <td className="px-4 py-3 text-xs">{r.session_name || '-'}</td>
                        <td className="px-4 py-3">
                          <Badge
                            tone={
                              r.status === 'PRESENT'
                                ? 'success'
                                : r.status === 'LATE'
                                  ? 'warning'
                                  : r.status === 'EXCUSED'
                                    ? 'indigo'
                                    : 'danger'
                            }
                          >
                            {r.status}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 text-xs">
                          {r.duration_minutes != null ? `${r.duration_minutes}m` : '-'}
                        </td>
                      </tr>
                    )
                  )}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6">
              <EmptyState
                title="No report rows"
                description="No records matched the selected report type and filters."
              />
            </div>
          )}
        </Card>
      </div>
    </AdminLayout>
  )
}
