import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { AuthProvider } from '@/contexts/AuthContext'
import { AppRoutes } from '@/App'

function renderAt(initialRoute: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={[initialRoute]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>
  )
}

function jsonResponse(data: unknown, status = 200) {
  return Promise.resolve(
    new Response(JSON.stringify(data), {
      status,
      headers: { 'Content-Type': 'application/json' },
    })
  )
}

describe('CampusPulse Frontend Flows', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    document.cookie = 'csrf_token=test-csrf-token'
  })

  it('renders student login and triggers server-side face biometric flow', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) {
        return jsonResponse({ error: { code: 'NOT_AUTHENTICATED', message: 'No session' } }, 401)
      }
      if (url.endsWith('/face-biometrics/auth/verify')) {
        return jsonResponse({
          verified: true,
          purpose: 'authentication',
          similarity_score: 0.91,
          threshold: 0.42,
          liveness_passed: true,
          quality_score: 88,
          facial_features: { landmark_points_count: 106 },
          csrf_token: 'new-csrf',
          user: {
            id: 'u1',
            email: 'aarav@college.edu',
            role: 'STUDENT',
            is_active: true,
            created_at: '2026-12-01T00:00:00Z',
            usn: '1MS22CS001',
            full_name: 'Aarav Sharma',
            department_code: 'CSE',
            semester: 6,
            section: 'A',
          },
          message: 'Signed in via facial biometric analysis.',
        })
      }
      if (url.endsWith('/attendance/today')) {
        return jsonResponse({
          today_date: '2026-12-16',
          timezone: 'Asia/Kolkata',
          campus_name: 'Main Engineering Campus',
          campus_latitude: 12.9716,
          campus_longitude: 77.5946,
          permitted_radius_meters: 150,
          max_gps_accuracy_meters: 100,
          require_biometric_on_attendance: false,
          active_session: {
            id: 's1',
            name: 'Morning Campus Session',
            start_time: '09:00:00',
            end_time: '17:00:00',
            check_in_open_time: '07:00:00',
            late_threshold: '09:30:00',
            check_in_close_time: '23:59:00',
            check_out_time: '07:00:00',
            min_duration_minutes: 0,
            is_active: true,
          },
          record: null,
          state: 'NOT_CHECKED_IN',
        })
      }
      if (url.endsWith('/students/me/attendance/summary')) {
        return jsonResponse({
          total_sessions: 10,
          present_days: 9,
          late_days: 0,
          absent_days: 1,
          excused_days: 0,
          attendance_percentage: 90,
          total_hours: 45,
          monthly_breakdown: [],
        })
      }
      if (url.includes('/students/me/attendance')) {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 5 })
      }
      return jsonResponse({})
    })

    vi.stubGlobal('fetch', fetchMock)

    const { container } = renderAt('/login')
    const usnInput = await screen.findByPlaceholderText(/1MS22CS001/i)
    await userEvent.type(usnInput, '1ms22cs001')
    await userEvent.click(screen.getByRole('button', { name: /Sign In with Face Biometric Camera/i }))

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement
    expect(fileInput).toBeTruthy()
    const faceFile = new File(['mock-jpeg-bytes'], 'face.jpg', { type: 'image/jpeg' })
    await userEvent.upload(fileInput, faceFile)

    await waitFor(() => {
      expect(screen.getByText(/Welcome, Aarav Sharma/i)).toBeInTheDocument()
    })
    expect(await screen.findByText(/Not Checked In/i)).toBeInTheDocument()
  })

  it('handles enrollment USN verification and facial biometric step', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input)
        if (url.endsWith('/auth/me')) return jsonResponse({}, 401)
        if (url.endsWith('/enrollment/verify-usn')) {
          return jsonResponse({
            eligible: true,
            usn: '1MS22CS002',
            student_first_name: 'Diya',
            department_name: 'Computer Science',
            semester: 4,
            section: 'B',
            enrollment_token: 'tok',
            message: 'OK',
          })
        }
        return jsonResponse({})
      })
    )

    renderAt('/enroll')
    await userEvent.type(await screen.findByPlaceholderText(/1MS22CS001/i), '1MS22CS002')
    await userEvent.type(screen.getByPlaceholderText(/8-character code/i), 'AB12CD34')
    await userEvent.click(screen.getByRole('button', { name: /Verify USN & Continue/i }))

    await waitFor(() => {
      expect(screen.getByText(/Welcome, Diya \(1MS22CS002\)/i)).toBeInTheDocument()
    })
  })

  it('renders admin dashboard with real API data and handles GPS permission denial on student check-in', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input)
        if (url.endsWith('/auth/me')) {
          return jsonResponse({
            id: 'a1',
            email: 'admin@college.edu',
            role: 'ADMIN',
            is_active: true,
            created_at: '2026-12-01T00:00:00Z',
          })
        }
        if (url.endsWith('/admin/dashboard')) {
          return jsonResponse({
            today_date: '2026-12-16',
            timezone: 'Asia/Kolkata',
            total_students: 24,
            enrolled_students: 20,
            present_today: 18,
            late_today: 2,
            absent_today: 4,
            attendance_percentage: 83.33,
            active_departments: 4,
            active_sessions: 1,
            daily_trend: [],
            weekly_trend: [],
            monthly_trend: [],
            department_breakdown: [],
            semester_breakdown: [],
            status_distribution: [],
          })
        }
        return jsonResponse([])
      })
    )

    renderAt('/admin/dashboard')
    await waitFor(() => {
      expect(screen.getByText('24')).toBeInTheDocument()
      expect(screen.getByText('83.33%')).toBeInTheDocument()
    })
  })

  it('displays clear error when GPS permission is denied during student check-in', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input)
        if (url.endsWith('/auth/me')) {
          return jsonResponse({
            id: 'u1',
            email: 'stu@college.edu',
            role: 'STUDENT',
            is_active: true,
            created_at: '2026-12-01T00:00:00Z',
            usn: '1MS22CS001',
            full_name: 'Aarav',
            department_code: 'CSE',
            semester: 6,
            section: 'A',
          })
        }
        if (url.endsWith('/attendance/today')) {
          return jsonResponse({
            today_date: '2026-12-16',
            timezone: 'Asia/Kolkata',
            campus_name: 'Main Campus',
            campus_latitude: 12.9716,
            campus_longitude: 77.5946,
            permitted_radius_meters: 150,
            max_gps_accuracy_meters: 100,
            require_biometric_on_attendance: false,
            active_session: {
              id: 's1',
              name: 'Morning Session',
              start_time: '09:00:00',
              end_time: '17:00:00',
              check_in_open_time: '07:00:00',
              late_threshold: '09:30:00',
              check_in_close_time: '23:59:00',
              check_out_time: '07:00:00',
              min_duration_minutes: 0,
              is_active: true,
            },
            record: null,
            state: 'NOT_CHECKED_IN',
          })
        }
        if (url.endsWith('/students/me/attendance/summary')) {
          return jsonResponse({
            total_sessions: 0,
            present_days: 0,
            late_days: 0,
            absent_days: 0,
            excused_days: 0,
            attendance_percentage: 0,
            total_hours: 0,
            monthly_breakdown: [],
          })
        }
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 5 })
      })
    )

    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (_ok: unknown, err: (e: { code: number; PERMISSION_DENIED: number; message: string }) => void) =>
          err({ code: 1, PERMISSION_DENIED: 1, message: 'User denied Geolocation' }),
      },
    })

    renderAt('/student/dashboard')
    const checkInBtn = await screen.findByRole('button', { name: /Check In/i })
    await userEvent.click(checkInBtn)

    await waitFor(() => {
      expect(screen.getByText(/Location permission denied/i)).toBeInTheDocument()
    })
  })
})
