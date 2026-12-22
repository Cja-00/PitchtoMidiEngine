# Install a tested local build into a new VST3 bundle. Never replace a live copy.
param([string]$Folder = (Join-Path $env:USERPROFILE 'AppData\Local\Programs\Common\VST3'))
$ErrorActionPreference = 'Stop'
$build = Join-Path $PSScriptRoot '..\bench-out\native'
$bundle = 'PitchtoMidiEngine.vst3'
$source = Join-Path $build $bundle
$target = Join-Path $Folder $bundle
$files = @(
    'Contents\x86_64-win\PitchtoMidiEngine.vst3',
    'Contents\Resources\Steinberg-LICENSE.txt',
    'Contents\Resources\LLVM-LICENSE.txt',
    'Contents\Resources\COPYING.MinGW-w64-runtime.txt',
    'Contents\Resources\COPYING.winpthreads.txt'
)
if (Test-Path -LiteralPath $target) { throw "Bundle already exists at $target" }
foreach ($file in $files) {
    if (!(Test-Path -LiteralPath (Join-Path $source $file) -PathType Leaf)) { throw "Missing $file. Build with native\build.ps1 -Test first." }
}
# Copy only the known bundle payload, with the binary last.
if (!(Test-Path -LiteralPath $Folder)) { New-Item -Path $Folder -ItemType Directory | Out-Null }
New-Item -Path $target -ItemType Directory | Out-Null
New-Item -Path (Join-Path $target 'Contents\Resources') -ItemType Directory -Force | Out-Null
New-Item -Path (Join-Path $target 'Contents\x86_64-win') -ItemType Directory | Out-Null
foreach ($file in $files[1,2,3,4,0]) {
    $from = Join-Path $source $file
    $to = Join-Path $target $file
    [System.IO.File]::Copy($from,$to,$false)
    if ((Get-FileHash -LiteralPath $from).Hash -ne (Get-FileHash -LiteralPath $to).Hash) { throw "Copy mismatch in $file" }
}
Write-Output "Verified bundle at $target"
Get-FileHash -LiteralPath (Join-Path $target $files[0]) | Format-List
