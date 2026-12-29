# Install only the tested v0.3 copy. Do not touch PitchtoMidiEngine.vst3.
param(
    [ValidatePattern('^v03-[a-zA-Z0-9-]+$')][string]$Tag = 'v03-release',
    [string]$Folder = (Join-Path $env:USERPROFILE 'AppData\Local\Programs\Common\VST3')
)
$ErrorActionPreference = 'Stop'
$package = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\..\bench-out\$Tag"))
$name = 'PitchtoMidiEngine v0.3.vst3'
$src = Join-Path $package "unpacked\$name"
$dst = [IO.Path]::GetFullPath((Join-Path $Folder $name))
if (Test-Path -LiteralPath $dst) { throw "Will not replace an existing bundle at $dst" }
$files = @(
    'Contents/Resources/Steinberg-LICENSE.txt',
    'Contents/Resources/LLVM-LICENSE.txt',
    'Contents/Resources/COPYING.MinGW-w64-runtime.txt',
    'Contents/Resources/COPYING.winpthreads.txt',
    "Contents/x86_64-win/$name"
)
$manifest = Get-Content -LiteralPath "$package\payload.json" -Raw | ConvertFrom-Json
$validated = (Get-Content -LiteralPath "$package\validated-module.sha256" -Raw).Trim()
if ($manifest.product -ne 'PitchtoMidiEngine v0.3' -or $manifest.version -ne '0.3.0' -or
    $validated -ne $manifest.files."$name/$($files[-1])") {
    throw 'Expected a verified v0.3 package. Run native\v03\package.ps1 first.'
}
foreach ($file in $files) {
    $actual = (Get-FileHash -LiteralPath (Join-Path $src $file) -Algorithm SHA256).Hash
    if ($actual -ne $manifest.files."$name/$file") { throw "Checksum mismatch in package $file" }
}
# Create a new bundle only. Place the x64 module last, after the notices.
[IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dst)) | Out-Null
New-Item -ItemType Directory -Path $dst | Out-Null
[IO.Directory]::CreateDirectory("$dst\Contents\Resources") | Out-Null
[IO.Directory]::CreateDirectory("$dst\Contents\x86_64-win") | Out-Null
foreach ($file in $files) {
    $copy = Join-Path $dst $file
    [IO.File]::Copy((Join-Path $src $file),$copy,$false)
    if ((Get-FileHash -LiteralPath $copy -Algorithm SHA256).Hash -ne $manifest.files."$name/$file") {
        throw "Copy mismatch in $file"
    }
}
Write-Output "Verified $dst"
Write-Output "SHA-256 $validated"
