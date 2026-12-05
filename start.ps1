param([ValidateRange(1024,65535)][int]$Port = 8000, [switch]$Semantic)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Run .\install.ps1 first.' }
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
& $python -m uvicorn app.main:app --host 127.0.0.1 --port $Port --no-proxy-headers
exit $LASTEXITCODE

