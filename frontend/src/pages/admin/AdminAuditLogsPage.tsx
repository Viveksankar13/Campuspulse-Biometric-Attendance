import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ScrollText } from 'lucide-react'
import { apiRequest } from '@/api/client'
import { Badge, Button, Card, EmptyState } from '@/components/common/ui'
import { AdminLayout } from '@/components/layout/AdminLayout'
import type { AuditLogItem, PaginatedResponse } from '@/types/api'

export function AdminAuditLogsPage() {
  const [actionFilter, setActionFilter] = useState('')
  const [page, setPage] = useState(1)

  const params = new URLSearchParams({ page: String(page), page_size: '25' })
  if (actionFilter.trim()) params.set('action', actionFilter.trim())

  const logsQuery = useQuery({
    queryKey: ['admin-audit-logs', page, actionFilter],
    queryFn: () =>
      apiRequest<PaginatedResponse<AuditLogItem>>(`/admin/audit-logs?${params.toString()}`),
  })

  const totalPages = logsQuery.data ? Math.max(1, Math.ceil(logsQuery.data.total / 25)) : 1

  return (
    <AdminLayout
      title="Audit Logs"
      subtitle="Immutable trail of authentication, enrollment, attendance & security events"
    >
      <div className="space-y-5">
        <Card className="p-4">
          <input
            type="text"
            placeholder="Filter by action (e.g. CHECK_IN, LOGIN, REVOKED)..."
            value={actionFilter}
            onChange={(e) => { setActionFilter(e.target.value); setPage(1) }}
            className="w-full max-w-md rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
          />
        </Card>

        <Card className="overflow-hidden">
          {logsQuery.data && logsQuery.data.items.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Actor</th>
                    <th className="px-4 py-3">Entity</th>
                    <th className="px-4 py-3">IP</th>
                    <th className="px-4 py-3">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {logsQuery.data.items.map((log) => (
                    <tr key={log.id}>
                      <td className="px-4 py-3 whitespace-nowrap text-slate-500">
                        {new Date(log.created_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={log.action.includes('FAILED') || log.action.includes('REJECTED') ? 'danger' : 'indigo'}>
                          {log.action}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-slate-700">{log.actor_email || 'System / Anonymous'}</td>
                      <td className="px-4 py-3 text-slate-600">
                        {log.entity_type} {log.entity_id ? `(${log.entity_id.slice(0, 12)})` : ''}
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-500">{log.ip_address || '-'}</td>
                      <td className="px-4 py-3 font-mono text-slate-600 max-w-xs truncate">
                        {log.details ? JSON.stringify(log.details) : '-'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6">
              <EmptyState
                icon={<ScrollText className="h-6 w-6" />}
                title="No audit events"
                description="Security and administrative events will appear here."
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
    </AdminLayout>
  )
}
