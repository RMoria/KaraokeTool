# KaraokeTool helper: keep this computer awake while an update installs
# (v1.0.167). Started by the helper and by install_helper.bat when the tick
# "no sleep" is on (keep_awake.flag). Ends when the installation's lock is
# gone (and three minutes after, the new helper takes over), at the latest
# after -Minutes.
param([string]$Lock, [int]$Minutes = 240)
Add-Type -Namespace KtAwake -Name Power -MemberDefinition @'
[DllImport("kernel32.dll")]
public static extern uint SetThreadExecutionState(uint esFlags);
'@
# ES_CONTINUOUS | ES_SYSTEM_REQUIRED
$flags = [uint32]2147483649
$end = (Get-Date).AddMinutes($Minutes)
[KtAwake.Power]::SetThreadExecutionState($flags) | Out-Null
Start-Sleep -Seconds 120
while ((Get-Date) -lt $end -and (Test-Path -LiteralPath $Lock)) {
    [KtAwake.Power]::SetThreadExecutionState($flags) | Out-Null
    Start-Sleep -Seconds 30
}
Start-Sleep -Seconds 180
