import React from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '@/contexts/AuthContext'
import type { UserRole } from '@/types/api'

export function ProtectedRoute({
  role,
  children,
}: {
  role: UserRole
  children: React.ReactNode
}) {
  const { user, isLoading } = useAuth()

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-sm text-slate-500">
        Verifying session...
      </div>
    )
  }

  if (!user) {
    return <Navigate to={role === 'ADMIN' ? '/admin/login' : '/login'} replace />
  }

  if (user.role !== role) {
    return <Navigate to={user.role === 'ADMIN' ? '/admin/dashboard' : '/student/dashboard'} replace />
  }

  return <>{children}</>
}
