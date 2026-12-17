import { useQuery } from '@tanstack/react-query'
import { Building2, GraduationCap, Mail, Phone, UserCheck } from 'lucide-react'
import { apiRequest } from '@/api/client'
import { Badge, Card } from '@/components/common/ui'
import { StudentLayout } from '@/components/layout/StudentLayout'
import type { StudentDetail } from '@/types/api'

export function StudentProfilePage() {
  const profileQuery = useQuery({
    queryKey: ['student-profile'],
    queryFn: () => apiRequest<StudentDetail>('/students/me'),
  })

  const s = profileQuery.data

  return (
    <StudentLayout>
      <div className="space-y-5">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Student Profile</h1>
          <p className="text-xs text-slate-500 mt-0.5">Official university roster details</p>
        </div>

        {s && (
          <Card className="p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-4">
              <div>
                <h2 className="text-lg font-bold text-slate-900">{s.full_name}</h2>
                <p className="text-sm font-mono font-semibold text-indigo-600">{s.usn}</p>
              </div>
              <Badge tone={s.enrollment_status === 'ENROLLED' ? 'success' : 'warning'}>
                {s.enrollment_status}
              </Badge>
            </div>

            <div className="space-y-3 text-sm">
              <div className="flex items-center gap-3 text-slate-700">
                <Building2 className="h-4 w-4 text-slate-400" />
                <span>
                  {s.department.name} ({s.department.code})
                </span>
              </div>
              <div className="flex items-center gap-3 text-slate-700">
                <GraduationCap className="h-4 w-4 text-slate-400" />
                <span>
                  Semester {s.semester} · Section {s.section} · {s.academic_year}
                </span>
              </div>
              <div className="flex items-center gap-3 text-slate-700">
                <Mail className="h-4 w-4 text-slate-400" />
                <span>{s.email}</span>
              </div>
              <div className="flex items-center gap-3 text-slate-700">
                <Phone className="h-4 w-4 text-slate-400" />
                <span>{s.phone}</span>
              </div>
              <div className="flex items-center gap-3 text-slate-700">
                <UserCheck className="h-4 w-4 text-slate-400" />
                <span>{s.face_profile_count} active facial biometric profile(s)</span>
              </div>
            </div>
          </Card>
        )}
      </div>
    </StudentLayout>
  )
}
