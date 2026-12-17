# Production Deployment Guide

## 1. Environment Configuration

Copy `.env.example` to `.env` and configure production-grade values:
- Generate a 64+ character random `JWT_SECRET_KEY`:
  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
- Set `ENVIRONMENT=production`, `DEBUG=false`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax`.
- Set exact production HTTPS domain in:
  - `ALLOWED_ORIGINS=https://attendance.yourcollege.edu`
- Configure strong PostgreSQL credentials and `ADMIN_BOOTSTRAP_PASSWORD`.

## 2. Docker Compose Deployment

The repository includes production-oriented Dockerfiles for FastAPI, React + Nginx (single-origin reverse proxy), and PostgreSQL 16:

```powershell
docker compose up -d --build
```

Then bootstrap the initial administrator account inside the running backend container:

```powershell
docker compose exec backend python /app/../scripts/bootstrap_admin.py
```
*(Or copy/run `scripts/bootstrap_admin.py` with the container's `DATABASE_URL` and `.env`.)*

## 3. Reverse Proxy & TLS Requirements

- Terminate TLS 1.2/1.3 at Nginx, Caddy, Cloudflare, or a cloud load balancer so the browser receives `https://`.
- Forward `Host`, `X-Forwarded-Proto`, `X-Forwarded-For`, and `Origin` headers to FastAPI.
- Keep `/api/*` and frontend assets on the **same origin** so HttpOnly cookies and CSRF tokens work seamlessly on iOS Safari and desktop browsers.

## 4. Free Cloud Hosting (Supabase + Hugging Face Spaces + Vercel)

1. **Supabase (Database + Persistent Face Photo Storage)**
   - Create a project on Supabase.
   - In **Connect → Connection String → Session pooler**, copy the PostgreSQL URI for `DATABASE_URL` (IPv4-compatible; TLS and `statement_cache_size=0` are configured automatically when `supabase` is detected).
   - In **Storage → Buckets**, create a **private** bucket named `face-biometrics` (or let the backend auto-create it on first enrollment) and copy **Project URL** (`SUPABASE_URL`) and **secret key** (`SUPABASE_SERVICE_ROLE_KEY`).
2. **Hugging Face Spaces (`Dockerfile`, 16 GB Free CPU for `w600k_r50.onnx`)**
   - Create a **Public** Docker Space (`CPU Basic`, 16 GB RAM, Free) on Hugging Face.
   - Add Space **Secrets** (`DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `JWT_SECRET_KEY`, `ADMIN_BOOTSTRAP_PASSWORD`) and **Variables** (`ENVIRONMENT=production`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax`, `ALLOWED_ORIGINS=https://campuspulse-biometric-attendance.vercel.app`, `FACE_ARCFACE_MODEL=w600k_r50.onnx`).
   - Push `main` to the Space remote (`git push hf main`); the root `Dockerfile` downloads `w600k_r50.onnx`, applies Alembic migrations, runs `scripts/bootstrap_admin.py`, and serves FastAPI on port `7860`.
3. **Vercel (`frontend/vercel.json`)**
   - Replace `https://YOUR-HF-SPACE.hf.space` in `frontend/vercel.json` with your Space direct URL (`https://<hf-user>-<space-name>.hf.space`), push to GitHub, and deploy the `frontend/` directory on Vercel.
   - Set `ALLOWED_ORIGINS` on Hugging Face Space Variables to your final `https://<app>.vercel.app` URL.
