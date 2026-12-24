<#
.SYNOPSIS
    All-in-One Automated Installer for Professeur IA Local (Windows 10/11 64-bit).
.DESCRIPTION
    Automatically checks and installs every prerequisite (Python 3.12, Ollama),
    creates the isolated virtual environment (.venv), installs all Python packages
    (FastAPI, Uvicorn, PDF engine, free Microsoft Edge Neural TTS, Whisper STT,
    offline Piper voices, optional OCR), pulls local Ollama AI models, creates a
    Desktop shortcut and double-click launcher, and verifies the installation.
.EXAMPLE
    .\setup-professeur-ia.ps1
    Full recommended installation (Python + Ollama + Whisper + Piper + Semantic AI + Shortcut).
.EXAMPLE
    .\setup-professeur-ia.ps1 -SkipOllama -Launch
    Fast cloud-ready installation (skips Ollama download; uses free Edge Neural TTS + Gemini/Groq key) and launches the app.
.EXAMPLE
    .\setup-professeur-ia.ps1 -Minimal -SkipOllama
    Lightweight installation (core app + free Microsoft Edge Neural TTS only).
#>
param(
    [switch]$SkipOllama,
    [switch]$Minimal,
    [switch]$Ocr,
    [switch]$NoShortcut,
    [switch]$RunTests,
    [switch]$Launch,
    [string]$OllamaModel = 'llama3.2:3b',
    [string]$EmbedModel = 'embeddinggemma'
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Write-Step([string]$Step, [string]$Message) {
    Write-Host ""
    Write-Host "[$Step] $Message" -ForegroundColor Cyan
}

function Write-Ok([string]$Message) {
    Write-Host "  [OK] $Message" -ForegroundColor Green
}

function Write-Info([string]$Message) {
    Write-Host "  [INFO] $Message" -ForegroundColor Gray
}

function Write-Warn([string]$Message) {
    Write-Host "  [WARN] $Message" -ForegroundColor Yellow
}

function Refresh-SessionPath {
    $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$machinePath;$userPath"
}

function Find-Python311Plus {
    $candidates = @()
    foreach ($cmd in @('python', 'python3')) {
        $found = Get-Command $cmd -ErrorAction SilentlyContinue
        if ($found -and $found.Source -notmatch 'WindowsApps\\python') {
            $candidates += $found.Source
        }
    }
    foreach ($ver in @('313', '312', '311')) {
        foreach ($base in @(
            (Join-Path $env:LOCALAPPDATA "Programs\Python\Python$ver\python.exe"),
            (Join-Path $env:ProgramFiles "Python$ver\python.exe")
        )) {
            if (Test-Path -LiteralPath $base) { $candidates += $base }
        }
    }
    foreach ($exe in ($candidates | Select-Object -Unique)) {
        try {
            $out = & $exe -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $out -match '^(\d+)\.(\d+)$') {
                $maj = [int]$Matches[1]; $min = [int]$Matches[2]
                if ($maj -gt 3 -or ($maj -eq 3 -and $min -ge 11)) {
                    return $exe
                }
            }
        } catch { }
    }
    return $null
}

function Install-ViaWinget([string]$PackageId, [string]$DisplayName) {
    if (!(Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "winget is not available on this Windows machine. Please install $DisplayName manually and re-run this script."
    }
    Write-Info "Installing $DisplayName via winget ($PackageId)..."
    & winget install --id $PackageId --exact --source winget --accept-package-agreements --accept-source-agreements --silent
    if ($LASTEXITCODE -ne 0) {
        Write-Warn "Silent winget install returned code $LASTEXITCODE; retrying interactive mode..."
        & winget install --id $PackageId --exact --source winget --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to install $DisplayName automatically (exit code $LASTEXITCODE)."
        }
    }
    Refresh-SessionPath
}

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "   Professeur IA Local (1.0.0rc1) - All-in-One Windows Setup" -ForegroundColor White
Write-Host "=================================================================" -ForegroundColor Cyan

# ───────────────────────── [1/7] System Check ─────────────────────────
Write-Step "1/7" "Checking Windows environment..."
if (![Environment]::Is64BitOperatingSystem) {
    throw "64-bit Windows 10 or Windows 11 is required."
}
Write-Ok "64-bit Windows detected ($([Environment]::OSVersion.VersionString))"

