import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from '@/contexts/AuthContext'
import { ProtectedRoute } from '@/routes/ProtectedRoute'
import { StudentLoginPage } from '@/pages/auth/StudentLoginPage'
import { EnrollmentPage } from '@/pages/auth/EnrollmentPage'
import { AdminLoginPage } from '@/pages/auth/AdminLoginPage'
import { StudentDashboardPage } from '@/pages/student/StudentDashboardPage'
import { StudentAttendancePage } from '@/pages/student/StudentAttendancePage'
import { StudentHistoryPage } from '@/pages/student/StudentHistoryPage'
import { StudentProfilePage } from '@/pages/student/StudentProfilePage'
import { StudentSecurityPage } from '@/pages/student/StudentSecurityPage'
import { AdminDashboardPage } from '@/pages/admin/AdminDashboardPage'
import { AdminStudentsPage } from '@/pages/admin/AdminStudentsPage'
import { AdminDepartmentsPage } from '@/pages/admin/AdminDepartmentsPage'
import { AdminAttendancePage } from '@/pages/admin/AdminAttendancePage'
import { AdminSessionsPage } from '@/pages/admin/AdminSessionsPage'
import { AdminCampusSettingsPage } from '@/pages/admin/AdminCampusSettingsPage'
import { AdminReportsPage } from '@/pages/admin/AdminReportsPage'
import { AdminCredentialsPage } from '@/pages/admin/AdminCredentialsPage'
import { AdminAuditLogsPage } from '@/pages/admin/AdminAuditLogsPage'
import { AdminProfilePage } from '@/pages/admin/AdminProfilePage'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
})

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/login" replace />} />
      <Route path="/login" element={<StudentLoginPage />} />
      <Route path="/enroll" element={<EnrollmentPage />} />
      <Route path="/admin/login" element={<AdminLoginPage />} />

      {/* Student Mobile PWA Routes */}
      <Route
        path="/student/dashboard"
        element={
          <ProtectedRoute role="STUDENT">
            <StudentDashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/student/attendance"
        element={
          <ProtectedRoute role="STUDENT">
            <StudentAttendancePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/student/history"
        element={
          <ProtectedRoute role="STUDENT">
            <StudentHistoryPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/student/profile"
        element={
          <ProtectedRoute role="STUDENT">
            <StudentProfilePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/student/security"
        element={
          <ProtectedRoute role="STUDENT">
            <StudentSecurityPage />
          </ProtectedRoute>
        }
      />

      {/* Administrator Web Dashboard Routes */}
      <Route
        path="/admin/dashboard"
        element={
          <ProtectedRoute role="ADMIN">
            <AdminDashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/students"
        element={
          <ProtectedRoute role="ADMIN">
            <AdminStudentsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/departments"
        element={
          <ProtectedRoute role="ADMIN">
            <AdminDepartmentsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/attendance"
        element={
          <ProtectedRoute role="ADMIN">
            <AdminAttendancePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/sessions"
        element={
          <ProtectedRoute role="ADMIN">
            <AdminSessionsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/campus-settings"
        element={
          <ProtectedRoute role="ADMIN">
            <AdminCampusSettingsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/reports"
        element={
          <ProtectedRoute role="ADMIN">
            <AdminReportsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/credentials"
        element={
          <ProtectedRoute role="ADMIN">
            <AdminCredentialsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/audit-logs"
        element={
          <ProtectedRoute role="ADMIN">
            <AdminAuditLogsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/profile"
        element={
          <ProtectedRoute role="ADMIN">
            <AdminProfilePage />
          </ProtectedRoute>
        }
      />

      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  )
}
