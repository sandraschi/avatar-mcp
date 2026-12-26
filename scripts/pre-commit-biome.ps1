# Lints the web files of this commit with the project's own biome (see .pre-commit-config.yaml).
# Changed files only, lint only: older files under web_sota/src still have findings and are
# fixed when next edited. Fails if biome is missing; never installs anything.
$ErrorActionPreference = "Stop"
$webRoot = Join-Path (Split-Path -Parent $PSScriptRoot) "web_sota"
$biome = Join-Path $webRoot "node_modules/.bin/biome.cmd"
if (-not (Test-Path $biome)) {
    Write-Warning "pre-commit-biome: $biome is missing - run 'npm ci' in web_sota"
    exit 1
}
$files = @($args | ForEach-Object { $_ -replace '^web_sota/', '' })
Push-Location $webRoot
try { & $biome lint @files; exit $LASTEXITCODE } finally { Pop-Location }
