param(
    [string]$Version = '1.0.0-rc1',
    [switch]$SkipTests
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-Location -LiteralPath $PSScriptRoot

$python = if (Test-Path '.venv\Scripts\python.exe') { (Resolve-Path '.venv\Scripts\python.exe').Path } else { 'python' }

Write-Host '[1/3] Compiling Python bytecode...'
& $python -m compileall -q app tests
if ($LASTEXITCODE -ne 0) { throw 'Python bytecode compilation failed.' }

if (Get-Command node -ErrorAction SilentlyContinue) {
    Write-Host '[1/3] Checking JavaScript syntax...'
    foreach ($jsFile in @('app\assets\study.js', 'app\assets\anime-professor.js', 'app\assets\particle-drift.js', 'app\assets\onboarding-tour.js')) {
        if (Test-Path -LiteralPath $jsFile) {
            node --check $jsFile
            if ($LASTEXITCODE -ne 0) { throw "JavaScript syntax check failed for $jsFile." }
        }
    }
}

if (-not $SkipTests) {
    Write-Host '[2/3] Running automated unit tests...'
    & $python -m pytest -q --ignore=tests/test_browser.py
    if ($LASTEXITCODE -ne 0) { throw 'Unit tests failed.' }
}

Write-Host '[3/3] Packaging clean release ZIP (excluding secrets, .venv, caches and local DB)...'
$stage = Join-Path $env:TEMP ("professeur-ia-release-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
$outDir = Join-Path $PSScriptRoot 'dist'
New-Item -ItemType Directory -Force -Path $stage, $outDir | Out-Null
$zipPath = Join-Path $outDir "professeur-ia-local-$Version.zip"

$include = @(
    'app', 'tests',
    'setup-professeur-ia.ps1', 'INSTALLER_PROFESSEUR_IA.bat', 'LANCER_PROFESSEUR_IA.bat', 'METTRE_A_JOUR_PROFESSEUR_IA.bat',
    'setup-professeur-ia-mac.sh', 'INSTALLER_PROFESSEUR_IA_MAC.command', 'LANCER_PROFESSEUR_IA_MAC.command', 'METTRE_A_JOUR_PROFESSEUR_IA_MAC.command',
    'install.ps1', 'start.ps1', 'install.sh', 'start.sh', 'build_release.ps1',
    'requirements.txt', 'requirements-voice.txt', 'requirements-ocr.txt',
    'README.md', 'LICENSE', 'INSTALL.md', 'GUIDE_INSTALLATION_ET_COMPILATION.md', 'VALIDATION.md',
    '.gitignore', 'pocket.json', 'supertonic.json'
)
try {
    foreach ($item in $include) {
        if (Test-Path -LiteralPath $item) {
            Copy-Item -Recurse -Force -LiteralPath $item -Destination (Join-Path $stage $item)
        }
    }
    if (Get-Command git -ErrorAction SilentlyContinue) {
        $sha = (git rev-parse HEAD 2>$null | Out-String).Trim()
        $msg = (git log -1 --pretty=%s 2>$null | Out-String).Trim()
        $dt  = (git log -1 --pretty=%cI 2>$null | Out-String).Trim()
        if ($sha) {
            $verObj = [ordered]@{
                repo = 'styxone/professeur-ia-local'
                author = 'styxone'
                author_url = 'https://github.com/styxone'
                license = 'MIT'
                branch = 'main'
                commit = $sha
                short_commit = $sha.Substring(0, [Math]::Min(7, $sha.Length))
                message = $msg
                date = $dt
            }
            $verObj | ConvertTo-Json -Depth 2 | Set-Content -Encoding UTF8 -Path (Join-Path $stage 'VERSION.json')
        }
    }
    Get-ChildItem -Path $stage -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
    Get-ChildItem -Path $stage -Recurse -File -Include '*.pyc','*.pyo','*.dpapi','*.sqlite3*','*.db','*.log' | Remove-Item -Force
    if (Test-Path -LiteralPath $zipPath) { Remove-Item -Force -LiteralPath $zipPath }
    Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $zipPath -CompressionLevel Optimal
    Write-Host "Release archive ready: $zipPath"
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -Recurse -Force -LiteralPath $stage }
}
