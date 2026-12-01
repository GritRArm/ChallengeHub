# Challenge Hub selftest for Windows: checks this PC, WSL2 and (when installed) the hub and its sandbox.
# Prints PASS / WARN / FAIL lines, then a RESULT line. Run it by double-clicking selftest.bat.
# Safe to run any time, also BEFORE installing (then it only checks the PC).
param([switch]$NoPause)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $here 'chub-common.ps1')
$info = Read-BundleInfo $here
if (-not $info.ContainsKey('VERSION')) { $info = Read-BundleInfo $script:HomeDir }
$port = 8090
$cfgFile = Join-Path $script:HomeDir 'config.json'
if (Test-Path $cfgFile) { try { $port = [int](Get-Content $cfgFile -Raw | ConvertFrom-Json).port } catch { } }

function Run-Check([string]$Name, [scriptblock]$Body) {
    try { & $Body } catch { Write-Fail2 ($Name + ': the check itself stopped: ' + $_.Exception.Message) 'Send selftest-report.txt to the person who helps you.' }
}

Write-Host ''
Write-Host 'Challenge Hub selftest for Windows' -ForegroundColor Cyan
Write-Host (Get-Date -Format 'yyyy-MM-dd HH:mm') ; [void]$script:ReportLines.Add('Challenge Hub selftest ' + (Get-Date -Format 'yyyy-MM-dd HH:mm'))

