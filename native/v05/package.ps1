# Build a fresh local-only package and test the unpacked module. No network or DAW write.
param(
    [ValidatePattern('^v05-[a-zA-Z0-9-]+$')][string]$Tag = 'v05-candidate-package',
    [ValidatePattern('^v05-[a-zA-Z0-9-]+$')][string]$BuildName = 'v05-candidate',
    [string]$Tools = (Join-Path $env:USERPROFILE 'AppData\Local\PitchtoMidiEngine\tools'),
    [string]$Validator = (Join-Path $PSScriptRoot '..\..\bench-out\toolchain\pluginval.exe')
)
$ErrorActionPreference = 'Stop'
$out = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\bench-out'))
$dest = Join-Path $out $Tag
if (Test-Path -LiteralPath $dest) { throw "Choose a fresh -Tag. Already exists at $dest" }
if ((Get-FileHash -LiteralPath $Validator -Algorithm SHA256).Hash -ne 'F1CE09D84523CE72C20B03AC28F7F7EA5C316DC3209E501756BA39067FBF6ED6') {
    throw 'Expected the project-pinned pluginval 2.0.0-beta3 Windows executable'
}
& "$PSScriptRoot\build.ps1" -Tools $Tools -Test -BuildName $BuildName
python -B "$PSScriptRoot\harness.py" payload $BuildName $Tag
if ($LASTEXITCODE) { throw 'Packaging failed' }
$bundle = Join-Path $dest 'unpacked\PitchtoMidiEngine v0.5.vst3'
$module = Join-Path $bundle 'Contents\x86_64-win\PitchtoMidiEngine v0.5.vst3'
& "$out\$BuildName\phase6-test.exe" $module
if ($LASTEXITCODE) { throw 'Unpacked module failed the host boundary test' }
& $Validator validate $bundle --strictness-level 10 --skip-gui-tests --sample-rates '44100,48000' --block-sizes '32,64,128,256' --random-seed 0x504d45 2>&1 |
    Tee-Object -FilePath "$dest\validation.log"
if ($LASTEXITCODE -or !(Select-String -LiteralPath "$dest\validation.log" -Pattern '^SUCCESS\s*$' -Quiet)) {
    throw 'Unpacked VST3 did not pass pluginval'
}
$hash = (Get-FileHash -LiteralPath $module -Algorithm SHA256).Hash
if ($hash -ne (Get-FileHash -LiteralPath "$out\$BuildName\PitchtoMidiEngine v0.5.vst3\Contents\x86_64-win\PitchtoMidiEngine v0.5.vst3").Hash) {
    throw 'Unpacked module changed during validation'
}
$hash | Set-Content -LiteralPath "$dest\validated-module.sha256" -Encoding ascii
Write-Output "Verified private package at $dest"
