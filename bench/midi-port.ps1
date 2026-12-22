# Windows MIDI 1.0 test sender and optional return monitor. Default is inventory only.
[CmdletBinding()]
param(
    [string] $Port,
    [string] $ReturnPort,
    [string] $ScriptPath,
    [string] $LogPath,
    [switch] $Send,
    [switch] $Check
)
$ErrorActionPreference = 'Stop'
if (-not ('BenchMidi' -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Runtime.InteropServices;
public static class BenchMidi {
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    public struct OutCaps {
        public ushort mid, pid;
        public uint version;
        [MarshalAs(UnmanagedType.ByValTStr,SizeConst=32)] public string name;
        public ushort technology, voices, notes, mask;
        public uint support;
    }
    [DllImport("winmm.dll")] public static extern uint midiOutGetNumDevs();
    [DllImport("winmm.dll",CharSet=CharSet.Unicode)]
    static extern uint midiOutGetDevCapsW(UIntPtr id, out OutCaps caps, uint size);
    [DllImport("winmm.dll")] public static extern uint midiOutOpen(out IntPtr h,uint id,IntPtr cb,IntPtr user,uint flags);
    [DllImport("winmm.dll")] public static extern uint midiOutShortMsg(IntPtr h,uint data);
    [DllImport("winmm.dll")] public static extern uint midiOutClose(IntPtr h);
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    public struct InCaps {
        public ushort mid, pid;
        public uint version;
        [MarshalAs(UnmanagedType.ByValTStr,SizeConst=32)] public string name;
        public uint support;
    }
    [DllImport("winmm.dll")] public static extern uint midiInGetNumDevs();
    [DllImport("winmm.dll",CharSet=CharSet.Unicode)]
    static extern uint midiInGetDevCapsW(UIntPtr id, out InCaps caps, uint size);
    public static string InputName(uint id) {
        InCaps c;
        if (midiInGetDevCapsW((UIntPtr)id,out c,(uint)Marshal.SizeOf(typeof(InCaps)))!=0)
            throw new Exception("Cannot inspect MIDI input");
        return c.name;
    }
    public struct Received { public long ticks; public uint word, driverMs; }
    delegate void Callback(IntPtr h,uint msg,UIntPtr user,UIntPtr data,UIntPtr time);
    static ConcurrentQueue<Received> pending = new ConcurrentQueue<Received>();
    static IntPtr input;
    static Callback callback = Receive;
    static void Receive(IntPtr h,uint msg,UIntPtr user,UIntPtr data,UIntPtr time) {
        if (msg==0x3c3) pending.Enqueue(new Received {
            ticks=Stopwatch.GetTimestamp(), word=(uint)data, driverMs=(uint)time
        });
    }
    [DllImport("winmm.dll")] static extern uint midiInOpen(out IntPtr h,uint id,Callback cb,UIntPtr user,uint flags);
    [DllImport("winmm.dll")] static extern uint midiInStart(IntPtr h);
    [DllImport("winmm.dll")] static extern uint midiInStop(IntPtr h);
    [DllImport("winmm.dll")] static extern uint midiInClose(IntPtr h);
    public static void Listen(uint id) {
        pending = new ConcurrentQueue<Received>();
        if (midiInOpen(out input,id,callback,UIntPtr.Zero,0x30000)!=0)
            throw new Exception("Return port unavailable");
        if (midiInStart(input)!=0) {
            midiInClose(input);
            throw new Exception("Cannot start MIDI input");
        }
    }
    public static Received[] Finish() {
        midiInStop(input);
        midiInClose(input);
        return pending.ToArray();
    }
    public static string Name(uint id) {
        OutCaps c;
        if (midiOutGetDevCapsW((UIntPtr)id,out c,(uint)Marshal.SizeOf(typeof(OutCaps)))!=0)
            throw new Exception("Cannot inspect MIDI device");
        return c.name;
    }
}
'@
}
$ports = @(for ($i = 0; $i -lt [BenchMidi]::midiOutGetNumDevs(); $i++) {
    [pscustomobject]@{Index=$i;Name=[BenchMidi]::Name($i)}
})
$inputs = @(for ($i = 0; $i -lt [BenchMidi]::midiInGetNumDevs(); $i++) {
    [pscustomobject]@{Index=$i;Name=[BenchMidi]::InputName($i)}
})
if (-not $Send -and -not $Check) {
    $ports | Select-Object @{Name='Direction';Expression={'Out'}},Index,Name
    $inputs | Select-Object @{Name='Direction';Expression={'In'}},Index,Name
    return
}
$scriptData = Get-Content -Raw -LiteralPath $ScriptPath | ConvertFrom-Json
if ($scriptData.kind -ne 'phase2-mpe-v1' -or $scriptData.rate -notin 44100,48000) {throw 'Expected a Phase 2 wire script.'}
$last = -1
$queue = @(foreach ($row in $scriptData.messages) {
    $bytes = $row.bytes
    if ($bytes.Count -ne 3 -or $bytes[0] -notin 128..239 -or ($bytes[0] -band 15) -gt 6 -or
        ($bytes[0] -band 240) -notin 128,144,176,224 -or $bytes[1] -notin 0..127 -or $bytes[2] -notin 0..127 -or
        $row.d -lt $last -or $row.d -gt (4 * $scriptData.rate)) { throw 'Invalid test sequence.' }
    $last = $row.d
    [pscustomobject]@{d=$row.d; word=($bytes[0] + 256*$bytes[1] + 65536*$bytes[2]); sentTicks=$null; doneTicks=$null; result=$null}
})
if ($queue.Count -eq 0) {throw 'Empty script.'}
if ($Check) { [pscustomobject]@{Prepared=$queue.Count;Sent=0}; return }
$target = @($ports | Where-Object Name -CEQ $Port)
if ($target.Count -ne 1 -or -not $Port -or $Port -eq 'Microsoft GS Wavetable Synth') {
    throw 'Choose one uniquely named dedicated loopback port.'
}
$source = @($inputs | Where-Object Name -CEQ $ReturnPort)
if ($ReturnPort -and $source.Count -ne 1) {throw 'Choose one dedicated return endpoint.'}
if (-not $LogPath -or (Test-Path -LiteralPath $LogPath) -or
    -not (Test-Path -LiteralPath (Split-Path -Parent $LogPath) -PathType Container)) {
    throw 'Specify a new log file in an existing folder.'
}
$h = [IntPtr]::Zero
$freq = [Diagnostics.Stopwatch]::Frequency
$log = [ordered]@{port=$Port; rate=$scriptData.rate; ticksPerSecond=$freq; sha256=(Get-FileHash -LiteralPath $ScriptPath).Hash; messages=$queue}
if ([BenchMidi]::midiOutOpen([ref]$h,$target[0].Index,[IntPtr]::Zero,[IntPtr]::Zero,0) -ne 0) {throw 'Port unavailable.'}
$complete = $false
$listening = $false
try {
    if ($ReturnPort) {
        [BenchMidi]::Listen($source[0].Index)
        $listening = $true
    }
    $epoch = [Diagnostics.Stopwatch]::GetTimestamp()
    $log.epoch = $epoch
    foreach ($item in $queue) {
        $until = $epoch + $item.d * $freq / $scriptData.rate
        while ([Diagnostics.Stopwatch]::GetTimestamp() -lt $until) { [Threading.Thread]::SpinWait(64) }
        $item.sentTicks = [Diagnostics.Stopwatch]::GetTimestamp() - $epoch
        $item.result = [BenchMidi]::midiOutShortMsg($h,$item.word)
        $item.doneTicks = [Diagnostics.Stopwatch]::GetTimestamp() - $epoch
        if ($item.result -ne 0) { throw 'MIDI output rejected.' }
    }
    $complete = $true
    if ($listening) {Start-Sleep -Milliseconds 600}
} finally {
    if (-not $complete) {
        foreach ($ch in 1..6) {
            [void][BenchMidi]::midiOutShortMsg($h,(176+$ch+123*256))
            [void][BenchMidi]::midiOutShortMsg($h,(224+$ch+64*65536))
        }
    }
    [void][BenchMidi]::midiOutClose($h)
    if ($listening) {
        $log.returnPort = $ReturnPort
        $log.received = [BenchMidi]::Finish()
    }
    $log | ConvertTo-Json -Depth 6 | Out-File -LiteralPath $LogPath -Encoding utf8 -NoClobber
}
