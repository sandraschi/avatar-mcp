# Builds dist\avatar-mcp-<version>-setup.exe: web pages, frozen backend, checks, installer.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$RepoName = "avatar-mcp"
$Triple = "x86_64-pc-windows-msvc"
$ResourceDir = "$PSScriptRoot\resources"
$DevDir = "$PSScriptRoot\binaries"
$DistDir = "$Root\dist"
$Python = "$Root\.venv\Scripts\python.exe"
New-Item -ItemType Directory -Force -Path $ResourceDir, $DevDir, $DistDir | Out-Null

# One source for the installed app's port: the Rust launcher.
if ((Get-Content "$PSScriptRoot\src\backend.rs" -Raw) -notmatch 'BACKEND_PORT: u16 = (\d+)') { throw "BACKEND_PORT not found in backend.rs" }
$BackendPort = $Matches[1]
$Version = (Get-Content "$PSScriptRoot\tauri.conf.json" -Raw | ConvertFrom-Json).version
Write-Host "=== $RepoName $Version installer build (backend port $BackendPort) ===" -ForegroundColor Cyan

# --- 1. Web pages ---
Write-Host "-> [1/4] Web pages..." -ForegroundColor Yellow
Push-Location "$Root\web_sota"
try {
    npm ci --silent
    if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
    $env:VITE_API_BASE = "http://127.0.0.1:$BackendPort"
    npm run build   # tsc -b, then vite
    if ($LASTEXITCODE -ne 0) { throw "Web build failed" }
} finally { Remove-Item Env:\VITE_API_BASE -ErrorAction SilentlyContinue; Pop-Location }
if (-not (Get-ChildItem "$Root\web_sota\dist\assets\*.js" | Select-String -SimpleMatch "127.0.0.1:$BackendPort" -List)) {
    throw "The built pages do not contain http://127.0.0.1:$BackendPort, so they would not find the backend"
}

# --- 2. Frozen backend ---
Write-Host "-> [2/4] Frozen backend..." -ForegroundColor Yellow
$FrozenExe = "$DistDir\$RepoName-backend.exe"
$PyInstaller = "$Root\.venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $PyInstaller)) { throw "PyInstaller is missing from the project environment: run 'uv sync --group dev'" }
Remove-Item $FrozenExe -Force -ErrorAction SilentlyContinue
Push-Location $Root
try {
    & $PyInstaller "$RepoName-backend.spec" --clean --noconfirm --log-level WARN
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }
} finally { Pop-Location }
$sizeMB = [math]::Round((Get-Item $FrozenExe).Length / 1MB, 1)
if ($sizeMB -lt 5) { throw "Backend exe is only $sizeMB MB: PyInstaller produced a broken file" }

Write-Host "  Checking the frozen backend ($sizeMB MB)..." -ForegroundColor Gray
& $Python "$Root\scripts\smoke_frozen_backend.py" $FrozenExe $Version
if ($LASTEXITCODE -ne 0) { throw "The frozen backend failed its check" }

# --- 3. Resources ---
Write-Host "-> [3/4] Embedding..." -ForegroundColor Yellow
Copy-Item $FrozenExe "$ResourceDir\$RepoName-backend.exe" -Force
Copy-Item $FrozenExe "$DevDir\$RepoName-backend-$Triple.exe" -Force
Copy-Item "$Root\.env.example" "$ResourceDir\.env.example" -Force   # never .env: it holds personal keys

# --- 4. Installer ---
Write-Host "-> [4/4] Installer..." -ForegroundColor Yellow
$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
Push-Location $PSScriptRoot
try {
    npx --yes "@tauri-apps/cli@2" build --bundles nsis
    if ($LASTEXITCODE -ne 0) { throw "Tauri build failed ($LASTEXITCODE)" }
} finally { Pop-Location }
Remove-Item "$PSScriptRoot\target\release\$RepoName-backend.exe" -Force -ErrorAction SilentlyContinue

$Setup = "$DistDir\$RepoName-$Version-setup.exe"
Copy-Item "$PSScriptRoot\target\release\bundle\nsis\Avatar MCP_${Version}_x64-setup.exe" $Setup -Force
if ((Get-Item $Setup).Length -lt 5MB) { throw "Installer is under 5 MB: the backend is not in it" }
Write-Host "=== Done: $Setup ===" -ForegroundColor Green
