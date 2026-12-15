$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

if (-not (Test-Path (Join-Path $root 'node_modules/vite/bin/vite.js'))) {
  Write-Error 'Frontend dependencies are missing. Run npm install in the project folder first.'
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  Write-Error 'Python was not found. Install Python 3.11 or newer.'
}
python -c 'import fastapi, uvicorn, pydantic' 2>$null
if ($LASTEXITCODE -ne 0) {
  python -m pip install -r (Join-Path $root 'backend/requirements.txt')
  if ($LASTEXITCODE -ne 0) { Write-Error 'Could not install the backend requirements.' }
}

$api = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if (-not $api) {
  Start-Process -FilePath 'python' -ArgumentList @('-m','uvicorn','app.main:app','--app-dir','backend','--host','127.0.0.1','--port','8000') -WorkingDirectory $root -WindowStyle Hidden
}

$web = Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue
if (-not $web) {
  Start-Process -FilePath 'node' -ArgumentList @('node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5173','--strictPort') -WorkingDirectory $root -WindowStyle Hidden
}

Start-Sleep -Seconds 2
Write-Host 'Scheme Saathi is starting at http://localhost:5173/' -ForegroundColor Green
Start-Process 'http://localhost:5173/'
