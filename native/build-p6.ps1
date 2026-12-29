# Private Phase 6 x64 build. The v0.1 build directory and installation are separate.
param(
    [switch]$Test,
    [string]$Tools = (Join-Path $env:USERPROFILE 'AppData\Local\PitchtoMidiEngine\tools'),
    [ValidatePattern('^p6-[a-zA-Z0-9-]+$')][string]$BuildName = 'p6-native'
)
$ErrorActionPreference = 'Stop'
$tools = [System.IO.Path]::GetFullPath($Tools)
$oldPath = $env:Path
$build = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\bench-out\$BuildName"))
try {
    $env:Path = "$tools\compiler\bin;$tools\cmake\bin;$oldPath"
    cmake -S $PSScriptRoot -B $build -G 'MinGW Makefiles' '-DCMAKE_CXX_COMPILER=clang++.exe' '-DCMAKE_BUILD_TYPE=Release' "-DVST3_ROOT=$tools\interfaces" '-DPME_BUILD_VST3=ON' '-DPME_PHASE6=ON'
    if ($LASTEXITCODE) { throw 'Phase 6 configuration failed' }
    cmake --build $build --parallel 3
    if ($LASTEXITCODE) { throw 'Phase 6 compilation failed' }
    if ($Test) {
        ctest --test-dir $build --output-on-failure
        if ($LASTEXITCODE) { throw 'Phase 6 native tests failed' }
    }
    Get-FileHash -LiteralPath (Join-Path $build 'PitchtoMidiEngine P6.vst3\Contents\x86_64-win\PitchtoMidiEngine P6.vst3') | Format-List
} finally {
    $env:Path = $oldPath
}
