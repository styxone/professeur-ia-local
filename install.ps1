# Professoria installer (R8-L1-CLOSURE, CL-R8-01 / CL-R8-23).
# Creates .venv, installs pinned dependencies, then installs and verifies the pinned
# Piper voices from an offline cache (or downloads them only with -DownloadVoices).
param(
    [string]$Python = 'python',
    [string]$VoiceCache = $env:PROFESSORIA_VOICE_CACHE,
    [switch]$DownloadVoices,
    [switch]$NoOcr,
    [string]$TessdataCache,
    [switch]$WithTests
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$venv = Join-Path $PSScriptRoot '.venv'
$py = Join-Path $venv 'Scripts\python.exe'
if (!(Test-Path -LiteralPath $py)) {
    & $Python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'Python venv creation failed.' }
}
& $py -m pip install --upgrade pip | Out-Null
$lock = @('-c', 'constraints-r8.txt')
& $py -m pip install -r requirements.txt @lock
if ($LASTEXITCODE -ne 0) { throw 'Base requirements failed to install.' }

# Prefer the hash-verified offline wheel for piper-tts; fall back to the pinned PyPI version.

$wheel = & $py -c "import sys; sys.path.insert(0,'.'); from app import voice_assets as v; w=v.wheel_for_offline_install(); print(w or '')"
if ($wheel) {
    & $py -m pip install $wheel @lock
} else {
    & $py -m pip install -r requirements-voice.txt @lock
}
if ($LASTEXITCODE -ne 0) { throw 'Voice requirements failed to install.' }
& $py -m pip install 'faster-whisper>=1.1,<2' @lock
if ($WithTests) { & $py -m pip install -r requirements-test.txt @lock; if ($LASTEXITCODE -ne 0) { throw 'Test requirements failed.' } }
if (-not $NoOcr) { & $py -m pip install -r requirements-ocr.txt @lock; if ($LASTEXITCODE -ne 0) { Write-Warning 'OCR extras not installed (optional).' } }

$voiceArgs = @('scripts/install_voices.py')
if ($VoiceCache) { $voiceArgs += @('--cache', $VoiceCache) }
if ($DownloadVoices) { $voiceArgs += '--download' }
& $py @voiceArgs
if ($LASTEXITCODE -ne 0) { throw "Piper voices not provisioned (exit $LASTEXITCODE). Provide -VoiceCache or -DownloadVoices." }
if (-not $NoOcr) {
    $ocrArgs = @('scripts/install_ocr_data.py')
    if ($TessdataCache) { $ocrArgs += @('--cache', $TessdataCache) }
    & $py @ocrArgs
    if ($LASTEXITCODE -ne 0) { throw "OCR language data not provisioned (exit $LASTEXITCODE). Provide -TessdataCache or use -NoOcr." }
}
Write-Host 'Professoria installed. Start with .\start.ps1'
