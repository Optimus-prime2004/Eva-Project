# Placeholder voice samples with a voice Windows already has. Nothing is installed or downloaded,
# no microphone is used, and the text is made up. These files are for judging pace and wording
# in the prototype only: they are not Eva's voice and must not be shipped or published.
param([string]$Voice = 'Heera')
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime] | Out-Null
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Wait-For($operation, [Type]$type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($operation)); $t.Wait(); $t.Result }
$out = Join-Path (Split-Path $PSScriptRoot -Parent) 'audio\voice'
New-Item -ItemType Directory -Force $out | Out-Null
$lines = Get-Content (Join-Path (Split-Path $PSScriptRoot -Parent) 'lines.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$synth.Voice = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.DisplayName -like "*$Voice*" } | Select-Object -First 1
if (-not $synth.Voice) { throw "Windows has no voice called $Voice" }
$synth.Options.SpeakingRate = 0.96
foreach ($line in $lines) {
    if ($line.lang -eq 'ta') { continue }  # no Tamil voice on this PC
    $stream = Wait-For ($synth.SynthesizeTextToStreamAsync($(if ($line.say) { $line.say } else { $line.text }))) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
    $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
    Wait-For ($reader.LoadAsync([uint32]$stream.Size)) ([uint32]) | Out-Null
    $bytes = New-Object byte[] ([int]$stream.Size)
    $reader.ReadBytes($bytes)
    [IO.File]::WriteAllBytes((Join-Path $out "$($line.id).wav"), $bytes)
    "{0,-12} {1,6:N0} KB  {2}" -f $line.id, ($bytes.Length / 1KB), $synth.Voice.DisplayName
}
