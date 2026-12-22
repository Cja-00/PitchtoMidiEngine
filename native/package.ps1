# Build, validate and unpack a fresh private test package. Never install into a DAW.
param([string]$Tools = (Join-Path $env:USERPROFILE 'AppData\Local\PitchtoMidiEngine\tools'))
$ErrorActionPreference = 'Stop'
$out = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\bench-out'))
$cmake = Get-Content -Raw (Join-Path $PSScriptRoot 'CMakeLists.txt')
if ($cmake -notmatch 'project\(PitchtoMidiEngine VERSION (\d+\.\d+\.\d+) ') { throw 'Missing project version' }
$version = $Matches[1]
$plugin = Get-Content -Raw (Join-Path $PSScriptRoot 'plugin.cpp')
if (!$plugin.Contains('"PitchtoMidiEngine","' + $version + '",kVstVersionString')) { throw 'Factory version mismatch' }
$name = "PitchtoMidiEngine-$version-Windows-x64"
$dest = Join-Path $out $name
if (Test-Path -LiteralPath $dest) { throw "Use a fresh checkout. Already exists at $dest" }
& "$PSScriptRoot\build.ps1" -Tools $Tools -Test
New-Item -ItemType Directory -Path $dest | Out-Null
& "$PSScriptRoot\install.ps1" -Folder "$dest\stage"
$zip = "$dest\$name.zip"
Compress-Archive -LiteralPath "$dest\stage\PitchtoMidiEngine.vst3" -DestinationPath $zip
Expand-Archive -LiteralPath $zip -DestinationPath "$dest\unpacked"
$bundle = "$dest\unpacked\PitchtoMidiEngine.vst3"
foreach ($file in Get-ChildItem "$dest\stage" -Recurse -File) {
    $copy = $file.FullName.Replace("$dest\stage\", "$dest\unpacked\")
    if ((Get-FileHash $file.FullName).Hash -ne (Get-FileHash $copy).Hash) { throw 'Archive mismatch' }
}
$validator = "$dest\pluginval.zip"
curl.exe -fsSL --retry 3 -o $validator 'https://github.com/Tracktion/pluginval/releases/download/v2.0.0-beta3/pluginval_Windows.zip'
if ($LASTEXITCODE -or (Get-FileHash $validator).Hash -ne 'DA158E918B60430C6A5223CD99CC2E746BDA604E583258C400898CAF4E95C523') {
    throw 'Unable to verify pluginval'
}
Expand-Archive -LiteralPath $validator -DestinationPath "$dest\validator"
& "$dest\validator\pluginval.exe" validate $bundle --strictness-level 10 --skip-gui-tests --sample-rates '44100,48000' --block-sizes '32,64,128,256' --random-seed 0x504d45 2>&1 |
    Tee-Object -FilePath "$dest\validation.log"
if ($LASTEXITCODE -or !(Select-String -Path "$dest\validation.log" -Pattern '^SUCCESS\s*$' -Quiet)) {
    throw 'VST3 validation failed. Do not distribute this build.'
}
$hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $name.zip" | Set-Content -Encoding ascii "$zip.sha256"
Write-Output "Validated $zip"
