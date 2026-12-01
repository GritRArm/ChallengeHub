# Challenge Hub installer for Windows 10/11 and Windows Server 2022: puts the whole hub into one WSL2 distro "chub".
# No internet needed. Start it with install.bat (it asks for administrator rights).
#
#   install.bat                 install, or repair / upgrade when it is already installed (data is kept)
#   install.bat -Port 8091      another web port
#   install.bat -Yes            do not ask questions (answers: yes to firewall and never-sleep, task at sign-in only)
#   install.bat -Uninstall      remove task, port forwarding, firewall rule; the distro only after you type DELETE
#   install.bat -Mirrored       (advanced, Windows 11 22H2+, only when no .wslconfig exists) use mirrored networking
#
# Order: every check first, then the changes. Windows features need a restart: the installer restarts the PC and
# continues by itself after sign-in (RunOnce). Nothing in this file touches an existing .wslconfig.
param(
    [int]$Port = 8090,
    [switch]$Yes,
    [switch]$Resume,
    [switch]$Uninstall,
    [switch]$Mirrored,
    [switch]$SkipManifest,
    [string]$TaskUser = ''
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $here 'chub-common.ps1')
$usbRoot = Split-Path -Parent $here
$info = Read-BundleInfo $here
$HomeDir = $script:HomeDir
$TaskName = 'ChallengeHub keep-alive'
$FwName = 'Challenge Hub (local network)'

if (-not (Test-Path $HomeDir)) { New-Item -ItemType Directory -Path $HomeDir -Force | Out-Null }
try { Start-Transcript -Path (Join-Path $HomeDir 'install.log') -Append | Out-Null } catch { }

function Ask([string]$Question, [bool]$Default) {
    if ($Yes) { return $Default }
    $suffix = if ($Default) { ' [Y/n] ' } else { ' [y/N] ' }
    $a = Read-Host ($Question + $suffix)
    if (-not $a) { return $Default }
    return ($a -match '^(y|yes|j|ja|s|si|o|oui)$')
}

function Remove-Everything {
    Write-Step 'Removing Challenge Hub from this PC'
    try { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction Stop; Write-Pass 'scheduled task removed' } catch { Write-Info 'no scheduled task found' }
    try { Remove-NetFirewallRule -DisplayName $FwName -ErrorAction Stop; Write-Pass 'firewall rule removed' } catch { Write-Info 'no firewall rule found' }
    & netsh.exe interface portproxy delete v4tov4 listenport=$Port listenaddress=0.0.0.0 2>&1 | Out-Null
    Write-Pass 'port forwarding removed'
    if (Test-DistroExists) {
        Write-Host ''
        Write-Host 'The distro "chub" holds ALL the data (accounts, images, labels, scores, backups made inside).' -ForegroundColor Yellow
        $a = Read-Host 'Type DELETE to remove it for good, or press Enter to keep it'
        if ($a -ceq 'DELETE') { [void](Invoke-WslManage @('--unregister', $script:Distro)); Write-Pass 'distro removed' }
        else { Write-Info 'distro kept. To remove it later: wsl --unregister chub' }
    }
}

function Restart-AndResume([string]$Why) {
    # RunOnce runs after the next sign-in. It starts install.bat again, which asks for administrator rights again.
    $cmd = 'cmd.exe /c start "" "' + (Join-Path $here 'install.bat') + '" -Resume -Port ' + $Port + $(if ($Yes) { ' -Yes' } else { '' })
    New-Item -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce' -Force | Out-Null
    Set-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce' -Name 'ChallengeHubResume' -Value $cmd
    Write-Host ''
    Write-Host ($Why + ' The PC must restart once. After you sign in again, the installer continues by itself (Windows will ask for administrator rights again).') -ForegroundColor Yellow
    if (Ask 'Restart now?' $true) { Stop-Transcript | Out-Null; & shutdown.exe /r /t 20 /c 'Challenge Hub: restart to finish installing Windows features. Cancel with: shutdown /a'; exit 3010 }
    Write-Host 'Restart the PC yourself, then sign in; the installer will continue.'
    exit 3010
}