# ---------------------------------------------------------------------------------------------------------- 1. the PC
Write-Step '1. This PC'
Run-Check 'windows' {
    $os = Get-CimInstance Win32_OperatingSystem
    $build = [int]$os.BuildNumber
    $isServer = ($os.ProductType -ne 1)
    $line = ('{0} (build {1})' -f $os.Caption, $build)
    if ($build -lt 19045 -and -not ($isServer -and $build -ge 20348)) {
        Write-Fail2 ('Windows is too old for WSL2: ' + $line) 'Challenge Hub needs Windows 10 22H2 (build 19045) or newer, Windows 11, or Windows Server 2022. Update Windows, or use a Linux PC or the Linux USB stick instead (O-04).'
    } elseif ($isServer -and $build -lt 20348) {
        Write-Fail2 ('Windows Server 2019 or older cannot run WSL2: ' + $line) 'Use a Linux PC or a newer Windows (O-04).'
    } else { Write-Pass ('Windows version is supported: ' + $line) }
    $sMode = $false
    try { $sMode = ((Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -ErrorAction Stop).SkuPolicyRequired -eq 1) } catch { }
    if ($sMode) { Write-Fail2 'Windows is in S mode (only Store apps allowed).' 'S mode cannot run WSL. Switch out of S mode (Settings > Activation, free) or use a Linux PC.' }
}
Run-Check 'cpu' {
    $arch = (Get-CimInstance Win32_Processor | Select-Object -First 1).Architecture
    if ($arch -eq 9) { Write-Pass 'CPU is 64-bit Intel/AMD (x86-64).' }
    else { Write-Fail2 ('CPU type code ' + $arch + ' is not x86-64 (ARM?).') 'This bundle needs an Intel/AMD PC (O-02).' }
    $cs = Get-CimInstance Win32_ComputerSystem
    $ram = [math]::Round($cs.TotalPhysicalMemory / 1GB, 1)
    if ($ram -lt 4) { Write-Fail2 ('Only ' + $ram + ' GB of memory.') 'At least 8 GB is recommended; 4 GB is the absolute minimum.' }
    elseif ($ram -lt 8) { Write-Warn2 ('Only ' + $ram + ' GB of memory: it works for small classes only (8 GB or more is better).') }
    else { Write-Pass ('Memory: ' + $ram + ' GB.') }
    $cores = [int]$cs.NumberOfLogicalProcessors
    if ($cores -lt 4) { Write-Warn2 ('Only ' + $cores + ' CPU threads: evaluations will be slow (4 or more is better).') } else { Write-Pass ('CPU threads: ' + $cores + '.') }
}
Run-Check 'virtualization' {
    $cs = Get-CimInstance Win32_ComputerSystem
    $fw = (Get-CimInstance Win32_Processor | Select-Object -First 1).VirtualizationFirmwareEnabled
    $isVm = ($cs.Model -match 'Virtual|VMware|KVM|QEMU|VirtualBox') -or ($cs.Manufacturer -match 'QEMU|VMware|Xen|innotek|Microsoft Corporation' -and $cs.Model -match 'Virtual')
    if ($cs.HypervisorPresent -or $fw) { Write-Pass 'Virtualization is switched on.' }
    elseif ($isVm) { Write-Fail2 'This PC is itself a virtual machine and virtualization is not passed through.' 'In the host (VMware/VirtualBox/Hyper-V) switch on nested virtualization for this VM, or use a real PC (O-04).' }
    else { Write-Fail2 'Virtualization is switched OFF in the BIOS/UEFI.' 'Restart the PC, press the BIOS key at start (Del, F2, F10 or Esc), switch on "Intel Virtualization Technology (VT-x)" or "SVM Mode" (AMD), save, and run this again. If your IT department locked the BIOS, ask them (O-04).' }
}
Run-Check 'features' {
    if (-not (Test-IsAdmin)) { Write-Warn2 'Windows features not checked (this window is not running as administrator; selftest.bat normally asks for it).'; return }
    foreach ($f in @('VirtualMachinePlatform', 'Microsoft-Windows-Subsystem-Linux')) {
        $s = (Get-WindowsOptionalFeature -Online -FeatureName $f -ErrorAction Stop).State
        if ($s -eq 'Enabled') { Write-Pass ('Windows feature ' + $f + ' is on.') }
        elseif ($s -match 'Pending') { Write-Warn2 ('Windows feature ' + $f + ' is waiting for a restart.') }
        else { Write-Fail2 ('Windows feature ' + $f + ' is off (' + $s + ').') 'Run install.bat: it switches the feature on and restarts the PC. If it is blocked by your IT department (group policy) ask them to allow WSL (O-04).' }
    }
}
Run-Check 'wsl' {
    $v = Get-WslVersionInfo
    if ($null -eq $v) {
        Write-Fail2 'WSL is not installed (or too old: "wsl --version" does not work).' 'Run install.bat: it installs WSL from this USB folder, no internet needed.'
    } elseif ($v.Version -lt [version]'2.0.0') { Write-Fail2 ('WSL version ' + $v.Version + ' is too old.') 'Run install.bat; it installs the bundled newer WSL.' }
    else { Write-Pass ('WSL is installed, version ' + $v.Version + ' (WSL2 kernel included).') }
    $wc = Read-WslConfig
    if ($null -ne $wc) {
        Write-Pass ('An existing .wslconfig was found and is left untouched (' + $wc.Path + ').')
        if ($null -ne $wc.MemoryGB -and $wc.MemoryGB -lt 4) { Write-Warn2 ('.wslconfig limits WSL to ' + $wc.MemoryGB + ' GB of memory. Challenge Hub works better with 6 GB or more. Edit memory= in that file yourself, then run: wsl --shutdown (O-06).') }
        if ($null -ne $wc.Processors -and $wc.Processors -lt 3) { Write-Warn2 ('.wslconfig limits WSL to ' + $wc.Processors + ' processors; evaluations need at least 3. Edit processors= yourself (O-06).') }
    }
}
Run-Check 'disk' {
    $c = Get-PSDrive -Name C -ErrorAction Stop
    $free = [math]::Round($c.Free / 1GB, 0)
    if ($free -lt 20) { Write-Fail2 ('Only ' + $free + ' GB free on C:.') 'At least 20 GB are needed (50 GB or more is better). Free some space (O-11).' }
    elseif ($free -lt 50) { Write-Warn2 ($free.ToString() + ' GB free on C:. It works, but 50 GB or more is better.') }
    else { Write-Pass ($free.ToString() + ' GB free on C:.') }
}
Run-Check 'clock' {
    if ($info.ContainsKey('BUILD_EPOCH')) {
        $built = [DateTimeOffset]::FromUnixTimeSeconds([int64]$info['BUILD_EPOCH']).UtcDateTime
        $now = (Get-Date).ToUniversalTime()
        if ($now -lt $built.AddDays(-1)) { Write-Fail2 ('The Windows clock (' + $now.ToString('yyyy-MM-dd') + ') is earlier than the bundle date (' + $built.ToString('yyyy-MM-dd') + ').') 'Set the correct date and time in Windows first (O-16).' }
        else { Write-Pass ('The Windows clock looks right (' + $now.ToString('yyyy-MM-dd HH:mm') + ' UTC).') }
    } else { Write-Pass ('Windows clock: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm') + '.') }
}

