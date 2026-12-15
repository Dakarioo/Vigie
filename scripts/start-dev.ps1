# Development mode: the local server, and the interface reloaded at each change.
# Usage: .\scripts\start-dev.ps1 [options of "vigie app", for example --demo]
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

if (-not (Test-Path (Join-Path $root "frontend\node_modules"))) {
    Push-Location (Join-Path $root "frontend")
    try { npm ci } finally { Pop-Location }
}

$options = @("run", "vigie", "app", "--no-browser", "--dev-origin", "http://127.0.0.1:5174") + $args
$server = Start-Process uv -ArgumentList $options -WorkingDirectory $root -NoNewWindow -PassThru
try {
    Write-Host "Ouvrez l'adresse affichee par Vigie : elle mene a l'interface de developpement."
    Push-Location (Join-Path $root "frontend")
    try { npm run dev } finally { Pop-Location }
}
finally {
    # uv starts Python: both have to be stopped.
    if (-not $server.HasExited) { taskkill /PID $server.Id /T /F | Out-Null }
}
