param([switch]$Voice, [switch]$Piper, [switch]$Ocr, [switch]$Semantic, [switch]$SkipModel, [switch]$Tests)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Assert-Exit([string]$Message) {
    if ($LASTEXITCODE -ne 0) { throw $Message }
}
if (!(Test-Path '.venv\Scripts\python.exe')) {
    if (Get-Command python -ErrorAction SilentlyContinue) {
        python -m venv .venv
    } else {
        py -3 -m venv .venv
    }
    Assert-Exit 'Install CPython 3.11 or newer and retry.'
}
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
Assert-Exit 'Python dependencies could not be installed.'
if ($Voice) {
    & $python -m pip install -r requirements-voice.txt
    Assert-Exit 'Whisper dependencies could not be installed.'
    $model = if ($env:WHISPER_MODEL) { $env:WHISPER_MODEL } else { 'base' }
    & $python -c 'import sys; from faster_whisper import WhisperModel; WhisperModel(sys.argv[1], device=sys.argv[2], compute_type=sys.argv[3])' $model cpu int8
    Assert-Exit 'Whisper model download or initialization failed.'
}
if ($Piper) {
    & $python -m pip install 'piper-tts>=1.3,<2'
    Assert-Exit 'Piper could not be installed.'
    $directory = Join-Path $PSScriptRoot '.models\piper'
    New-Item -ItemType Directory -Force -Path $directory | Out-Null
    & $python -m piper.download_voices --download-dir $directory fr_FR-tom-medium fr_FR-siwis-medium
    Assert-Exit 'The French Piper voices could not be downloaded.'
}
if ($Ocr) {
    & $python -m pip install --only-binary=:all: -r requirements-ocr.txt
    Assert-Exit 'An OCR wheel is required. Use 64-bit CPython.'
    $directory = Join-Path $PSScriptRoot '.models\tessdata'
    New-Item -ItemType Directory -Force -Path $directory | Out-Null
    $revision = '923915d4ced2a7235221788285785a29c4a42d4a'
    $hashes = @{
        fra = 'CED037562E8C80C13122DECE28DD477D399AF80911A28791A66A63AC1E3445CA'
        eng = '7D4322BD2A7749724879683FC3912CB542F19906C83BCC1A52132556427170B2'
    }
    foreach ($language in @('fra', 'eng')) {
        $destination = Join-Path $directory "$language.traineddata"
        if ((Test-Path -LiteralPath $destination) -and
            (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -eq $hashes[$language]) { continue }
        $partial = "$destination.download"
        $url = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/$revision/$language.traineddata"
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $partial
        if ((Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash -ne $hashes[$language]) {
            throw "Invalid OCR data checksum for $language."
        }
        Move-Item -LiteralPath $partial -Destination $destination -Force
    }
}
if (!$SkipModel) {
    if (!(Get-Command ollama -ErrorAction SilentlyContinue)) {
        throw 'Install and start Ollama from https://ollama.com/download/windows, then rerun this script.'
    }
    $model = if ($env:OLLAMA_MODEL) { $env:OLLAMA_MODEL } else { 'llama3.2:3b' }
    ollama pull $model
    Assert-Exit 'Start the local Ollama service and check its model.'
    if ($Semantic) {
        $embedding = if ($env:OLLAMA_EMBED_MODEL) { $env:OLLAMA_EMBED_MODEL } else { 'embeddinggemma' }
        ollama pull $embedding
        Assert-Exit 'The embedding model could not be installed.'
    }
}
if ($Tests) {
    & $python -m pytest -q
    Assert-Exit 'A test failed.'
}
Write-Host 'Start locally with .\start.ps1 (-Semantic enables indexing).'

