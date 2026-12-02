# Smoke test de bout en bout (Windows PowerShell, à lancer depuis la racine du dépôt) :
#   1. reconstruit et lance l'application (docker compose up -d --build) ;
#   2. attend que GET http://localhost:8000/sante réponde 200 (API + base) ;
#   3. lance les tests « smoke » (API lancée) et « postgres » (vraie base) ;
#   4. construit l'interface (npm run build dans frontend/).
# Usage : powershell -ExecutionPolicy Bypass -File outils\smoke.ps1
# Code de sortie : 0 si tout est vert, 1 sinon.

$ErrorActionPreference = "Stop"
$racine = Split-Path -Parent $PSScriptRoot
Set-Location $racine

function Stop-Smoke($message) {
    Write-Host "ÉCHEC : $message" -ForegroundColor Red
    exit 1
}

Write-Host "1/4 docker compose up -d --build"
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { Stop-Smoke "docker compose up" }

Write-Host "2/4 attente de /sante (au plus 180 s)"
$pret = $false
for ($i = 0; $i -lt 90; $i++) {
    try {
        $r = Invoke-WebRequest -Uri "http://localhost:8000/sante" -UseBasicParsing -TimeoutSec 5
        if ($r.StatusCode -eq 200) { $pret = $true; break }
    } catch { }
    Start-Sleep -Seconds 2
}
if (-not $pret) { Stop-Smoke "l'API ne répond pas sur http://localhost:8000/sante" }
Write-Host "    API prête : $($r.Content)"

Write-Host "3/4 pytest -m `"smoke or postgres`""
$python = Join-Path $racine ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }
& $python -m pytest -m "smoke or postgres" -q -rs
if ($LASTEXITCODE -ne 0) { Stop-Smoke "tests smoke ou postgres" }

Write-Host "4/4 npm run build (frontend)"
Push-Location (Join-Path $racine "frontend")
try {
    if (-not (Test-Path "node_modules")) {
        npm ci
        if ($LASTEXITCODE -ne 0) { Stop-Smoke "npm ci" }
    }
    npm run build
    if ($LASTEXITCODE -ne 0) { Stop-Smoke "npm run build" }
} finally {
    Pop-Location
}

Write-Host "Smoke test : tout est vert." -ForegroundColor Green
exit 0
