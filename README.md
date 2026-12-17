---
title: CampusPulse Biometric Attendance
emoji: 🎓
colorFrom: indigo
colorTo: slate
sdk: docker
app_port: 7860
---

# CampusPulse — College Biometric Attendance Management System

A full-stack, production-oriented **College Biometric Attendance Management System** enabling students to authenticate using **Server-Side Facial Feature Biometrics (YuNet + 2d106det + ArcFace w600k_r50)** and mark attendance verified by **GPS Campus Geofencing**, backed by **PostgreSQL**, **FastAPI**, and a responsive **React + TypeScript PWA & Admin Dashboard**.

---

## Key Features

- **Server-Side Facial Feature Biometrics**: Captures student face photos via browser/mobile camera and analyzes 106 facial landmarks, head pose, quality, and 512-dimensional ArcFace embeddings server-side using ONNX Runtime + OpenCV.
- **Anti-USN-Enumeration Enrollment**: Administrators issue one-time enrollment codes for `PENDING` students; public USN lookups never leak student PII.
- **GPS Campus Geofencing**: Independent backend validation of latitude/longitude bounds, GPS accuracy threshold, reading freshness, and Haversine distance against configurable campus radius.
- **Transactional Attendance Engine**: Schedule windows, late thresholds, minimum attendance duration, UTC storage with college timezone (`Asia/Kolkata`) display, and database unique constraints preventing duplicate check-ins/check-outs.
- **Student Mobile PWA**: Installable iPhone-friendly web app (`vite-plugin-pwa`) with `NetworkOnly` policy for all `/api/*` endpoints, safe-area-inset support, step-up facial biometric check-in/out, history, profile, and biometric photo management.
- **Administrator Web Dashboard**: Real-time PostgreSQL analytics with Recharts visualizations, Student CRUD, CSV/Excel bulk import with row-level validation, Department & Schedule management, Campus Geofence config, CSV/XLSX/PDF report exports, Biometric Profile inspection/revocation, and Audit Logs.

---

## Project Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── api/routes/       # auth, enrollment, face_biometrics, students, attendance, admin
│   │   ├── core/             # config, security (Argon2, JWT, HMAC), cookies, exceptions
│   │   ├── database/         # SQLAlchemy 2.0 async engine & session
│   │   ├── middleware/       # Sliding-window rate limiter
│   │   ├── models/           # 8 PostgreSQL models (UUID PKs)
│   │   ├── schemas/          # Pydantic v2 request/response contracts
│   │   ├── services/         # Face Biometric ONNX engine, attendance, reporting/exports, admin, audit
│   │   └── utils/            # Haversine geofencing & USN normalization
│   ├── migrations/           # Alembic migrations
│   ├── tests/                # Pytest + HTTPX automated integration tests
│   └── requirements.txt
├── frontend/
│   ├── public/icons/         # PWA & Apple touch icons
│   ├── src/
│   │   ├── api/              # Cookie + CSRF-aware fetch client
│   │   ├── components/       # UI primitives, Student/Admin layouts, Face camera, Attendance card
│   │   ├── contexts/         # AuthContext
│   │   ├── pages/            # Auth, Student PWA, and Admin Dashboard pages
│   │   ├── utils/            # Geolocation helper
│   │   └── __tests__/        # Vitest + React Testing Library suite
│   └── vite.config.ts        # Vite + Tailwind v4 + PWA + /api single-origin proxy
├── docker/                   # Dockerfiles & Nginx single-origin proxy config
├── scripts/                  # Windows PowerShell helpers & admin bootstrap
├── docs/                     # API, Database, iPhone/ngrok & Deployment guides
├── .env.example
└── docker-compose.yml
```

---

## Exact Installation & Startup Commands (Windows PowerShell)

### 1. Prerequisites
- Python 3.11+ (tested on Python 3.12.5)
- Node.js 20+ and npm (tested on Node v24.21.0 / npm 10.8.0)
- PostgreSQL 16+ (or Docker Desktop)
- ngrok (for real iPhone Safari HTTPS testing)

### 2. Environment Setup
```powershell
Copy-Item .env.example .env
# Edit .env and set a strong JWT_SECRET_KEY and ADMIN_BOOTSTRAP_PASSWORD
```

### 3. Install Backend & Frontend Dependencies
```powershell
# Backend (using uv or python -m venv)
python -m venv backend\.venv
backend\.venv\Scripts\pip install -r backend\requirements.txt

# Frontend
Push-Location frontend
npm install
Pop-Location
```

### 4. Start PostgreSQL & Run Migrations
```powershell
# Option A: Local PostgreSQL 18 helper script
.\scripts\start-postgres.ps1

# Option B: Docker Compose PostgreSQL only
docker compose up -d postgres

# Apply Alembic migrations
Push-Location backend
.\.venv\Scripts\alembic.exe upgrade head
Pop-Location
```

### 5. Bootstrap Initial Administrator & Campus Defaults
```powershell
backend\.venv\Scripts\python.exe scripts\bootstrap_admin.py
```
This creates the initial admin account using `ADMIN_BOOTSTRAP_EMAIL` and `ADMIN_BOOTSTRAP_PASSWORD` from `.env`, seeds default departments (`CSE`, `ISE`, `ECE`, `ME`), campus settings, and a default attendance session.

### 6. Start Backend & Frontend
```powershell
# Terminal 1: FastAPI backend (http://127.0.0.1:8000)
.\scripts\start-backend.ps1

# Terminal 2: React + Vite frontend (http://localhost:5173)
.\scripts\start-frontend.ps1
```
Open:
- **Student Portal**: `http://localhost:5173/login`
- **Admin Dashboard**: `http://localhost:5173/admin/login`
- **API Docs**: `http://127.0.0.1:8000/api/docs`

### 7. Run Automated Tests & Production Build
```powershell
# Backend integration tests (uses attendance_test_db)
Push-Location backend
.\.venv\Scripts\pytest.exe -v
Pop-Location

# Frontend unit/component tests
Push-Location frontend
npm test
npm run build
Pop-Location
```

### 8. Run ngrok for Real iPhone Testing
```powershell
# Terminal 3: Start ngrok tunnel to Vite single origin
ngrok http 5173

# Update .env for the ngrok hostname and restart FastAPI backend
.\scripts\configure-ngrok.ps1 -NgrokHost "<your-subdomain>.ngrok-free.app"
```
See [docs/IPHONE_AND_NGROK_GUIDE.md](docs/IPHONE_AND_NGROK_GUIDE.md) for the complete iPhone Safari Face ID / Touch ID and GPS checklist.

---

## Documentation

- [API Documentation](docs/API.md)
- [Database Architecture](docs/DATABASE.md)
- [iPhone Safari & ngrok Guide](docs/IPHONE_AND_NGROK_GUIDE.md)
- [Production Deployment Guide](docs/DEPLOYMENT.md)
