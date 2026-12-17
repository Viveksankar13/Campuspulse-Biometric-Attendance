export type UserRole = 'ADMIN' | 'STUDENT'
export type EnrollmentStatus = 'PENDING' | 'ENROLLED' | 'SUSPENDED'
export type AttendanceStatus = 'PRESENT' | 'LATE' | 'ABSENT' | 'EXCUSED'

export interface UserProfile {
  id: string
  email: string
  role: UserRole
  is_active: boolean
  created_at: string
  usn?: string | null
  full_name?: string | null
  department_name?: string | null
  department_code?: string | null
  semester?: number | null
  section?: string | null
  enrollment_status?: EnrollmentStatus | null
}

export interface AuthSessionResponse {
  user: UserProfile
  csrf_token: string
  message: string
}

export interface VerifyUsnResponse {
  eligible: boolean
  usn: string
  student_first_name: string
  department_name: string
  semester: number
  section: string
  enrollment_token: string
  message: string
}

export interface DepartmentSummary {
  id: string
  name: string
  code: string
}

export interface StudentDetail {
  id: string
  user_id: string
  usn: string
  full_name: string
  email: string
  phone: string
  department: DepartmentSummary
  semester: number
  section: string
  academic_year: string
  enrollment_status: EnrollmentStatus
  is_active: boolean
  face_profile_count: number
  created_at: string
  updated_at: string
}

export interface FaceBiometricProfile {
  id: string
  student_id: string
  device_label: string | null
  model_version: string
  quality_score: number
  facial_features: Record<string, unknown>
  is_primary: boolean
  image_url: string
  created_at: string
  last_used_at: string | null
  revoked_at: string | null
  revoked_reason: string | null
}

export interface AdminFaceProfileItem extends FaceBiometricProfile {
  usn: string
  student_name: string
  department_code: string
}

export interface FaceAuthVerifyResponse {
  verified: boolean
  purpose: 'authentication' | 'step_up'
  similarity_score: number
  threshold: number
  liveness_passed: boolean
  quality_score: number
  facial_features: Record<string, unknown>
  user?: UserProfile | null
  csrf_token?: string | null
  step_up_token?: string | null
  message: string
}

export interface AttendanceSessionInfo {
  id: string
  name: string
  start_time: string
  end_time: string
  check_in_open_time: string
  late_threshold: string
  check_in_close_time: string
  check_out_time: string
  min_duration_minutes: number
  is_active: boolean
}

export interface AttendanceRecord {
  id: string
  student_id: string
  usn?: string | null
  student_name?: string | null
  department_code?: string | null
  attendance_session_id: string
  session_name: string
  attendance_date: string
  check_in_at: string | null
  check_out_at: string | null
  attendance_status: AttendanceStatus
  check_in_latitude?: number | null
  check_in_longitude?: number | null
  check_in_accuracy?: number | null
  check_in_distance_meters?: number | null
  check_out_latitude?: number | null
  check_out_longitude?: number | null
  check_out_accuracy?: number | null
  check_out_distance_meters?: number | null
  duration_minutes: number | null
  correction_reason?: string | null
  created_at: string
  updated_at: string
}

export interface TodayAttendanceStatus {
  today_date: string
  timezone: string
  campus_name: string
  campus_latitude: number
  campus_longitude: number
  permitted_radius_meters: number
  max_gps_accuracy_meters: number
  require_biometric_on_attendance: boolean
  require_gps_on_attendance?: boolean
  active_session: AttendanceSessionInfo | null
  available_sessions?: AttendanceSessionInfo[]
  record: AttendanceRecord | null
  state: 'NO_ACTIVE_SESSION' | 'NOT_CHECKED_IN' | 'CHECKED_IN' | 'COMPLETED'
}

export interface StudentAttendanceSummary {
  total_sessions: number
  present_days: number
  late_days: number
  absent_days: number
  excused_days: number
  attendance_percentage: number
  total_hours: number
  monthly_breakdown: Array<{
    month: string
    present: number
    late: number
    absent: number
    excused: number
    total: number
    percentage: number
  }>
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface Department {
  id: string
  name: string
  code: string
  description: string | null
  is_active: boolean
  student_count: number
  created_at: string
}

export interface AttendanceSessionAdmin extends AttendanceSessionInfo {
  department_id: string | null
  department_code: string | null
  semester: number | null
  section: string | null
  session_date: string | null
  created_at: string
}

export interface CampusSettings {
  id: string
  campus_name: string
  latitude: number
  longitude: number
  permitted_radius: number
  max_gps_accuracy: number
  max_location_age_seconds: number
  require_biometric_on_attendance: boolean
  require_gps_on_attendance?: boolean
  allow_check_out_outside_geofence: boolean
  timezone: string
  updated_at: string
}

export interface DashboardOverview {
  today_date: string
  timezone: string
  total_students: number
  enrolled_students: number
  present_today: number
  late_today: number
  absent_today: number
  attendance_percentage: number
  active_departments: number
  active_sessions: number
  daily_trend: Array<{ date: string; present: number; late: number; absent: number }>
  weekly_trend: Array<{ week: string; present: number; late: number; absent: number }>
  monthly_trend: Array<{ month: string; present: number; late: number; absent: number }>
  department_breakdown: Array<{
    department: string
    total: number
    present: number
    late: number
    absent: number
  }>
  semester_breakdown: Array<{
    semester: string
    total: number
    present: number
    late: number
    absent: number
  }>
  status_distribution: Array<{ name: string; value: number; color: string }>
}

export interface StudentImportResult {
  total_rows: number
  imported_count: number
  failed_count: number
  duplicate_usns: string[]
  errors: Array<{ row_number: number; usn: string | null; reason: string }>
  generated_invites: Array<{ usn: string; enrollment_code: string }>
}

export interface FaceBiometricProfile {
  id: string
  student_id: string
  device_label: string | null
  model_version: string
  quality_score: number
  facial_features: Record<string, unknown>
  is_primary: boolean
  image_url: string
  created_at: string
  last_used_at: string | null
  revoked_at: string | null
  revoked_reason: string | null
}

export interface AdminFaceProfileItem extends FaceBiometricProfile {
  usn: string
  student_name: string
  department_code: string
}

export interface FaceAuthVerifyResponse {
  verified: boolean
  purpose: 'authentication' | 'step_up'
  similarity_score: number
  threshold: number
  liveness_passed: boolean
  quality_score: number
  facial_features: Record<string, unknown>
  user?: UserProfile | null
  csrf_token?: string | null
  step_up_token?: string | null
  message: string
}

export interface AuditLogItem {
  id: string
  actor_user_id: string | null
  actor_email: string | null
  action: string
  entity_type: string
  entity_id: string | null
  ip_address: string | null
  details: Record<string, unknown> | null
  created_at: string
}

export interface ReportResponse {
  summary: {
    report_type: string
    college_name: string
    generated_at: string
    date_from: string
    date_to: string
    total_rows: number
    present_count: number
    late_count: number
    absent_count: number
    excused_count: number
    overall_attendance_percentage: number
  }
  rows: Array<{
    usn: string
    student_name: string
    department_code: string
    semester: number
    section: string
    attendance_date?: string | null
    session_name?: string | null
    status?: string | null
    check_in_at?: string | null
    check_out_at?: string | null
    duration_minutes?: number | null
    present_count?: number | null
    late_count?: number | null
    absent_count?: number | null
    total_sessions?: number | null
    attendance_percentage?: number | null
  }>
}