# ───────────────────────── [2/7] Python 3.11+ ─────────────────────────
Write-Step "2/7" "Checking Python 3.11+ (64-bit)..."
$sysPython = Find-Python311Plus
if (-not $sysPython) {
    Install-ViaWinget -PackageId 'Python.Python.3.12' -DisplayName 'Python 3.12 (64-bit)'
    $sysPython = Find-Python311Plus
    if (-not $sysPython) {
        throw "Python 3.12 was installed, but python.exe is not yet in PATH. Close and reopen PowerShell, then re-run .\setup-professeur-ia.ps1."
    }
}
$pyVer = & $sysPython --version
Write-Ok "Using $pyVer ($sysPython)"

# ───────────────────────── [3/7] Ollama (Optional Local AI) ─────────────────────────
Write-Step "3/7" "Checking Ollama (local offline AI engine)..."
if ($SkipOllama) {
    Write-Info "Skipping Ollama (-SkipOllama). You can use free Gemini / Groq API keys in Settings."
} else {
    $ollamaExe = Get-Command ollama -ErrorAction SilentlyContinue
    if (-not $ollamaExe) {
        $defaultOllama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
        if (Test-Path -LiteralPath $defaultOllama) {
            $env:Path = "$(Split-Path $defaultOllama -Parent);$env:Path"
            $ollamaExe = Get-Command ollama -ErrorAction SilentlyContinue
        }
    }
    if (-not $ollamaExe) {
        Install-ViaWinget -PackageId 'Ollama.Ollama' -DisplayName 'Ollama Local AI'
        $defaultOllama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
        if (Test-Path -LiteralPath $defaultOllama) {
            $env:Path = "$(Split-Path $defaultOllama -Parent);$env:Path"
        }
        $ollamaExe = Get-Command ollama -ErrorAction SilentlyContinue
    }
    if (-not $ollamaExe) {
        Write-Warn "Ollama could not be found in PATH yet. Install from https://ollama.com/download/windows or re-run with -SkipOllama."
    } else {
        Write-Ok "Ollama found ($($ollamaExe.Source))"
        try {
            Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2 | Out-Null
            Write-Ok "Ollama local service is running."
        } catch {
            Write-Info "Starting Ollama background service..."
            Start-Process -FilePath $ollamaExe.Source -ArgumentList 'serve' -WindowStyle Hidden
            Start-Sleep -Seconds 3
        }
    }
}

# ───────────────────────── [4/7] Virtual Env & Core Dependencies ─────────────────────────
Write-Step "4/7" "Creating virtual environment (.venv) and installing core packages..."
$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $venvPython)) {
    & $sysPython -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Failed to create Python virtual environment (.venv)." }
}
& $venvPython -m pip install --upgrade pip --quiet
& $venvPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Failed to install core requirements from requirements.txt." }
Write-Ok "Core dependencies installed (FastAPI, Uvicorn, PyPDF, Edge Neural TTS, PyAV, WebSockets)."

# ───────────────────────── [5/7] Voice STT, Offline Piper & Optional OCR ─────────────────────────
Write-Step "5/7" "Installing speech recognition (Whisper), offline voices (Piper) & optional OCR..."
if ($Minimal) {
    Write-Info "Minimal mode (-Minimal): skipping Whisper STT and offline Piper voices. Free Microsoft Edge Neural TTS is ready."
} else {
    Write-Info "Installing faster-whisper for local microphone dictation..."
    & $venvPython -m pip install -r requirements-voice.txt
    if ($LASTEXITCODE -ne 0) { Write-Warn "Whisper installation failed; text mode and Edge TTS remain available." }
    else {
        $wModel = if ($env:WHISPER_MODEL) { $env:WHISPER_MODEL } else { 'base' }
        Write-Info "Downloading Whisper '$wModel' speech model..."
        & $venvPython -c "import sys; from faster_whisper import WhisperModel; WhisperModel(sys.argv[1], device='cpu', compute_type='int8')" $wModel
        if ($LASTEXITCODE -eq 0) { Write-Ok "Whisper '$wModel' ready." } else { Write-Warn "Whisper model warm-up skipped." }
    }

    Write-Info "Installing offline Piper neural TTS + French voices..."
    & $venvPython -m pip install 'piper-tts>=1.3,<2'
    if ($LASTEXITCODE -eq 0) {
        $piperDir = Join-Path $PSScriptRoot '.models\piper'
        New-Item -ItemType Directory -Force -Path $piperDir | Out-Null
        & $venvPython -m piper.download_voices --download-dir $piperDir fr_FR-siwis-medium fr_FR-upmc-medium en_US-lessac-medium
        if ($LASTEXITCODE -eq 0) { Write-Ok "Offline Piper voices (Siwis, Pierre, Lessac) downloaded." }
    } else {
        Write-Warn "Piper installation failed; Microsoft Edge Neural TTS and Windows voices remain available."
    }
}

