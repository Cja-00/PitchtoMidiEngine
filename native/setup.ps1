# Use -Tools for an isolated install, including on a clean CI runner.
param([string]$Tools = (Join-Path $env:USERPROFILE 'AppData\Local\PitchtoMidiEngine\tools'))
$ErrorActionPreference = 'Stop'
$root = [System.IO.Path]::GetFullPath($Tools)
$cache = Join-Path $PSScriptRoot '..\bench-out\toolchain'
New-Item -ItemType Directory -Force -Path $cache | Out-Null
function Install-PinnedPackage($part, $url, $hash, $executable) {
    $file = Join-Path $cache "$part.zip"
    $dest = Join-Path $root $part
    if ($part -eq 'interfaces') { $dest = Join-Path $dest 'pluginterfaces' }
    if (!(Test-Path -LiteralPath $file)) {
        curl.exe -fsSL --retry 3 -o $file $url
        if ($LASTEXITCODE) { throw "Failed to download $url" }
    }
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash -ne $hash) { throw "Unexpected SHA-256 for $file" }
    if (!(Test-Path -LiteralPath (Join-Path $dest $executable))) {
        New-Item -ItemType Directory -Path $dest -Force | Out-Null
        tar.exe -xf $file --strip-components 1 -C $dest
        if ($LASTEXITCODE) { throw "Failed to extract $part" }
    }
    Write-Output "$part ready at $dest"
}
Install-PinnedPackage 'interfaces' 'https://codeload.github.com/steinbergmedia/vst3_pluginterfaces/zip/4f547e8e102b47de4a8b8aaf343c73b700786372' '6C7EE5E567E9C84F22A5BD037BBD58E3DC922E985E4AB27B583E7DACAEF51409' 'vst\ivstevents.h'
Install-PinnedPackage 'compiler' 'https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/llvm-mingw-20261215-ucrt-x86_64.zip' '3A8A99A53BA23F48E8F9C41214E3170A97AEB1B0B7D9DD2EB4E2C514669A2797' 'bin\clang++.exe'
Install-PinnedPackage 'cmake' 'https://github.com/Kitware/CMake/releases/download/v4.5.2/cmake-4.5.2-windows-x86_64.zip' '146CB18047DB605762C0AC1297FC52236D6D03AC0B866A40BBD680534D96D01D' 'bin\cmake.exe'
