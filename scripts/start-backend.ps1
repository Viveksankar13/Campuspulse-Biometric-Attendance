<#
.SYNOPSIS
    Apply Alembic migrations and start the FastAPI backend with Uvicorn.
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $root "backend")
try {
    .\.venv\Scripts\alembic.exe upgrade head
    .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
}
finally {
    Pop-Location
}
