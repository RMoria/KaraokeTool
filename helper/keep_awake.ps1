# KaraokeTool helper: keep this computer awake through an update
# (v1.0.167; v1.0.256 as the owner's KeepAwake.ps1: until a signal).
# Started apart from the helper, and by install_helper.bat, when the tick
# "keep awake" is on (keep_awake.flag). Ends when the new helper gives the
# signal (it holds the computer awake itself then), at the latest after
# -Minutes.
param([string]$Signal = "KaraokeToolHelperAwake", [int]$Minutes = 240)
Add-Type -Namespace KtAwake -Name Power -MemberDefinition @'
[DllImport("kernel32.dll")]
public static extern uint SetThreadExecutionState(uint esFlags);
'@
# ES_CONTINUOUS | ES_SYSTEM_REQUIRED
$flags = [uint32]2147483649
$created = $false
$stop = New-Object System.Threading.EventWaitHandle($false,
    [System.Threading.EventResetMode]::ManualReset, $Signal, [ref]$created)
$end = (Get-Date).AddMinutes($Minutes)
try {
    while ((Get-Date) -lt $end) {
        [KtAwake.Power]::SetThreadExecutionState($flags) | Out-Null
        if ($stop.WaitOne(30000)) { break }
    }
} finally {
    [KtAwake.Power]::SetThreadExecutionState([uint32]2147483648) | Out-Null
    $stop.Dispose()
}
