import { ShieldCheck } from 'lucide-react'
import { Badge, Card } from '@/components/common/ui'
import { AdminLayout } from '@/components/layout/AdminLayout'
import { useAuth } from '@/contexts/AuthContext'

export function AdminProfilePage() {
  const { user } = useAuth()

  return (
    <AdminLayout title="Administrator Profile" subtitle="Session & security account summary">
      <Card className="max-w-lg p-6 space-y-4">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <h2 className="text-base font-bold text-slate-900">{user?.email}</h2>
            <div className="mt-1 flex items-center gap-2">
              <Badge tone="indigo">{user?.role}</Badge>
              <Badge tone={user?.is_active ? 'success' : 'danger'}>
                {user?.is_active ? 'Active' : 'Disabled'}
              </Badge>
            </div>
          </div>
        </div>
        <div className="border-t border-slate-100 pt-4 text-xs text-slate-600 space-y-1.5">
          <p>User ID: <span className="font-mono">{user?.id}</span></p>
          <p>Created: {user?.created_at ? new Date(user.created_at).toLocaleString() : '-'}</p>
          <p>Authentication: Argon2id password + HttpOnly JWT + CSRF double-submit protection</p>
        </div>
      </Card>
    </AdminLayout>
  )
}
