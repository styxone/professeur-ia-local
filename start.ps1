param([ValidateRange(1024,65535)][int]$Port = 8000, [switch]$Semantic)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
# Interpreter: .venv created by install.ps1, or an explicit PROFESSORIA_PYTHON (CL-R8-23).
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if ($env:PROFESSORIA_PYTHON) { $python = $env:PROFESSORIA_PYTHON }
if (!(Test-Path -LiteralPath $python)) { throw 'Run .\install.ps1 first (or set PROFESSORIA_PYTHON).' }
# Verify the pinned local voices before serving; never start silently without them.
& $python scripts\install_voices.py --check | Out-Host
if ($LASTEXITCODE -ne 0) { Write-Warning 'Local Piper voices are not verified: run .\install.ps1 (Edge/SAPI fallbacks remain available).' }
if ($Semantic -and !$env:OLLAMA_EMBED_MODEL) { $env:OLLAMA_EMBED_MODEL = 'embeddinggemma' }

if (-not $env:GEMINI_API_KEY) {
    $secretFile = Join-Path $env:LOCALAPPDATA 'ProfesseurIA\gemini.dpapi'
    if (Test-Path -LiteralPath $secretFile -PathType Leaf) {
        try {
            $secret = Get-Content -LiteralPath $secretFile -Raw | ConvertTo-SecureString
            try {
                $env:GEMINI_API_KEY = [Net.NetworkCredential]::new('', $secret).Password
            } finally { $secret.Dispose() }
        } catch {
            Write-Warning 'Saved Gemini key could not be read. Local mode remains available.'
        }
    }
}
$env:HF_HUB_OFFLINE = '1'
if (-not $env:TESSDATA_PREFIX) { $userTessdata = Join-Path $env:USERPROFILE 'tessdata'; if (Test-Path -LiteralPath $userTessdata) { $env:TESSDATA_PREFIX = $userTessdata } }
& $python -m uvicorn app.main:app --host 127.0.0.1 --port $Port --no-proxy-headers
exit $LASTEXITCODE


