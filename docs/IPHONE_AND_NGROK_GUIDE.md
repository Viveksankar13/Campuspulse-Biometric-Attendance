# iPhone Safari & ngrok HTTPS Testing Guide (Windows)

Apple Safari requires a **secure HTTPS origin** for both **Camera Access (`getUserMedia`)** and **HTML5 Geolocation**.

## Architecture: Single Public HTTPS Origin

To avoid mixing `localhost` and `ngrok` origins during an authentication ceremony:

```
iPhone Safari
   │  https://<your-subdomain>.ngrok-free.app
   ▼
ngrok Tunnel ──► Vite Dev Server (localhost:5173)
                      │  /api/* & /health proxied
                      ▼
                 FastAPI (127.0.0.1:8000) ──► PostgreSQL (127.0.0.1:5432)
```

Both the frontend and all `/api/v1/*` requests share the **exact same HTTPS origin**.

---

## Step-by-Step Windows Setup

### 1. Start PostgreSQL and Frontend
Open PowerShell terminals from the repository root:

```powershell
# Terminal 1: Start local PostgreSQL 18 (or use docker compose up -d postgres)
.\scripts\start-postgres.ps1

# Terminal 2: Start React + Vite dev server (port 5173)
.\scripts\start-frontend.ps1
```

### 2. Start ngrok Tunnel on Port 5173
Install ngrok (`winget install ngrok.ngrok` or download from ngrok.com), authenticate once (`ngrok config add-authtoken <TOKEN>`), and start the tunnel:

```powershell
ngrok http 5173
```

Copy the HTTPS forwarding hostname shown by ngrok, for example:
`a1b2-203-0-113-10.ngrok-free.app`

### 3. Configure `.env` for the Active ngrok Hostname
Run the helper script (or edit `.env` manually):

```powershell
.\scripts\configure-ngrok.ps1 -NgrokHost "a1b2-203-0-113-10.ngrok-free.app"
```

This updates:
- `ALLOWED_ORIGINS`
- `COOKIE_SECURE=true`

> **Important if the ngrok hostname changes:**
> 1. Run `.\scripts\configure-ngrok.ps1 -NgrokHost "<new-host>"` again.
> 2. Restart the FastAPI backend (`.\scripts\start-backend.ps1`).

### 4. Start FastAPI Backend
```powershell
.\scripts\start-backend.ps1
```

---

## Real iPhone Safari Testing Checklist

1. **Create a Test Student**:
   - Open `https://<your-ngrok-host>/admin/login` on Windows or iPhone.
   - Sign in with your bootstrap admin credentials.
   - In **Campus Settings**, click **Use My Current GPS** (or enter your test coordinates) and save.
   - In **Students**, add a student (e.g., `1MS22CS001`) and copy the **8-character enrollment code**.
2. **Enroll on iPhone Safari**:
   - Open `https://<your-ngrok-host>/enroll` in **Safari** on your iPhone (if ngrok shows an interstitial warning page, tap **Visit Site** first).
   - Enter the student's USN and enrollment code.
   - Capture your facial photo via the live camera to enroll your facial biometric profile.
   - Complete enrollment; you will land on the Student Dashboard.
3. **Add to iPhone Home Screen (PWA Mode)**:
   - In Safari, tap the **Share** button (`□↑`) -> **Add to Home Screen** -> **Add**.
   - Launch **CampusPulse** from your iPhone home screen for standalone full-screen mode with safe-area support.
4. **Test GPS + Check-In & Check-Out**:
   - Tap **Check In with Face Camera & GPS**.
   - Allow **Camera Access** and **Location Access** (enable **Precise Location** in iOS Settings -> Privacy & Security -> Location Services -> Safari Websites if accuracy is too coarse).
   - Capture your live selfie to complete facial feature verification and check-in.

---

## Security Limitations of Browser GPS

Browser Geolocation (`navigator.geolocation`) reports coordinates provided by the OS/browser and is **not tamper-proof** against jailbroken devices, external GPS spoofers, or modified clients. Production deployments requiring high anti-spoofing assurance should layer additional controls such as campus Wi-Fi/BSSID verification, Bluetooth LE classroom beacons, or MDM-managed devices.
