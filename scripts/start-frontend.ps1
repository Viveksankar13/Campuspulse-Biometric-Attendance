<#
.SYNOPSIS
    Start the React + Vite frontend dev server on port 5173 (proxies /api -> 127.0.0.1:8000).
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $root "frontend")
try {
    npm run dev -- --host 0.0.0.0 --port 5173
}
finally {
    Pop-Location
}
