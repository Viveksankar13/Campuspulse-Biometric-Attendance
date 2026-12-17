import React, { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Copy,
  Edit2,
  KeyRound,
  Plus,
  Search,
  Upload,
  UserX,
  X,
} from 'lucide-react'
import { apiRequest, ApiError } from '@/api/client'
import { Badge, Button, Card, EmptyState, StatusAlert } from '@/components/common/ui'
import { AdminLayout } from '@/components/layout/AdminLayout'
import type {
  Department,
  PaginatedResponse,
  StudentDetail,
  StudentImportResult,
} from '@/types/api'

export function AdminStudentsPage() {
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [deptFilter, setDeptFilter] = useState('')
  const [semFilter, setSemFilter] = useState('')
  const [secFilter, setSecFilter] = useState('')
  const [page, setPage] = useState(1)

  const [showAddModal, setShowAddModal] = useState(false)
  const [editingStudent, setEditingStudent] = useState<StudentDetail | null>(null)
  const [showImportModal, setShowImportModal] = useState(false)
  const [inviteBanner, setInviteBanner] = useState<{ usn: string; code: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // Form fields
  const [formState, setFormState] = useState({
    usn: '',
    full_name: '',
    email: '',
    phone: '',
    department_id: '',
    semester: 1,
    section: 'A',
    academic_year: '2026-2027',
  })

  // Import state
  const [importFile, setImportFile] = useState<File | null>(null)
  const [importResult, setImportResult] = useState<StudentImportResult | null>(null)

  const deptsQuery = useQuery({
    queryKey: ['admin-departments'],
    queryFn: () => apiRequest<Department[]>('/admin/departments'),
  })

  const params = new URLSearchParams({ page: String(page), page_size: '15' })
  if (search.trim()) params.set('search', search.trim())
  if (deptFilter) params.set('department_id', deptFilter)
  if (semFilter) params.set('semester', semFilter)
  if (secFilter.trim()) params.set('section', secFilter.trim())

  const studentsQuery = useQuery({
    queryKey: ['admin-students', page, search, deptFilter, semFilter, secFilter],
    queryFn: () =>
      apiRequest<PaginatedResponse<StudentDetail>>(`/admin/students?${params.toString()}`),
  })

  const openCreateModal = () => {
    setError(null)
    setEditingStudent(null)
    setFormState({
      usn: '',
      full_name: '',
      email: '',
      phone: '',
      department_id: deptsQuery.data?.[0]?.id || '',
      semester: 1,
      section: 'A',
      academic_year: '2026-2027',
    })
    setShowAddModal(true)
  }

  const openEditModal = (s: StudentDetail) => {
    setError(null)
    setEditingStudent(s)
    setFormState({
      usn: s.usn,
      full_name: s.full_name,
      email: s.email,
      phone: s.phone,
      department_id: s.department.id,
      semester: s.semester,
      section: s.section,
      academic_year: s.academic_year,
    })
    setShowAddModal(true)
  }

  const handleSaveStudent = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      if (editingStudent) {
        await apiRequest(`/admin/students/${editingStudent.id}`, {
          method: 'PUT',
          body: JSON.stringify({
            full_name: formState.full_name,
            email: formState.email,
            phone: formState.phone,
            department_id: formState.department_id,
            semester: Number(formState.semester),
            section: formState.section,
            academic_year: formState.academic_year,
          }),
        })
      } else {
        const res = await apiRequest<{
          student: StudentDetail
          enrollment_code: string
        }>('/admin/students', {
          method: 'POST',
          body: JSON.stringify({
            ...formState,
            semester: Number(formState.semester),
          }),
        })
        setInviteBanner({ usn: res.student.usn, code: res.enrollment_code })
      }
      setShowAddModal(false)
      await queryClient.invalidateQueries({ queryKey: ['admin-students'] })
      await queryClient.invalidateQueries({ queryKey: ['admin-dashboard'] })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to save student.')
    } finally {
      setBusy(false)
    }
  }

  const handleDeactivate = async (s: StudentDetail) => {
    setError(null)
    try {
      await apiRequest(`/admin/students/${s.id}`, { method: 'DELETE' })
      await queryClient.invalidateQueries({ queryKey: ['admin-students'] })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to deactivate student.')
    }
  }

  const handleRegenerateInvite = async (s: StudentDetail) => {
    setError(null)
    try {
      const res = await apiRequest<{ usn: string; enrollment_code: string }>(
        `/admin/students/${s.id}/regenerate-invite`,
        { method: 'POST' }
      )
      setInviteBanner({ usn: res.usn, code: res.enrollment_code })
      await queryClient.invalidateQueries({ queryKey: ['admin-students'] })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to regenerate code.')
    }
  }

  const handleImportSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!importFile) return
    setBusy(true)
    setError(null)
    try {
      const fd = new FormData()
      fd.append('file', importFile)
      const res = await apiRequest<StudentImportResult>('/admin/students/import', {
        method: 'POST',
        body: fd,
      })
      setImportResult(res)
      await queryClient.invalidateQueries({ queryKey: ['admin-students'] })
      await queryClient.invalidateQueries({ queryKey: ['admin-dashboard'] })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Import failed.')
    } finally {
      setBusy(false)
    }
  }

  const totalPages = studentsQuery.data ? Math.max(1, Math.ceil(studentsQuery.data.total / 15)) : 1

  return (
    <AdminLayout
      title="Student Roster"
      subtitle="Manage student USNs, enrollment codes, and CSV/Excel imports"
      actions={
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => { setImportResult(null); setShowImportModal(true) }}>
            <Upload className="h-4 w-4" />
            Import CSV/Excel
          </Button>
          <Button size="sm" onClick={openCreateModal}>
            <Plus className="h-4 w-4" />
            Add Student
          </Button>
        </div>
      }
    >
      <div className="space-y-5">
        {inviteBanner && (
          <Card className="border-indigo-200 bg-indigo-50/70 p-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-bold text-indigo-950">
                One-Time Enrollment Code Generated for {inviteBanner.usn}
              </p>
              <p className="text-xs text-indigo-800 mt-0.5">
                Share this code securely with the student to register their facial biometric profile:{' '}
                <span className="font-mono font-bold text-sm bg-white px-2 py-0.5 rounded border border-indigo-200">
                  {inviteBanner.code}
                </span>
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => navigator.clipboard?.writeText(inviteBanner.code)}
              >
                <Copy className="h-3.5 w-3.5" />
                Copy Code
              </Button>
              <button onClick={() => setInviteBanner(null)} className="text-indigo-700 p-1 cursor-pointer">
                <X className="h-4 w-4" />
              </button>
            </div>
          </Card>
        )}

        {error && <StatusAlert tone="danger" message={error} />}

        <Card className="p-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <div className="relative">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="text"
                placeholder="Search by USN or name..."
                value={search}
                onChange={(e) => { setSearch(e.target.value); setPage(1) }}
                className="w-full rounded-xl border border-slate-200 pl-9 pr-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <select
              value={deptFilter}
              onChange={(e) => { setDeptFilter(e.target.value); setPage(1) }}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="">All Departments</option>
              {deptsQuery.data?.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code} — {d.name}
                </option>
              ))}
            </select>

            <select
              value={semFilter}
              onChange={(e) => { setSemFilter(e.target.value); setPage(1) }}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="">All Semesters</option>
              {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                <option key={n} value={n}>
                  Semester {n}
                </option>
              ))}
            </select>

            <input
              type="text"
              placeholder="Section (e.g. A)"
              value={secFilter}
              onChange={(e) => { setSecFilter(e.target.value.toUpperCase()); setPage(1) }}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
        </Card>

        <Card className="overflow-hidden">
          {studentsQuery.data && studentsQuery.data.items.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-3">USN</th>
                    <th className="px-4 py-3">Student</th>
                    <th className="px-4 py-3">Dept / Sem</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Face Profiles</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {studentsQuery.data.items.map((s) => (
                    <tr key={s.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3 font-mono font-semibold text-indigo-700">{s.usn}</td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900">{s.full_name}</p>
                        <p className="text-xs text-slate-500">{s.email}</p>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        {s.department.code} · Sem {s.semester} ({s.section})
                      </td>
                      <td className="px-4 py-3">
                        <Badge
                          tone={
                            !s.is_active || s.enrollment_status === 'SUSPENDED'
                              ? 'danger'
                              : s.enrollment_status === 'ENROLLED'
                                ? 'success'
                                : 'warning'
                          }
                        >
                          {s.is_active ? s.enrollment_status : 'INACTIVE'}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-xs font-semibold text-slate-700">
                        {s.face_profile_count}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <Button size="sm" variant="ghost" onClick={() => openEditModal(s)} title="Edit student">
                            <Edit2 className="h-3.5 w-3.5" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleRegenerateInvite(s)}
                            title="Generate new enrollment code"
                          >
                            <KeyRound className="h-3.5 w-3.5 text-indigo-600" />
                          </Button>
                          {s.is_active && (
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => handleDeactivate(s)}
                              title="Deactivate student"
                            >
                              <UserX className="h-3.5 w-3.5 text-red-600" />
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6">
              <EmptyState
                title="No students found"
                description="Add a student manually or import a CSV/Excel roster to get started."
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

      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <Card className="w-full max-w-lg p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-lg font-bold text-slate-900">
                {editingStudent ? `Edit ${editingStudent.usn}` : 'Add New Student'}
              </h2>
              <button onClick={() => setShowAddModal(false)} className="text-slate-400 hover:text-slate-700 cursor-pointer">
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleSaveStudent} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">USN</label>
                  <input
                    type="text"
                    disabled={!!editingStudent}
                    value={formState.usn}
                    onChange={(e) => setFormState({ ...formState, usn: e.target.value.toUpperCase() })}
                    required
                    placeholder="1MS22CS001"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm disabled:bg-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Full Name</label>
                  <input
                    type="text"
                    value={formState.full_name}
                    onChange={(e) => setFormState({ ...formState, full_name: e.target.value })}
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Email</label>
                  <input
                    type="email"
                    value={formState.email}
                    onChange={(e) => setFormState({ ...formState, email: e.target.value })}
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Phone</label>
                  <input
                    type="text"
                    value={formState.phone}
                    onChange={(e) => setFormState({ ...formState, phone: e.target.value })}
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Department</label>
                  <select
                    value={formState.department_id}
                    onChange={(e) => setFormState({ ...formState, department_id: e.target.value })}
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  >
                    {deptsQuery.data?.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.code} — {d.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Academic Year</label>
                  <input
                    type="text"
                    value={formState.academic_year}
                    onChange={(e) => setFormState({ ...formState, academic_year: e.target.value })}
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Semester</label>
                  <input
                    type="number"
                    min={1}
                    max={12}
                    value={formState.semester}
                    onChange={(e) => setFormState({ ...formState, semester: Number(e.target.value) })}
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Section</label>
                  <input
                    type="text"
                    value={formState.section}
                    onChange={(e) => setFormState({ ...formState, section: e.target.value.toUpperCase() })}
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-3">
                <Button type="button" variant="outline" onClick={() => setShowAddModal(false)}>
                  Cancel
                </Button>
                <Button type="submit" loading={busy}>
                  {editingStudent ? 'Save Changes' : 'Create & Generate Code'}
                </Button>
              </div>
            </form>
          </Card>
        </div>
      )}

      {showImportModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <Card className="w-full max-w-xl p-6 max-h-[90vh] overflow-y-auto">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-lg font-bold text-slate-900">Bulk Import Students</h2>
              <button onClick={() => setShowImportModal(false)} className="text-slate-400 hover:text-slate-700 cursor-pointer">
                <X className="h-5 w-5" />
              </button>
            </div>

            <p className="text-xs text-slate-600 mb-3">
              Upload a <code>.csv</code> or <code>.xlsx</code> file with columns:{' '}
              <code>usn, full_name, email, phone, department_code, semester, section, academic_year</code>.
            </p>

            <form onSubmit={handleImportSubmit} className="space-y-4">
              <input
                type="file"
                accept=".csv,.xlsx"
                onChange={(e) => setImportFile(e.target.files?.[0] || null)}
                className="w-full rounded-xl border border-slate-200 p-2.5 text-sm"
                required
              />
              <div className="flex justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setShowImportModal(false)}>
                  Close
                </Button>
                <Button type="submit" loading={busy} disabled={!importFile}>
                  Upload & Validate
                </Button>
              </div>
            </form>

            {importResult && (
              <div className="mt-5 space-y-3 border-t border-slate-200 pt-4 text-xs">
                <div className="grid grid-cols-3 gap-2 text-center">
                  <div className="rounded-xl bg-slate-100 p-2.5">
                    <p className="text-slate-500">Total Rows</p>
                    <p className="text-lg font-bold">{importResult.total_rows}</p>
                  </div>
                  <div className="rounded-xl bg-emerald-50 p-2.5 text-emerald-800">
                    <p>Imported</p>
                    <p className="text-lg font-bold">{importResult.imported_count}</p>
                  </div>
                  <div className="rounded-xl bg-red-50 p-2.5 text-red-800">
                    <p>Failed</p>
                    <p className="text-lg font-bold">{importResult.failed_count}</p>
                  </div>
                </div>

                {importResult.generated_invites.length > 0 && (
                  <div className="rounded-xl border border-indigo-200 bg-indigo-50 p-3">
                    <p className="font-bold text-indigo-900 mb-1">Generated Enrollment Codes</p>
                    <div className="max-h-32 overflow-y-auto space-y-1 font-mono">
                      {importResult.generated_invites.map((inv) => (
                        <div key={inv.usn} className="flex justify-between">
                          <span>{inv.usn}</span>
                          <span className="font-bold">{inv.enrollment_code}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {importResult.errors.length > 0 && (
                  <div className="rounded-xl border border-red-200 bg-red-50 p-3">
                    <p className="font-bold text-red-900 mb-1">Row Validation Errors</p>
                    <div className="max-h-36 overflow-y-auto space-y-1">
                      {importResult.errors.map((err, i) => (
                        <p key={i} className="text-red-800">
                          Row {err.row_number} ({err.usn || 'N/A'}): {err.reason}
                        </p>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </Card>
        </div>
      )}
    </AdminLayout>
  )
}
