import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { MapPin, ShieldCheck } from 'lucide-react'
import { apiRequest } from '@/api/client'
import { AttendanceActionCard } from '@/components/attendance/AttendanceActionCard'
import { Card } from '@/components/common/ui'
import { StudentLayout } from '@/components/layout/StudentLayout'
import { useAuth } from '@/contexts/AuthContext'
import type { TodayAttendanceStatus } from '@/types/api'

export function StudentAttendancePage() {
  const { user } = useAuth()
  const [selectedSessionId, setSelectedSessionId] = useState<string | undefined>(undefined)
  const todayQuery = useQuery({
    queryKey: ['attendance-today', selectedSessionId ?? 'default'],
    queryFn: () =>
      apiRequest<TodayAttendanceStatus>(
        selectedSessionId
          ? `/attendance/today?session_id=${encodeURIComponent(selectedSessionId)}`
          : '/attendance/today'
      ),
  })

  return (
    <StudentLayout>
      <div className="space-y-5">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Campus Attendance</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Select your active session, verify biometric identity, and mark campus attendance
          </p>
        </div>

        {todayQuery.data && user?.usn && (
          <AttendanceActionCard
            statusData={todayQuery.data}
            studentUsn={user.usn}
            selectedSessionId={selectedSessionId}
            onSelectSession={setSelectedSessionId}
          />
        )}

        {todayQuery.data && (
          <Card className="p-5 space-y-3">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <MapPin className="h-4 w-4 text-indigo-600" />
              Geofence Rules ({todayQuery.data.campus_name})
            </h2>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-xl bg-slate-50 p-3 border border-slate-100">
                <p className="text-slate-500">Permitted Radius</p>
                <p className="mt-1 font-bold text-slate-900">
                  {Math.round(todayQuery.data.permitted_radius_meters)} metres
                </p>
              </div>
              <div className="rounded-xl bg-slate-50 p-3 border border-slate-100">
                <p className="text-slate-500">Max GPS Accuracy</p>
                <p className="mt-1 font-bold text-slate-900">
                  ±{Math.round(todayQuery.data.max_gps_accuracy_meters)} metres
                </p>
              </div>
            </div>
            <p className="text-xs text-slate-500 flex items-start gap-2 pt-1">
              <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
              <span>
                Your location is read only at the moment you tap Check In or Check Out.
                Continuous background tracking is never performed.
              </span>
            </p>
          </Card>
        )}
      </div>
    </StudentLayout>
  )
}