if ($Ocr) {
    Write-Info "Installing optional OCR (tesserocr + French/English language data)..."
    & (Join-Path $PSScriptRoot 'install.ps1') -Ocr -SkipModel
}

# ───────────────────────── [6/7] Pull Local Ollama Models ─────────────────────────
Write-Step "6/7" "Downloading local AI models (Ollama)..."
if ($SkipOllama -or !(Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Info "Skipped local Ollama model download."
} else {
    $modelToPull = if ($env:OLLAMA_MODEL) { $env:OLLAMA_MODEL } else { $OllamaModel }
    Write-Info "Pulling local tutor model '$modelToPull'..."
    & ollama pull $modelToPull
    if ($LASTEXITCODE -eq 0) { Write-Ok "Model '$modelToPull' ready." } else { Write-Warn "Could not pull '$modelToPull'." }

    if (-not $Minimal) {
        $embedToPull = if ($env:OLLAMA_EMBED_MODEL) { $env:OLLAMA_EMBED_MODEL } else { $EmbedModel }
        Write-Info "Pulling semantic search embedding model '$embedToPull'..."
        & ollama pull $embedToPull
        if ($LASTEXITCODE -eq 0) { Write-Ok "Semantic model '$embedToPull' ready." } else { Write-Warn "Could not pull '$embedToPull'." }
    }
}

# ───────────────────────── [7/7] Verification, Shortcut & Launcher ─────────────────────────
Write-Step "7/7" "Verifying installation and creating shortcuts..."
& $venvPython -m compileall -q app
if ($LASTEXITCODE -ne 0) { throw "Python bytecode check failed." }
& $venvPython -c "import fastapi, uvicorn, pypdf, edge_tts, av; print('Core modules verified OK')"
if ($LASTEXITCODE -ne 0) { throw "Core module import check failed." }
Write-Ok "All core modules compiled and verified."

if ($RunTests) {
    Write-Info "Running unit test suite..."
    & $venvPython -m pytest -q --ignore=tests/test_browser.py
    if ($LASTEXITCODE -ne 0) { throw "Automated tests failed." }
    Write-Ok "Unit test suite passed."
}

$launcherBat = Join-Path $PSScriptRoot 'LANCER_PROFESSEUR_IA.bat'
if (-not $NoShortcut -and (Test-Path -LiteralPath $launcherBat)) {
    try {
        $desktop = [Environment]::GetFolderPath('Desktop')
        $shortcutPath = Join-Path $desktop 'Professeur IA.lnk'
        $shell = New-Object -ComObject WScript.Shell
        $sc = $shell.CreateShortcut($shortcutPath)
        $sc.TargetPath = $launcherBat
        $sc.WorkingDirectory = $PSScriptRoot
        $sc.Description = 'Launch Professeur IA Local (http://127.0.0.1:8000)'
        $sc.Save()
        Write-Ok "Desktop shortcut created: $shortcutPath"
    } catch {
        Write-Warn "Could not create Desktop shortcut: $_"
    }
}

Write-Host ""
Write-Host "=================================================================" -ForegroundColor Green
Write-Host "   Installation Complete! Professeur IA is ready to use." -ForegroundColor Green
Write-Host "=================================================================" -ForegroundColor Green
Write-Host "  Start anytime by double-clicking: LANCER_PROFESSEUR_IA.bat" -ForegroundColor White
Write-Host "  Or from PowerShell:               .\start.ps1 -Semantic" -ForegroundColor White
Write-Host "  Browser URL:                      http://127.0.0.1:8000" -ForegroundColor Cyan
Write-Host ""

if ($Launch) {
    Write-Info "Opening http://127.0.0.1:8000 and starting Professeur IA..."
    Start-Job -ScriptBlock { Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8000' } | Out-Null
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'start.ps1') -Semantic
}
