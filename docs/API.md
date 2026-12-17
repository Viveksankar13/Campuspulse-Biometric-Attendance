# REST API Reference (`/api/v1`)

Interactive OpenAPI/Swagger documentation is also served by FastAPI at `/api/docs` when running locally.

## Authentication & Security Model

- Browser clients authenticate via `HttpOnly` JWT session cookies (`access_token`) paired with a double-submit CSRF cookie (`csrf_token`) and `X-CSRF-Token` request header on all state-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`).
- API clients may alternatively pass `Authorization: Bearer <jwt>`.
- All error responses use a consistent structure:
  ```json
  {
    "error": {
      "code": "ERROR_CODE",
      "message": "Human-readable explanation"
    }
  }
  ```

## Endpoints

### Health
- `GET /health` — Verifies application health and executes `SELECT 1` against PostgreSQL.

### Authentication
- `GET /api/v1/auth/csrf` — Issues/returns a CSRF token cookie.
- `POST /api/v1/auth/admin/login` — Authenticates an administrator (`email`, `password` verified with Argon2id).
- `POST /api/v1/auth/logout` — Clears session/CSRF cookies and records an audit log.
- `GET /api/v1/auth/me` — Returns the currently authenticated admin or student profile.

### Student Enrollment (One-Time Code + Anti-Enumeration)
- `POST /api/v1/enrollment/verify-usn` — Verifies `{ usn, enrollment_code }` against `PENDING` active roster records without exposing PII on invalid lookups. Sets an `HttpOnly` enrollment session token.
- `POST /api/v1/enrollment/complete` — Finalizes enrollment after at least one active facial biometric profile is registered, invalidates the one-time code, and creates an authenticated student session.

### Server-Side Facial Biometrics
- `POST /api/v1/face-biometrics/enroll` — Captures/uploads a student's facial image, validates pose & quality with YuNet + 2d106det, extracts a 512-D ArcFace embedding, and stores the encrypted/hashed profile + JPEG.
- `POST /api/v1/face-biometrics/verify` — Verifies a live camera capture against enrolled embeddings (`purpose: authentication` issues a session cookie; `purpose: step_up` issues a short-lived `step_up_token`).
- `GET /api/v1/face-biometrics/me` — Lists the signed-in student's registered facial biometric profiles.
- `GET /api/v1/face-biometrics/{profile_id}/image` — Serves the stored normalized facial biometric JPEG.
- `DELETE /api/v1/face-biometrics/{profile_id}` — Revokes a secondary facial profile (protects the last active facial profile from accidental lockout).

### Student Self-Service
- `GET /api/v1/students/me` — Returns full student roster details and active facial biometric profile count.
- `GET /api/v1/students/me/attendance` — Paginated attendance history (`date_from`, `date_to`, `page`, `page_size`).
- `GET /api/v1/students/me/attendance/summary` — Attendance counts, percentage, total hours, and monthly breakdown.

### Attendance Engine (GPS Geofencing + Step-Up Biometrics)
- `GET /api/v1/attendance/today` — Returns today's college date/timezone, campus geofence config, active schedule, and current check-in/out state.
- `POST /api/v1/attendance/check-in` — Validates step-up biometric token (if enabled), GPS bounds/accuracy/freshness/Haversine distance, active schedule window, and duplicate constraint.
- `POST /api/v1/attendance/check-out` — Validates step-up biometric token, GPS rules, active check-in existence, minimum duration, and records server UTC check-out + duration.
- `GET /api/v1/attendance/history` — Alias to paginated student attendance history.

### Administration (`role == ADMIN` required)
- `GET /api/v1/admin/dashboard` — Live PostgreSQL dashboard KPIs and daily/weekly/monthly/department/semester chart datasets.
- `GET/POST/PUT/DELETE /api/v1/admin/departments` — Department CRUD.
- `GET/POST/PUT/DELETE /api/v1/admin/students` — Student roster CRUD, search by USN, filters, pagination, and deactivation.
- `POST /api/v1/admin/students/{student_id}/regenerate-invite` — Generates a fresh 8-character one-time enrollment code.
- `POST /api/v1/admin/students/import` — Bulk `.csv` / `.xlsx` import with row-by-row validation report.
- `GET /api/v1/admin/attendance` — Filtered, paginated attendance monitoring.
- `PATCH /api/v1/admin/attendance/{record_id}` — Audited attendance status/time correction.
- `GET/POST/PUT/DELETE /api/v1/admin/sessions` — Attendance schedule rules CRUD.
- `GET/PUT /api/v1/admin/campus-settings` — Campus coordinates, radius, GPS accuracy, and biometric policy.
- `GET/DELETE /api/v1/admin/face-biometrics` — Inspect stored student facial photos, feature metrics, and revoke compromised profiles.
- `GET /api/v1/admin/reports` — Generate Daily, Weekly, Monthly, Student, Department, Semester, Absent, Late, and Percentage reports.
- `POST /api/v1/admin/reports/export` — Stream `.csv`, `.xlsx`, or `.pdf` report files.
- `GET /api/v1/admin/audit-logs` — Paginated security & administrative audit log.