try {
    if (-not (Test-IsAdmin)) { Stop-Install 'Administrator rights are needed (once).' 'Close this window and double-click install.bat; say Yes when Windows asks (O-03).' }
    if ($Uninstall) { Remove-Everything; return }

    $version = if ($info.ContainsKey('VERSION')) { $info['VERSION'] } else { 'unknown' }
    Write-Host ''
    Write-Host ('Challenge Hub ' + $version + ' - Windows installer') -ForegroundColor Cyan
    if ($Resume) { Write-Info 'continuing after the restart' }
    try { Remove-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce' -Name 'ChallengeHubResume' -ErrorAction SilentlyContinue } catch { }

    # ------------------------------------------------------------------------------------------ 1. is this PC suitable
    Write-Step '1. Is this PC suitable?'
    Write-Pass 'running as administrator'
    $os = Get-CimInstance Win32_OperatingSystem
    $build = [int]$os.BuildNumber
    $isServer = ($os.ProductType -ne 1)
    if ($isServer -and $build -lt 20348) { Stop-Install ('Windows Server 2019 or older cannot run WSL2 (' + $os.Caption + ').') 'Use a Linux PC or a newer Windows (O-04).' }
    if (-not $isServer -and $build -lt 19045) { Stop-Install ('Windows is too old (build ' + $build + ').') 'Update to Windows 10 22H2 or Windows 11, or use a Linux PC (O-04).' }
    Write-Pass ($os.Caption + ' (build ' + $build + ')')
    $sMode = $false
    try { $sMode = ((Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -ErrorAction Stop).SkuPolicyRequired -eq 1) } catch { }
    if ($sMode) { Stop-Install 'Windows is in S mode.' 'S mode cannot run WSL. Switch out of S mode (free, Settings > Activation) or use a Linux PC (O-04).' }
    $arch = (Get-CimInstance Win32_Processor | Select-Object -First 1).Architecture
    if ($arch -ne 9) { Stop-Install 'This PC does not have an Intel/AMD 64-bit CPU (ARM?).' 'This bundle needs x86-64 (O-02).' }
    Write-Pass 'CPU is x86-64'

    $cs = Get-CimInstance Win32_ComputerSystem
    $ram = [math]::Round($cs.TotalPhysicalMemory / 1GB, 1)
    if ($ram -lt 4) { Stop-Install ('Only ' + $ram + ' GB of memory.') 'At least 4 GB are needed; 8 GB or more is recommended.' }
    if ($ram -lt 8) { Write-Warn2 ('Only ' + $ram + ' GB of memory: fine for a small class; 8 GB or more is better.') } else { Write-Pass ('Memory ' + $ram + ' GB') }

    $freeC = [math]::Round((Get-PSDrive -Name C).Free / 1GB, 0)
    if ($freeC -lt 20) { Stop-Install ('Only ' + $freeC + ' GB free on C:.') 'At least 20 GB are needed. Free some space and run install.bat again (O-11).' }
    if ($freeC -lt 50) { Write-Warn2 ($freeC.ToString() + ' GB free on C:. 50 GB or more is better.') } else { Write-Pass ($freeC.ToString() + ' GB free on C:') }

    if ($info.ContainsKey('BUILD_EPOCH')) {
        $built = [DateTimeOffset]::FromUnixTimeSeconds([int64]$info['BUILD_EPOCH']).UtcDateTime
        if ((Get-Date).ToUniversalTime() -lt $built.AddDays(-1)) { Stop-Install ('The PC clock is earlier than the date this bundle was made (' + $built.ToString('yyyy-MM-dd') + ').') 'Set the correct date and time in Windows first, then run install.bat again (O-16).' }
        Write-Pass 'the PC clock looks right'
    }
    $hv = ($cs.HypervisorPresent -or (Get-CimInstance Win32_Processor | Select-Object -First 1).VirtualizationFirmwareEnabled)
    if (-not $hv) {
        if ($cs.Model -match 'Virtual|VMware|KVM|QEMU|VirtualBox') { Stop-Install 'This PC is a virtual machine without nested virtualization.' 'Switch on nested virtualization in the host (VMware/VirtualBox/Hyper-V), or install on a real PC or on Linux (O-04).' }
        Stop-Install 'Virtualization is switched OFF in the BIOS/UEFI.' 'Restart, press the BIOS key at start (Del, F2, F10 or Esc), switch on "Intel Virtualization Technology (VT-x)" or "SVM Mode" (AMD), save, and run install.bat again. If the BIOS is locked by your IT department, ask them. Otherwise use a Linux PC (O-04).'
    }
    Write-Pass 'virtualization is on'

    if (-not $SkipManifest) {
        $mf = Join-Path $usbRoot 'MANIFEST.sha256'
        if (-not (Test-Path $mf)) { Stop-Install 'MANIFEST.sha256 is missing from the USB folder.' 'Copy the whole USB folder again, not only the windows folder (O-01).' }
        Write-Info 'checking every file of the windows part against MANIFEST.sha256 (a minute or two) ...'
        $bad = @()
        foreach ($line in (Get-Content $mf)) {
            if ($line -match '^([0-9a-f]{64})\s+\*?(windows/.+)$') {
                $p = Join-Path $usbRoot ($Matches[2] -replace '/', '\')
                if (-not (Test-Path $p)) { $bad += ($Matches[2] + ' (missing)') }
                elseif ((Get-FileHash -Algorithm SHA256 -Path $p).Hash.ToLower() -ne $Matches[1]) { $bad += ($Matches[2] + ' (damaged)') }
            }
        }
        if ($bad.Count -gt 0) { Stop-Install ('The USB copy is damaged: ' + ($bad -join ', ')) 'Copy the folder from the original again; use another USB stick or cable if it repeats (O-01).' }
        Write-Pass 'all files are intact'
    }
    $wc = Read-WslConfig
    if ($null -ne $wc) {
        Write-Pass ('An existing .wslconfig was found. It stays untouched (' + $wc.Path + ').')
        if ($null -ne $wc.MemoryGB -and $wc.MemoryGB -lt 4) { Write-Warn2 ('It limits WSL to ' + $wc.MemoryGB + ' GB memory. Challenge Hub is happier with 6 GB or more: edit memory= yourself and run  wsl --shutdown  (O-06).') }
    }
    $listening = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listening) {
        $proc = Get-Process -Id $listening.OwningProcess -ErrorAction SilentlyContinue
        $isProxy = (@(Get-PortProxyRules | Where-Object { $_.ListenPort -eq $Port }).Count -gt 0)
        if (-not $isProxy -and -not ($proc -and $proc.ProcessName -match 'wslrelay|wslhost|svchost')) {
            Stop-Install ('Port ' + $Port + ' is already used by ' + $(if ($proc) { $proc.ProcessName + ' (process ' + $proc.Id + ')' } else { 'another program' }) + '.') 'Stop that program, or install with another port: install.bat -Port 8091 (O-12).'
        }
    }
    Write-Pass ('port ' + $Port + ' is free for the hub')

    # ------------------------------------------------------------------------------------------ 2. windows features
    Write-Step '2. Windows features for WSL2'
    $needReboot = $false
    foreach ($f in @('VirtualMachinePlatform', 'Microsoft-Windows-Subsystem-Linux')) {
        $st = (Get-WindowsOptionalFeature -Online -FeatureName $f).State
        if ($st -eq 'Enabled') { Write-Pass ($f + ' is on'); continue }
        if ($st -match 'Pending') { Write-Info ($f + ' waits for a restart'); $needReboot = $true; continue }
        Write-Info ('switching on ' + $f + ' (offline, from Windows itself) ...')
        $ErrorActionPreference = 'Continue'
        $out = & dism.exe /online /enable-feature /featurename:$f /all /norestart 2>&1 | Out-String
        $ErrorActionPreference = 'Stop'
        if ($LASTEXITCODE -eq 3010) { $needReboot = $true; Write-Pass ($f + ' switched on (restart needed)') }
        elseif ($LASTEXITCODE -eq 0) { Write-Pass ($f + ' switched on') }
        else {
            $detail = $out.Trim(); if ($detail.Length -gt 300) { $detail = $detail.Substring(0, 300) }
            Stop-Install ('Windows would not switch on ' + $f + ' (code ' + $LASTEXITCODE + ').') ('Your IT department may block it (group policy), or Windows needs repair (run: sfc /scannow). Use a Linux PC if it cannot be solved (O-04). Details: ' + $detail)
        }
    }
    if ($needReboot) { Restart-AndResume 'Windows features were switched on.' }

    # ------------------------------------------------------------------------------------------ 3. WSL itself
    Write-Step '3. WSL (from the USB folder, no internet)'
    $wslMsi = Join-Path $here $info['WSL_MSI']
    $want = [version]($info['WSL_VERSION'] + '.0')
    $cur = Get-WslVersionInfo
    if ($null -ne $cur -and $cur.Version -ge $want) { Write-Pass ('WSL ' + $cur.Version + ' is already installed') }
    else {
        if (-not (Test-Path $wslMsi)) { Stop-Install ('The WSL installer file is missing: ' + $wslMsi) 'Copy the whole USB folder again (O-01).' }
        Write-Info ('installing WSL ' + $info['WSL_VERSION'] + ' (this takes a minute) ...')
        $p = Start-Process -FilePath 'msiexec.exe' -ArgumentList @('/i', ('"' + $wslMsi + '"'), '/qn', '/norestart', '/l*v', ('"' + (Join-Path $HomeDir 'wsl-install.log') + '"')) -Wait -PassThru
        if ($p.ExitCode -eq 3010) { Write-Pass 'WSL installed (restart needed)'; Restart-AndResume 'WSL was installed.' }
        elseif ($p.ExitCode -ne 0) { Stop-Install ('The WSL installer failed (code ' + $p.ExitCode + ').') ('Look at ' + (Join-Path $HomeDir 'wsl-install.log') + '. Common causes: Windows is too old, or group policy blocks installers (O-04).') }
        $cur = Get-WslVersionInfo
        if ($null -eq $cur) { Restart-AndResume 'WSL was installed but does not answer yet.' }
        Write-Pass ('WSL ' + $cur.Version + ' installed')
    }
    [void](Invoke-WslManage @('--set-default-version', '2'))

    # ------------------------------------------------------------------------------------------ 4. the distro
    Write-Step '4. The Challenge Hub distro "chub"'
    $distroDir = Join-Path $HomeDir 'wsl'
    $mirroredOn = $false
    if (Test-DistroExists) {
        $ver = Invoke-InDistro 'chub version 2>/dev/null'
        Write-Pass ('the distro exists already (hub version ' + $ver.Out + '): repair / upgrade, your data stays')
        if ($ver.Out -and $version -ne 'unknown' -and $ver.Out -ne $version) {
            Write-Info ('upgrading ' + $ver.Out + ' -> ' + $version + ' with the Linux installer (makes a backup first) ...')
            $linuxDir = Join-Path $usbRoot 'linux'
            if (-not (Test-Path (Join-Path $linuxDir 'install.sh'))) { Stop-Install 'linux\install.sh is missing in the USB folder.' 'Copy the whole USB folder.' }
            $wslPath = (Invoke-InDistro ("wslpath -a '" + $linuxDir + "'")).Out
            $up = Invoke-InDistro ("bash '" + $wslPath + "/install.sh' --yes")
            Write-Host $up.Out
            if ($up.Code -ne 0) { Stop-Install 'The upgrade inside WSL failed.' 'Your data is safe (a backup was made). Send C:\ChallengeHub\install.log to the person who helps you.' }
            Write-Pass 'upgraded'
        }
    } else {
        $tar = Join-Path $here 'chub-wsl.tar'
        if (-not (Test-Path $tar)) { Stop-Install 'chub-wsl.tar is missing.' 'Copy the whole USB folder again (O-01).' }
        if ((Test-Path $distroDir) -and (Get-ChildItem $distroDir -Force -ErrorAction SilentlyContinue)) { Stop-Install ('The folder ' + $distroDir + ' is not empty but no distro "chub" is registered.') 'Rename or delete that folder (check first that it holds nothing you need), then run install.bat again.' }
        New-Item -ItemType Directory -Path $distroDir -Force | Out-Null
        if ($Mirrored -and $null -eq $wc -and $build -ge 22621) {
            Set-Content -Path (Join-Path $env:USERPROFILE '.wslconfig') -Value "[wsl2]`r`nnetworkingMode=mirrored`r`n" -Encoding Ascii
            $mirroredOn = $true
            Write-Pass 'created .wslconfig with mirrored networking (there was none before)'
        } elseif ($Mirrored) { Write-Warn2 'Mirrored networking was not used (needs Windows 11 22H2+ and no existing .wslconfig). Port forwarding is used instead.' }
        Write-Info 'importing the distro (1-2 minutes) ...'
        $r = Invoke-WslManage @('--import', $script:Distro, $distroDir, $tar, '--version', '2')
        if ($r.Code -ne 0) {
            $fix = 'Send C:\ChallengeHub\install.log to the person who helps you.'
            if ($r.Out -match '0x80370102|virtualization') { $fix = 'Virtualization is off in the BIOS/UEFI: switch on VT-x / SVM and try again (O-04).' }
            elseif ($r.Out -match '0x8007019e|0x80070003|feature') { $fix = 'The WSL Windows feature is not active yet. Restart the PC and run install.bat again (O-05).' }
            elseif ($r.Out -match 'space|0x80070070') { $fix = 'The disk is full. Free space on C: (O-11).' }
            Stop-Install ('wsl --import failed: ' + $r.Out) $fix
        }
        Write-Pass 'distro "chub" imported'
    }
    Write-Info 'starting the distro ...'
    $t = Invoke-InDistro 'systemctl is-system-running --wait 2>/dev/null; true'
    if ($t.Out -notmatch 'running|degraded') { Stop-Install ('The distro did not start properly (' + $t.Out + ').') 'Run: wsl --shutdown   then run install.bat again. If it repeats, send C:\ChallengeHub\install.log.' }
    Write-Pass 'the distro runs with systemd'
    $wcNow = Read-WslConfig
    if ($null -ne $wcNow -and $wcNow.Networking -eq 'mirrored') { $mirroredOn = $true }

    # ------------------------------------------------------------------------------------------ 5. Windows side
    Write-Step '5. Start-up task, port forwarding, firewall'
    Copy-Item -Path (Join-Path $here 'chub-common.ps1') -Destination $HomeDir -Force
    Copy-Item -Path (Join-Path $here 'chub-boot.ps1') -Destination $HomeDir -Force
    Copy-Item -Path (Join-Path $here 'selftest.ps1') -Destination $HomeDir -Force
    Copy-Item -Path (Join-Path $here 'bundle.info') -Destination $HomeDir -Force
    $cfgObj = New-Object psobject -Property @{ port = $Port; distro = $script:Distro; mirrored = $mirroredOn; version = $version }
    Set-Content -Path (Join-Path $HomeDir 'config.json') -Value ($cfgObj | ConvertTo-Json) -Encoding Ascii
    if ($Port -ne 8090) { [void](Invoke-InDistro ('chub set-port ' + $Port)) }

    $user = if ($TaskUser) { $TaskUser } else { $env:USERDOMAIN + '\' + $env:USERNAME }
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + (Join-Path $HomeDir 'chub-boot.ps1') + '"')
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
    $plain = $null
    if (-not $Yes) {
        Write-Host ''
        Write-Host ('The distro belongs to the Windows user ' + $user + '. To start the hub when the PC starts, BEFORE anyone signs in,') -ForegroundColor Yellow
        Write-Host 'Windows needs that user''s password for the task. Press Enter to skip: then the hub starts when this user signs in.' -ForegroundColor Yellow
        $sec = Read-Host 'Windows password (hidden)' -AsSecureString
        if ($sec.Length -gt 0) { $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)) }
    }
    try { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue } catch { }
    if ($plain) {
        $trigger = New-ScheduledTaskTrigger -AtStartup
        Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -User $user -Password $plain -RunLevel Highest -Description 'Keeps the Challenge Hub WSL distro alive and forwards the web port.' | Out-Null
        Write-Pass ('task "' + $TaskName + '" starts at power-on as ' + $user)
    } else {
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
        $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
        Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Keeps the Challenge Hub WSL distro alive and forwards the web port.' | Out-Null
        Write-Pass ('task "' + $TaskName + '" starts when ' + $user + ' signs in (set the PC to sign in automatically if nobody is there)')
    }
    $plain = $null

    if (-not $mirroredOn) {
        $ip = Get-WslIPv4
        if (-not $ip) { Stop-Install 'The WSL network address could not be read.' 'Run: wsl --shutdown   then run install.bat again.' }
        Set-PortProxy $Port $ip
        Write-Pass ('port forwarding 0.0.0.0:' + $Port + ' -> ' + $ip + ' (refreshed at every start by the task)')
    } else { Write-Pass 'mirrored networking: no port forwarding needed' }

    if (Ask ('Allow other computers on this network (local subnet only) to open port ' + $Port + ' in the Windows firewall?') $true) {
        try { Remove-NetFirewallRule -DisplayName $FwName -ErrorAction SilentlyContinue } catch { }
        New-NetFirewallRule -DisplayName $FwName -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -RemoteAddress LocalSubnet -Profile Any -Description 'Challenge Hub web port, local subnet only' | Out-Null
        Write-Pass ('firewall rule "' + $FwName + '" added (local subnet only, all network types)')
    } else { Write-Warn2 ('No firewall rule added: students cannot connect until you allow port ' + $Port + ' yourself (O-28).') }

    if (Ask 'Stop this PC from going to sleep while it is plugged in (needed during a challenge)?' $true) {
        & powercfg.exe /change standby-timeout-ac 0 | Out-Null
        & powercfg.exe /change hibernate-timeout-ac 0 | Out-Null
        Write-Pass 'sleep and hibernate are off while on mains power (O-24)'
    } else { Write-Warn2 'The PC may go to sleep and the hub stops while it sleeps (O-24).' }
    Write-Info 'Antivirus: if the hub is slow to start, ask IT to exclude C:\ChallengeHub and the process wsl.exe from scanning (O-15).'

    # ------------------------------------------------------------------------------------------ 6. try it
    Write-Step '6. Check'
    $up = $false
    for ($i = 0; $i -lt 40 -and -not $up; $i++) { $up = Test-HubHealth 'localhost' $Port 3; if (-not $up) { Start-Sleep -Seconds 3 } }
    if ($up) { Write-Pass ('the hub answers on http://localhost:' + $Port + '/') } else { Write-Fail2 'the hub does not answer yet.' 'Run: wsl -d chub -u root -- chub status' }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'selftest.ps1') -NoPause
    $stRc = $LASTEXITCODE
    $code = (Invoke-InDistro 'chub setup-code 2>/dev/null | tail -1').Out
    Write-Host ''
    Write-Host '===================================================================' -ForegroundColor Cyan
    if ($stRc -eq 0) { Write-Host (' Challenge Hub ' + $version + ' is installed and the sandbox is safe.') -ForegroundColor Green }
    else { Write-Host ' Challenge Hub is installed, but the selftest found problems (see above).' -ForegroundColor Yellow }
    foreach ($ip in (Get-LanAddresses)) { Write-Host ('   Students open:  http://' + $ip + ':' + $Port + '/') }
    Write-Host ('   On this PC:     http://localhost:' + $Port + '/')
    Write-Host ('   First teacher account: open the page, choose Set up, setup code: ' + $code)
    Write-Host '   Commands:  wsl -d chub -u root -- chub status   (also: backup, restore, upgrade, rollback)'
    Write-Host '===================================================================' -ForegroundColor Cyan
    if ($stRc -ne 0) { exit 1 }
}
catch {
    if ($_.Exception.Message -ne 'CHUB_STOP') {
        Write-Fail2 ('Unexpected problem: ' + $_.Exception.Message) 'Send C:\ChallengeHub\install.log to the person who helps you.'
    }
    try { Stop-Transcript | Out-Null } catch { }
    exit 1
}
finally {
    try { Stop-Transcript | Out-Null } catch { }
}
