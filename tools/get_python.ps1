# KaraokeTool - Python 3.13 from python.org (v1.0.286), when winget brings
# none: the newest 3.13 release that has a Windows installer, for this
# user, silent, on the PATH, with the py launcher.
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$base = 'https://www.python.org/ftp/python/'
try {
    $listing = Invoke-WebRequest -UseBasicParsing -Uri $base
} catch {
    Write-Output "python.org not reached: $($_.Exception.Message)"
    exit 1
}
$versions = $listing.Links | ForEach-Object { $_.href } |
    Where-Object { $_ -match '^3\.13\.\d+/$' } |
    ForEach-Object { [version]$_.TrimEnd('/') } |
    Sort-Object -Descending
foreach ($v in $versions) {
    $url = "$base$v/python-$v-amd64.exe"
    $file = Join-Path $env:TEMP "python-$v-amd64.exe"
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $file
    } catch {
        continue
    }
    Write-Output "Installing Python $v from $url"
    $run = Start-Process -FilePath $file -Wait -PassThru -ArgumentList @(
        '/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_launcher=1',
        'InstallLauncherAllUsers=0', 'Include_test=0')
    Remove-Item -LiteralPath $file -ErrorAction SilentlyContinue
    Write-Output "Python installer ended with $($run.ExitCode)"
    exit $run.ExitCode
}
Write-Output 'No Python 3.13 installer found on python.org'
exit 1
