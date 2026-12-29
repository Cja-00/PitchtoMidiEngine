# Compile in a dedicated directory, leaving P6 and the legacy plugin untouched.
param(
    [switch]$Test,
    [switch]$ReplayOnly,
    [string]$Tools = (Join-Path $env:USERPROFILE 'AppData\Local\PitchtoMidiEngine\tools'),
    [ValidatePattern('^v03-[a-zA-Z0-9-]+$')][string]$BuildName = 'v03-native'
)
$ErrorActionPreference = 'Stop'
$tools = [System.IO.Path]::GetFullPath($Tools)
$oldPath = $env:Path
$build = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\..\bench-out\$BuildName"))
try {
    $env:Path = "$tools\compiler\bin;$tools\cmake\bin;$oldPath"
    python -B "$PSScriptRoot\stage.py" $BuildName
    if ($LASTEXITCODE) { throw 'Source staging failed' }
    cmake -S "$build\src" -B $build -G 'MinGW Makefiles' '-DCMAKE_CXX_COMPILER=clang++.exe' '-DCMAKE_BUILD_TYPE=Release' "-DVST3_ROOT=$tools\interfaces" '-DPME_BUILD_VST3=ON' '-DPME_PHASE6=ON'
    if ($LASTEXITCODE) { throw 'Configuration failed' }
    if ($ReplayOnly) {
        if ($Test) { throw 'Use a full build for tests' }
        cmake --build $build --target replay-native --parallel 2
        if ($LASTEXITCODE) { throw 'Replay build failed' }
        return
    }
    cmake --build $build --parallel 3
    if ($LASTEXITCODE) { throw 'Compilation failed' }
    if ($Test) {
        ctest --test-dir $build --output-on-failure
        if ($LASTEXITCODE) { throw 'Native tests failed' }
    }
    Get-FileHash -LiteralPath (Join-Path $build 'PitchtoMidiEngine v0.3.vst3\Contents\x86_64-win\PitchtoMidiEngine v0.3.vst3') | Format-List
} finally {
    $env:Path = $oldPath
}