# ---------------------------------------------------------------------------------------------------------- 2. the hub
Write-Step '2. Challenge Hub inside WSL'
$installed = $false
try { $installed = Test-DistroExists } catch { }
if (-not $installed) {
    Write-Warn2 'Challenge Hub is not installed yet (no WSL distro named chub). Only the PC was checked. Run install.bat next; the sandbox tests run after the installation.'
} else {
    Run-Check 'distro' {
        $r = Invoke-WslManage @('--list', '--verbose')
        $line = ($r.Out -split "`r?`n" | Where-Object { $_ -match '\bchub\b' } | Select-Object -First 1)
        if ($line -match '\s2\s*$') { Write-Pass 'The chub distro is a WSL2 distro.' } else { Write-Fail2 ('The chub distro is not WSL version 2: ' + $line) 'Run: wsl --set-version chub 2   (or re-run install.bat).' }
        $t = Invoke-InDistro 'systemctl is-system-running --wait 2>/dev/null; true'
        if ($t.Out -match 'running|degraded') { Write-Pass ('The distro is running (systemd: ' + ($t.Out -split "`r?`n" | Select-Object -Last 1) + ').') }
        else { Write-Fail2 ('The distro did not start properly: ' + $t.Out) 'Run: wsl --shutdown, then run selftest again. If it repeats, send the report.' }
    }
    Run-Check 'services' {
        $s = Invoke-InDistro 'chub start >/dev/null 2>&1; systemctl is-active chub-engine challenge-hub 2>&1 | tr "\n" " "'
        if ($s.Out -match '^active active') { Write-Pass 'The sandbox engine and the hub services are running.' }
        else { Write-Fail2 ('Services are not active: ' + $s.Out) 'Run: wsl -d chub -u root -- chub logs hub   and   chub logs engine.' }
    }
    Run-Check 'sandbox' {
        Write-Info 'running the sandbox probe and a sample miner (about 30 seconds) ...'
        $r = Invoke-InDistro 'chub selftest --json'
        $json = $null
        try { $json = $r.Out | ConvertFrom-Json } catch { }
        if ($null -eq $json) { Write-Fail2 ('The sandbox selftest gave no result: ' + $r.Out) 'Run: wsl -d chub -u root -- chub selftest'; return }
        foreach ($c in $json.checks) {
            if ($c.ok -and $c.level -eq 'warn') { Write-Warn2 ($c.name + ': ' + $c.detail) }
            elseif ($c.ok) { Write-Pass ($c.name + ': ' + $c.detail) }
            else { Write-Fail2 ($c.name + ': ' + $c.detail) $c.fix }
        }
        if ($json.echo_baseline_ms) { Write-Info ('echo baseline: ' + $json.echo_baseline_ms + ' ms (saved in the hub)') }
    }
    Run-Check 'wslclock' {
        $inside = [int64](Invoke-InDistro 'date +%s').Out
        $win = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        $d = [math]::Abs($inside - $win)
        if ($d -le 120) { Write-Pass ('The clock inside WSL matches Windows (difference ' + $d + ' s).') }
        else { Write-Warn2 ('The clock inside WSL differs from Windows by ' + $d + ' seconds (happens after sleep).') ; Write-Info 'Fix: run  wsl --shutdown  and start again (install.bat repair does it).' }
    }
    Run-Check 'port' {
        $okLocal = Test-HubHealth 'localhost' $port
        if ($okLocal) { Write-Pass ('The hub answers on this PC (http://localhost:' + $port + '/).') }
        else { Write-Fail2 ('The hub does not answer on http://localhost:' + $port + '/.') 'Wait a minute after starting the PC; then run: wsl -d chub -u root -- chub status' }
        $wc = Read-WslConfig
        $mirrored = ($null -ne $wc -and $wc.Networking -eq 'mirrored')
        $rules = @(Get-PortProxyRules | Where-Object { $_.ListenPort -eq $port })
        $lan = @(Get-LanAddresses)
        if ($lan.Count -eq 0) { Write-Warn2 'No network address was found. Plug in the network cable or join the Wi-Fi so students can connect.' }
        foreach ($ip in $lan) {
            if (Test-HubHealth $ip $port) { Write-Pass ('Students can reach the hub at http://' + $ip + ':' + $port + '/ (tested from this PC).') }
            else { Write-Fail2 ('http://' + $ip + ':' + $port + '/ does not answer.') 'The port forwarding or the firewall rule is missing. Run install.bat again (repair), or start the task "ChallengeHub keep-alive" in Task Scheduler.' }
        }
        if ($rules.Count -gt 0 -or -not $mirrored) {
            # S-02: with port forwarding every student arrives from the same address, so the per-address limits must be off
            $set = Invoke-InDistro 'chub set-setting per_ip_limits false'
            if ($set.Code -eq 0) { Write-Pass 'Port forwarding detected: per-address sign-in limits are switched OFF in the hub (limits per account stay on, S-02).' }
            else { Write-Warn2 ('Could not tell the hub to switch off per-address limits: ' + $set.Out) }
        } else {
            Write-Pass 'Mirrored networking: students keep their own addresses (per-address limits stay on).'
        }
    }
    Run-Check 'diskwsl' {
        $r = Invoke-InDistro "df -BG --output=avail /opt/challenge-hub | tail -1 | tr -dc 0-9"
        if ($r.Out -match '^\d+$') {
            $g = [int]$r.Out
            if ($g -lt 5) { Write-Fail2 ('Only ' + $g + ' GB free inside WSL.') 'Free disk space on C: (the WSL disk grows on demand).' } else { Write-Pass ($g.ToString() + ' GB free for the data inside WSL.') }
        }
    }
}

# ---------------------------------------------------------------------------------------------------------- result
Write-Host ''
$path = Save-Report 'selftest-report.txt'
if ($script:Failures -eq 0) { Write-Host 'RESULT: PASS - this PC can run Challenge Hub.' -ForegroundColor Green; [void]$script:ReportLines.Add('RESULT: PASS') }
else { Write-Host ('RESULT: FAIL - ' + $script:Failures + ' problem(s). Read the "What to do" lines above.') -ForegroundColor Red; [void]$script:ReportLines.Add('RESULT: FAIL') }
$path = Save-Report 'selftest-report.txt'
if ($path) { Write-Host ('A copy of this report: ' + $path) }
if ($script:Failures -eq 0) { exit 0 } else { exit 1 }
