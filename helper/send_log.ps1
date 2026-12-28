# KaraokeTool helper - the installation's log to the web site (v1.0.286),
# for a helper installed from the web: the program fetches it from there
# (logs\helpers\<computer>). The key is only sent to the helper's own site.
param([string]$Config, [string]$Log, [string]$Computer)
$ErrorActionPreference = 'Stop'
try {
    $relay = Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json
    $bytes = [IO.File]::ReadAllBytes($Log)
    $sha = [BitConverter]::ToString(
        [Security.Cryptography.SHA256]::Create().ComputeHash($bytes)
    ).Replace('-', '').ToLower()
    $name = Split-Path -Leaf $Log
    $path = [Uri]::EscapeDataString("logs/helpers/$Computer/$name")
    $url = $relay.url.TrimEnd('/') + "/index.php?a=put&path=$path" +
        "&offset=0&final=1&sha256=$sha"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -UseBasicParsing -Method Post -Uri $url -Body $bytes `
        -ContentType 'application/octet-stream' `
        -Headers @{ 'X-KT-Key' = $relay.key } | Out-Null
    exit 0
} catch {
    exit 1
}
