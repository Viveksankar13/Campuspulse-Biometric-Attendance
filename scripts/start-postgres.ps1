<#
.SYNOPSIS
    Initialize (if needed) and start a local PostgreSQL 18 development cluster on 127.0.0.1:5432.
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$pgBin = "C:\Program Files\PostgreSQL\18\bin"
$pgData = Join-Path $root ".pgdata"

if (-not (Test-Path "$pgBin\pg_ctl.exe")) {
    Write-Error "PostgreSQL 18 binaries not found at $pgBin. Adjust `$pgBin or use Docker Compose."
}

if (-not (Test-Path $pgData)) {
    $pwFile = [System.IO.Path]::GetTempFileName()
    [System.IO.File]::WriteAllText($pwFile, "attendance_dev_pass")
    & "$pgBin\initdb.exe" -D $pgData -U postgres --encoding=UTF8 --locale=C --auth=scram-sha-256 --pwfile $pwFile
    Remove-Item $pwFile -ErrorAction SilentlyContinue
}

& "$pgBin\pg_ctl.exe" -D $pgData -l "$pgData\postgres.log" -o "-p 5432 -h 127.0.0.1" start

$env:PGPASSWORD = "attendance_dev_pass"
& "$pgBin\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -c "DO `$`$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'attendance_user') THEN CREATE ROLE attendance_user WITH LOGIN PASSWORD 'attendance_dev_pass'; END IF; END `$`$;"
& "$pgBin\createdb.exe" -h 127.0.0.1 -p 5432 -U postgres -O attendance_user attendance_db 2>$null
& "$pgBin\createdb.exe" -h 127.0.0.1 -p 5432 -U postgres -O attendance_user attendance_test_db 2>$null
Write-Host "PostgreSQL is running on 127.0.0.1:5432 (attendance_db & attendance_test_db ready)." -ForegroundColor Green
