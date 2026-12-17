import React from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import {
  CalendarCheck,
  Clock,
  LayoutDashboard,
  LogOut,
  ScanFace,
  ShieldCheck,
  User,
} from 'lucide-react'
import { useAuth } from '@/contexts/AuthContext'
import { cn } from '@/components/common/ui'

export function StudentLayout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  const navItems = [
    { to: '/student/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/student/attendance', label: 'Attendance', icon: CalendarCheck },
    { to: '/student/history', label: 'History', icon: Clock },
    { to: '/student/profile', label: 'Profile', icon: User },
    { to: '/student/security', label: 'Security', icon: ShieldCheck },
  ]

  return (
    <div className="min-h-dvh bg-slate-50 text-slate-900 flex flex-col">
      <header className="sticky top-0 z-30 bg-slate-900 text-white shadow-md">
        <div className="mx-auto flex h-14 max-w-2xl items-center justify-between gap-3 px-4">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-indigo-600 shadow-inner">
              <ScanFace className="h-5 w-5 text-white" />
            </div>
            <div className="min-w-0">
              <p className="text-sm font-bold leading-tight tracking-tight text-white truncate">
                CampusPulse
              </p>
              <p className="text-[11px] text-slate-300 leading-tight truncate">
                {user?.usn || 'Student Portal'}
              </p>
            </div>
          </div>
          <button
            onClick={handleLogout}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700 transition cursor-pointer"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Logout</span>
          </button>
        </div>
      </header>

      <main className="mx-auto w-full max-w-2xl flex-1 px-4 pt-4 pb-24">
        {children}
      </main>

      <nav className="fixed bottom-0 inset-x-0 z-30 border-t border-slate-200 bg-white/95 backdrop-blur-md safe-bottom">
        <div className="mx-auto grid max-w-2xl grid-cols-5">
          {navItems.map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    'flex flex-col items-center justify-center py-2.5 text-[11px] font-medium transition-colors',
                    isActive ? 'text-indigo-600' : 'text-slate-500 hover:text-slate-900'
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    <div
                      className={cn(
                        'mb-0.5 rounded-xl px-2.5 py-1 transition-colors',
                        isActive ? 'bg-indigo-50' : ''
                      )}
                    >
                      <Icon className="h-4 w-4" />
                    </div>
                    <span>{item.label}</span>
                  </>
                )}
              </NavLink>
            )
          })}
        </div>
      </nav>
    </div>
  )
}
