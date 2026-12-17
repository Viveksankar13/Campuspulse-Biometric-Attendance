import React, { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Building2, Plus, Trash2 } from 'lucide-react'
import { apiRequest, ApiError } from '@/api/client'
import { Badge, Button, Card, EmptyState, StatusAlert } from '@/components/common/ui'
import { AdminLayout } from '@/components/layout/AdminLayout'
import type { Department } from '@/types/api'

export function AdminDepartmentsPage() {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [description, setDescription] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [listFeedback, setListFeedback] = useState<{ tone: 'success' | 'danger'; msg: string } | null>(null)

  const deptsQuery = useQuery({
    queryKey: ['admin-departments'],
    queryFn: () => apiRequest<Department[]>('/admin/departments'),
  })

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await apiRequest('/admin/departments', {
        method: 'POST',
        body: JSON.stringify({ name, code, description: description || null }),
      })
      setName('')
      setCode('')
      setDescription('')
      await queryClient.invalidateQueries({ queryKey: ['admin-departments'] })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to create department.')
    } finally {
      setBusy(false)
    }
  }

  const toggleActive = async (d: Department) => {
    setListFeedback(null)
    await apiRequest(`/admin/departments/${d.id}`, {
      method: 'PUT',
      body: JSON.stringify({ is_active: !d.is_active }),
    })
    await queryClient.invalidateQueries({ queryKey: ['admin-departments'] })
  }

  const deleteDepartment = async (d: Department) => {
    if (!window.confirm(`Delete department "${d.name}" (${d.code})?`)) return
    setListFeedback(null)
    setBusy(true)
    try {
      const res = await apiRequest<{ message: string }>(`/admin/departments/${d.id}`, {
        method: 'DELETE',
      })
      setListFeedback({ tone: 'success', msg: res.message })
      await queryClient.invalidateQueries({ queryKey: ['admin-departments'] })
    } catch (err) {
      setListFeedback({
        tone: 'danger',
        msg: err instanceof ApiError ? err.message : 'Unable to delete department.',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <AdminLayout title="Departments" subtitle="Manage academic departments and codes">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="p-5 h-fit">
          <h2 className="text-sm font-bold text-slate-900 mb-4 flex items-center gap-2">
            <Plus className="h-4 w-4 text-indigo-600" />
            Add Department
          </h2>
          {error && (
            <div className="mb-3">
              <StatusAlert tone="danger" message={error} />
            </div>
          )}
          <form onSubmit={handleCreate} className="space-y-3">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Department Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Artificial Intelligence & ML"
                required
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Code</label>
              <input
                type="text"
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
                placeholder="AIML"
                required
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-mono"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Description</label>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={2}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <Button type="submit" loading={busy} className="w-full">
              Create Department
            </Button>
          </form>
        </Card>

        <Card className="p-5 lg:col-span-2">
          <h2 className="text-sm font-bold text-slate-900 mb-4 flex items-center gap-2">
            <Building2 className="h-4 w-4 text-indigo-600" />
            Registered Departments
          </h2>
          {listFeedback && (
            <div className="mb-3">
              <StatusAlert tone={listFeedback.tone} message={listFeedback.msg} />
            </div>
          )}
          {deptsQuery.data && deptsQuery.data.length > 0 ? (
            <div className="divide-y divide-slate-100">
              {deptsQuery.data.map((d) => (
                <div key={d.id} className="flex flex-wrap items-center justify-between py-3 gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded">
                        {d.code}
                      </span>
                      <p className="text-sm font-semibold text-slate-900">{d.name}</p>
                      <Badge tone={d.is_active ? 'success' : 'neutral'}>
                        {d.is_active ? 'Active' : 'Inactive'}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-500 mt-1">
                      {d.student_count} student(s){d.description ? ` · ${d.description}` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button size="sm" variant="outline" disabled={busy} onClick={() => toggleActive(d)}>
                      {d.is_active ? 'Disable' : 'Enable'}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy}
                      onClick={() => deleteDepartment(d)}
                      title="Delete department"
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
              title="No departments configured"
              description="Create your first academic department using the form."
            />
          )}
        </Card>
      </div>
    </AdminLayout>
  )
}
