# Recreate the two player builds without installing them or opening a DAW.
param(
    [string]$Tools = (Join-Path $env:USERPROFILE 'AppData\Local\PitchtoMidiEngine\tools'),
    [ValidateSet('0.5.0','0.6.0')][string[]]$Version = @('0.5.0','0.6.0')
)
$ErrorActionPreference = 'Stop'
$tools = [IO.Path]::GetFullPath($Tools)
$oldPath = $env:Path
try {
    $env:Path = "$tools\compiler\bin;$tools\cmake\bin;$oldPath"
    foreach ($v in $Version) {
        $root = [IO.Path]::GetFullPath("$PSScriptRoot\..\bench-out\integration\$v")
        python -B "$PSScriptRoot\export.py" $v
        if ($LASTEXITCODE) { throw "Cannot reconstruct $v" }
        cmake -S "$root\src" -B "$root\build" -G 'MinGW Makefiles' '-DCMAKE_CXX_COMPILER=clang++.exe' '-DCMAKE_BUILD_TYPE=Release' "-DVST3_ROOT=$tools\interfaces" '-DPME_BUILD_VST3=ON' '-DPME_PHASE6=ON'
        if ($LASTEXITCODE) { throw "CMake failed for $v" }
        cmake --build "$root\build" --parallel 3
        if ($LASTEXITCODE) { throw "Build failed for $v" }
        ctest --test-dir "$root\build" --output-on-failure
        if ($LASTEXITCODE) { throw "Native tests failed for $v" }
        $record = Get-Content -LiteralPath "$PSScriptRoot\$v.json" -Raw | ConvertFrom-Json
        $bundle = $record.product + '.vst3'
        $digest = (Get-FileHash -LiteralPath "$root\build\$bundle\Contents\x86_64-win\$bundle").Hash
        Write-Output "$v Windows x64 VST3 SHA-256 $digest"
        if ($digest -ne $record.windows_x64_sha256) {
            throw "Module differs from the $v player. Verify the toolchain and clean build path."
        }
    }
} finally {
    $env:Path = $oldPath
}
