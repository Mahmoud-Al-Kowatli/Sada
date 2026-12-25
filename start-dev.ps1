# صدى — تشغيل محلي بنقرة واحدة (Windows / PowerShell)
# يفتح ثلاث نوافذ: Sada AI (8100) ، Backend (8000) ، Frontend (5173) ثم يفتح المتصفح.
# المتطلبات: Python + uv (3.12) و Node 18+ على PATH. يستخدم SQLite فلا حاجة لـ PostgreSQL.

param([switch]$PrepareOnly)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

function Need($cmd, $hint) {
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { Write-Host "✗ $cmd غير موجود. $hint" -ForegroundColor Red; exit 1 }
}
Need python "ثبّت Python من python.org وفعّل Add to PATH."
Need npm    "ثبّت Node.js LTS من nodejs.org."

function Assert-SadaExit([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed with exit code $LASTEXITCODE" }
}
$uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
if (-not $uv) {
    $uv = Join-Path $root '.dev-tools\Scripts\uv.exe'
    if (-not (Test-Path -LiteralPath $uv)) {
        python -m venv .dev-tools
        Assert-SadaExit 'Bootstrap environment'
        & .\.dev-tools\Scripts\python.exe -m pip install uv==0.14.0
        Assert-SadaExit 'Install uv'
    }
}
& $uv sync --project backend --locked
Assert-SadaExit 'Sync backend'
$aiPython = Join-Path $root 'ai-service\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $aiPython)) {
    & $uv venv --python 3.12 ai-service\.venv
    Assert-SadaExit 'Create AI environment'
}
& $uv pip install --python $aiPython -r ai-service\requirements.txt
Assert-SadaExit 'Sync AI dependencies'
if (-not (Test-Path 'frontend\node_modules\.bin\vite.cmd')) {
    Push-Location frontend
    try {
        npm.cmd ci
        Assert-SadaExit 'Install frontend'
    } finally { Pop-Location }
}
if ($PrepareOnly) { return }

Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root\ai-service'; .\.venv\Scripts\Activate.ps1; `$host.UI.RawUI.WindowTitle='Sada AI :8100'; uvicorn app.main:app --port 8100"

# ---------- 2) Backend ----------
New-Item -ItemType Directory -Force -Path backend\var | Out-Null
$env:SADA_DATABASE_URL = "sqlite:///./var/dev.db"
$env:SADA_EVIDENCE_DIR = "./var/evidence"
$env:SADA_AI_SERVICE_URL = "http://localhost:8100"
Push-Location backend
& .\.venv\Scripts\alembic.exe upgrade head
Assert-SadaExit "Upgrade banking schema"
& .\.venv\Scripts\python.exe -m scripts.seed
Assert-SadaExit "Seed demo accounts"
Pop-Location
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root\backend'; .\.venv\Scripts\Activate.ps1; `$env:SADA_DATABASE_URL='sqlite:///./var/dev.db'; `$env:SADA_EVIDENCE_DIR='./var/evidence'; `$env:SADA_AI_SERVICE_URL='http://localhost:8100'; `$host.UI.RawUI.WindowTitle='Sada Backend :8000'; uvicorn app.main:app --port 8000 --reload --no-access-log"

# ---------- 3) Frontend ----------
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root\frontend'; `$host.UI.RawUI.WindowTitle='Sada Frontend :5173'; npm.cmd run dev -- --strictPort"

Start-Sleep -Seconds 6
Start-Process "http://localhost:5173/login"

Write-Host ""
Write-Host "✓ الخدمات تعمل:" -ForegroundColor Green
Write-Host "   الواجهة   http://localhost:5173"
Write-Host "   الـ API   http://localhost:8000/docs"
Write-Host "   Sada AI   http://localhost:8100/docs"
Write-Host ""
Write-Host "حسابات الدخول:"
Write-Host "   عميل      ahmad.mansouri@example.com   Customer#2026"
Write-Host "   مراجِعة   maryam.review@sada.example   Reviewer#2026"
Write-Host "   مدير      abdullah.admin@sada.example  Admin#2026"
Write-Host "   مستفيد للتحويل: حساب 100058329017 (نورة العتيبي)"
Write-Host ""
Write-Host "لإيقاف الخدمات: أغلق النوافذ الثلاث." -ForegroundColor Yellow
