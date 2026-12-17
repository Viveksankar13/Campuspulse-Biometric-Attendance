<#
.SYNOPSIS
    Update .env with a new ngrok HTTPS hostname so COOKIE_SECURE and CORS
    match the single ngrok public origin.
.EXAMPLE
    .\scripts\configure-ngrok.ps1 -NgrokHost "abcd-1234.ngrok-free.app"
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$NgrokHost
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $root ".env.example") $envFile
}

$cleanHost = $NgrokHost.Trim() -replace "^https?://", "" -replace "/.*$", ""
$ngrokOrigin = "https://$cleanHost"

$content = Get-Content $envFile -Raw
$updates = @{
    "ALLOWED_ORIGINS" = "http://localhost:5173,http://127.0.0.1:5173,$ngrokOrigin"
    "COOKIE_SECURE" = "true"
}

foreach ($key in $updates.Keys) {
    $val = $updates[$key]
    if ($content -match "(?m)^$key=.*$") {
        $content = [regex]::Replace($content, "(?m)^$key=.*$", "$key=$val")
    } else {
        $content += "`n$key=$val"
    }
}

Set-Content -Path $envFile -Value $content -Encoding UTF8
Write-Host "Updated .env for ngrok origin: $ngrokOrigin" -ForegroundColor Green
Write-Host "Restart FastAPI backend so new environment settings take effect." -ForegroundColor Yellow
