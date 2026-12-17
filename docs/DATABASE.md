# PostgreSQL Database Architecture

Primary database: **PostgreSQL** (`attendance_db` for application, `attendance_test_db` for automated pytest runs).
ORM & Migrations: **SQLAlchemy 2.0 (async `asyncpg`) + Alembic (`psycopg`)**.

## Core Tables & Relationships

| Table | Primary Key | Key Columns & Constraints |
|---|---|---|
| `users` | `id` (UUID) | `email` (unique), `password_hash` (Argon2id for admins, `NULL` for students), `role` (`ADMIN`/`STUDENT`), `is_active` |
| `departments` | `id` (UUID) | `name` (unique), `code` (unique uppercase), `is_active` |
| `students` | `id` (UUID) | `user_id` (unique FK -> `users.id`), `usn` (unique uppercase), `department_id` (FK -> `departments.id`), `semester` (1..12), `section`, `academic_year`, `enrollment_status` (`PENDING`/`ENROLLED`/`SUSPENDED`), `enrollment_code_hash`, `enrollment_code_expires_at` |
| `face_biometric_profiles` | `id` (UUID) | `student_id` (FK -> `students.id`), `embedding_vector` (`JSON` 512-D), `facial_features` (`JSON`), `quality_score`, `image_path`, `image_sha256`, `model_version`, `is_primary`, `revoked_at` |
| `campus_settings` | `id` (UUID) | `campus_name`, `latitude`, `longitude`, `permitted_radius` (m), `max_gps_accuracy` (m), `max_location_age_seconds`, `require_biometric_on_attendance`, `require_gps_on_attendance`, `allow_check_out_outside_geofence`, `timezone` (`Asia/Kolkata`) |
| `attendance_sessions` | `id` (UUID) | `name`, nullable `department_id`, `semester`, `section`, `session_date` (nullable = recurring daily), `start_time`, `end_time`, `check_in_open_time`, `late_threshold`, `check_in_close_time`, `check_out_time`, `min_duration_minutes`, `is_active` |
| `attendance_records` | `id` (UUID) | `student_id`, `attendance_session_id`, `attendance_date`, `UniqueConstraint(student_id, attendance_session_id, attendance_date)`, server UTC `check_in_at`/`check_out_at`, `attendance_status` (`PRESENT`/`LATE`/`ABSENT`/`EXCUSED`), GPS lat/lon/accuracy/distance, `duration_minutes`, `correction_reason` |
| `audit_logs` | `id` (UUID) | `actor_user_id`, `action`, `entity_type`, `entity_id`, `ip_address`, `details` (`JSON`), `created_at` |

## Data Integrity & Privacy

- **Server-Side Biometric Integrity**: Normalized face JPEGs are SHA-256 hashed (`image_sha256`), paired with 512-dimensional ArcFace embeddings and 106-landmark facial geometry metrics (`facial_features`).
- **Duplicate & Race Protection**: `UniqueConstraint` + row locking (`SELECT ... FOR UPDATE`) prevents duplicate check-ins and check-outs.
- **Timestamps**: Stored in UTC (`TIMESTAMPTZ`) and converted to the configured college timezone (`Asia/Kolkata` by default) for schedule windows, attendance dates, and exported reports.
