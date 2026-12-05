param(
    [Parameter(Mandatory)][ValidateSet('list', 'speak')][string]$Action,
    [Parameter(Mandatory)][string]$Folder
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$options = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $Folder 'input.json') | ConvertFrom-Json
$destination = Join-Path $Folder 'speech.wav'

function Get-WinRtVoices {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
    [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices
}

try {
    $winRtVoices = @(Get-WinRtVoices)
} catch {
    $winRtVoices = @()
}

$voice = $winRtVoices | Where-Object {
    $_.Language.Split('-')[0] -eq $options.language -and
    (!$options.voice -or $_.DisplayName -eq $options.voice)
} | Select-Object -First 1

if ($Action -eq 'speak' -and $voice) {
    $synthesizer = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
    $synthesizer.Voice = $voice
    if ($options.rate -ne 1) { $synthesizer.Options.SpeakingRate = [double]$options.rate }
    $operation = $synthesizer.SynthesizeTextToStreamAsync([string]$options.text)
    $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    } | Select-Object -First 1
    $streamType = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
    $task = $asTask.MakeGenericMethod($streamType).Invoke($null, @($operation))
    $stream = $null
    $inputStream = $null
    $file = $null
    try {
        $stream = $task.GetAwaiter().GetResult()
        $inputStream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream.GetInputStreamAt(0))
        $file = [IO.File]::Create($destination)
        $inputStream.CopyTo($file)
    } finally {
        if ($file) { $file.Dispose() }
        if ($inputStream) { $inputStream.Dispose() }
        if ($stream) { $stream.Dispose() }
        $synthesizer.Dispose()
    }
    return
}

Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voices = @($synth.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { $_.VoiceInfo })
    if ($Action -eq 'list') {
        $result = @($winRtVoices | ForEach-Object { @{ name = $_.DisplayName; language = $_.Language } })
        $result += @($voices | ForEach-Object { @{ name = $_.Name; language = $_.Culture.Name } })
        ConvertTo-Json -InputObject $result -Compress
    } else {
        $selected = $voices | Where-Object {
            $_.Culture.TwoLetterISOLanguageName -eq $options.language -and
            (!$options.voice -or $_.Name -eq $options.voice)
        } | Select-Object -First 1
        if (!$selected) { throw 'Missing installed voice' }
        $synth.SelectVoice($selected.Name)
        $synth.Rate = [int][Math]::Round(10 * ([double]$options.rate - 1))
        $synth.SetOutputToWaveFile($destination)
        $synth.Speak([string]$options.text)
    }
} finally {
    $synth.Dispose()
}
