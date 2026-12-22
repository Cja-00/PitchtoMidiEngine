param([switch]$Test, [string]$Tools = (Join-Path $env:USERPROFILE 'AppData\Local\PitchtoMidiEngine\tools'))
$ErrorActionPreference='Stop'
$tools = [System.IO.Path]::GetFullPath($Tools)
$oldPath=$env:Path
$build=Join-Path $PSScriptRoot '..\bench-out\native'
try {
    $env:Path="$tools\compiler\bin;$tools\cmake\bin;$oldPath"
    cmake -S $PSScriptRoot -B $build -G 'MinGW Makefiles' '-DCMAKE_CXX_COMPILER=clang++.exe' '-DCMAKE_BUILD_TYPE=Release' "-DVST3_ROOT=$tools\interfaces"
    if ($LASTEXITCODE) { throw 'Configuration failed' }
    cmake --build $build --parallel 3
    if ($LASTEXITCODE) { throw 'Compilation failed' }
    if ($Test) {
        ctest --test-dir $build --output-on-failure
        if ($LASTEXITCODE) { throw 'Native tests failed' }
    }
} finally { $env:Path=$oldPath }
