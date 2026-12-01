# Runs at Windows start-up / sign-in as a scheduled task ("ChallengeHub keep-alive").
# It keeps the WSL distro "chub" alive (WSL stops an idle distro), starts the services, and re-points the
# network port forwarding whenever the WSL address changes (O-21, O-26). Log: C:\ChallengeHub\boot.log
$ErrorActionPreference = 'Continue'
$HomeDir = 'C:\ChallengeHub'
. (Join-Path $HomeDir 'chub-common.ps1')
$log = Join-Path $HomeDir 'boot.log'
function Log([string]$m) {
    $line = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $m
    try {
        if ((Test-Path $log) -and ((Get-Item $log).Length -gt 1MB)) { Move-Item -Force $log ($log + '.1') }
        Add-Content -Path $log -Value $line
    } catch { }
}
$cfg = Get-Content (Join-Path $HomeDir 'config.json') -Raw | ConvertFrom-Json
$port = [int]$cfg.port
$mirrored = [bool]$cfg.mirrored
Log ('boot task start, port ' + $port)

# 1. start the distro and its services
$ok = $false
for ($i = 0; $i -lt 30 -and -not $ok; $i++) {
    $r = Invoke-InDistro 'systemctl is-system-running --wait 2>/dev/null; chub start >/dev/null 2>&1; echo started'
    if ($r.Out -match 'started') { $ok = $true } else { Start-Sleep -Seconds 4 }
}
if (-not $ok) { Log 'the distro did not start; the task will retry'; exit 1 }
Log 'distro and services are up'

# 2. keep the distro alive: this process lives as long as the task
$keep = Start-Process -FilePath 'wsl.exe' -ArgumentList @('-d', 'chub', '-u', 'root', '--exec', '/bin/sleep', 'infinity') -WindowStyle Hidden -PassThru

# 3. port forwarding follows the WSL address
$lastIp = ''
while ($true) {
    if ($keep.HasExited) { Log 'the keep-alive process ended; exiting so the task restarts'; exit 1 }
    if (-not $mirrored) {
        $ip = Get-WslIPv4
        if ($ip -and $ip -ne $lastIp) {
            try { Set-PortProxy $port $ip; Log ('port forwarding 0.0.0.0:' + $port + ' -> ' + $ip); $lastIp = $ip } catch { Log ('portproxy failed: ' + $_.Exception.Message) }
        }
    }
    if (-not (Test-HubHealth 'localhost' $port 3)) {
        Log 'the hub does not answer; asking chub to start it'
        [void](Invoke-InDistro 'chub start >/dev/null 2>&1')
    }
    Start-Sleep -Seconds 30
}
