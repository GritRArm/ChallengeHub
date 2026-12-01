# Shared helpers for install.ps1, selftest.ps1 and chub-boot.ps1 (dot-sourced). ASCII only on purpose:
# Windows PowerShell 5.1 reads files without a byte-order mark as ANSI, so non-ASCII letters would be damaged.
Set-StrictMode -Version 2

$script:Distro = 'chub'
$script:HomeDir = 'C:\ChallengeHub'
$script:ReportLines = New-Object System.Collections.ArrayList
$script:Failures = 0

function Write-Pass([string]$Text)  { Write-Host ('  PASS  ' + $Text) -ForegroundColor Green; [void]$script:ReportLines.Add('PASS  ' + $Text) }
function Write-Warn2([string]$Text) { Write-Host ('  WARN  ' + $Text) -ForegroundColor Yellow; [void]$script:ReportLines.Add('WARN  ' + $Text) }
function Write-Info([string]$Text)  { Write-Host ('        ' + $Text); [void]$script:ReportLines.Add('      ' + $Text) }
function Write-Step([string]$Text)  { Write-Host ''; Write-Host ('== ' + $Text) -ForegroundColor Cyan; [void]$script:ReportLines.Add(''); [void]$script:ReportLines.Add('== ' + $Text) }
function Write-Fail2([string]$Text, [string]$Fix) {
    $script:Failures++
    Write-Host ('  FAIL  ' + $Text) -ForegroundColor Red
    [void]$script:ReportLines.Add('FAIL  ' + $Text)
    if ($Fix) { Write-Host ('        What to do: ' + $Fix) -ForegroundColor Yellow; [void]$script:ReportLines.Add('      What to do: ' + $Fix) }
}

# A friendly stop. Thrown by Stop-Install; install.ps1 catches it and prints the message once.
function Stop-Install([string]$Text, [string]$Fix) {
    Write-Fail2 $Text $Fix
    throw 'CHUB_STOP'
}

function Test-IsAdmin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return ([Security.Principal.WindowsPrincipal]$id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# wsl.exe prints its OWN messages in UTF-16; programs run inside the distro print UTF-8.
function Invoke-WslManage {
    param([string[]]$WslArgs)
    $ErrorActionPreference = 'Continue'     # Windows PowerShell 5.1 turns native stderr text into errors otherwise
    $old = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = [System.Text.Encoding]::Unicode
        $out = & wsl.exe @WslArgs 2>&1 | Out-String
        $code = $LASTEXITCODE
    } catch {
        $out = $_.Exception.Message
        $code = 9009
    } finally {
        [Console]::OutputEncoding = $old
    }
    $out = ($out -replace "`0", '').Trim()
    return New-Object psobject -Property @{ Code = $code; Out = $out }
}

# Runs a bash command inside the distro as root. The command travels as base64, so quotes and $ signs survive
# Windows PowerShell 5.1's habit of mangling quotes in arguments of native programs.
function Invoke-InDistro {
    param([string]$Command)
    $ErrorActionPreference = 'Continue'
    $old = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        $b64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($Command))
        $arg = 'echo ' + $b64 + ' | base64 -d | /bin/bash -l'
        $out = & wsl.exe -d $script:Distro -u root --exec /bin/bash -c $arg 2>&1 | Out-String
        $code = $LASTEXITCODE
    } catch {
        $out = $_.Exception.Message
        $code = 9009
    } finally {
        [Console]::OutputEncoding = $old
    }
    return New-Object psobject -Property @{ Code = $code; Out = ($out -replace "`0", '').Trim() }
}

function Get-DistroList {
    $r = Invoke-WslManage @('--list', '--quiet')
    if ($r.Code -ne 0) { return @() }
    return @($r.Out -split "`r?`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ })
}

function Test-DistroExists { return (Get-DistroList) -contains $script:Distro }

function Get-WslVersionInfo {
    # returns $null when WSL is not installed or too old to know "--version"
    $r = Invoke-WslManage @('--version')
    if ($r.Code -ne 0) { return $null }
    $m = [regex]::Match($r.Out, 'WSL[^0-9]*([0-9]+(\.[0-9]+){1,3})')
    if (-not $m.Success) { $m = [regex]::Match($r.Out, '([0-9]+\.[0-9]+\.[0-9]+(\.[0-9]+)?)') }
    if (-not $m.Success) { return $null }
    return New-Object psobject -Property @{ Version = [version]$m.Groups[1].Value; Text = $r.Out }
}

function Get-WslIPv4 {
    $r = Invoke-InDistro "ip -4 -o addr show scope global | awk '{print `$4}' | cut -d/ -f1 | head -1"
    $ip = ($r.Out -split "`r?`n" | Select-Object -First 1)
    if ($ip -match '^\d+\.\d+\.\d+\.\d+$') { return $ip }
    return $null
}

function Get-PortProxyRules {
    $ErrorActionPreference = 'Continue'
    $out = & netsh.exe interface portproxy show v4tov4 2>&1 | Out-String
    $rules = @()
    foreach ($line in ($out -split "`r?`n")) {
        $m = [regex]::Match($line, '^\s*(\S+)\s+(\d+)\s+(\S+)\s+(\d+)\s*$')
        if ($m.Success) {
            $rules += New-Object psobject -Property @{ ListenAddress = $m.Groups[1].Value; ListenPort = [int]$m.Groups[2].Value; ConnectAddress = $m.Groups[3].Value; ConnectPort = [int]$m.Groups[4].Value }
        }
    }
    return $rules
}

function Set-PortProxy([int]$Port, [string]$TargetIp) {
    $ErrorActionPreference = 'Continue'
    & netsh.exe interface portproxy delete v4tov4 listenport=$Port listenaddress=0.0.0.0 2>&1 | Out-Null
    $out = & netsh.exe interface portproxy add v4tov4 listenport=$Port listenaddress=0.0.0.0 connectport=$Port connectaddress=$TargetIp 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { throw ('netsh portproxy failed: ' + $out.Trim()) }
}

function Get-LanAddresses {
    $list = @()
    try {
        $list = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' -and $_.InterfaceAlias -notmatch 'vEthernet|WSL|Loopback' } |
            ForEach-Object { $_.IPAddress })
    } catch { }
    return $list
}

function Test-HubHealth([string]$Address, [int]$Port, [int]$TimeoutSec = 4) {
    try {
        $r = Invoke-WebRequest -Uri ('http://' + $Address + ':' + $Port + '/api/health') -UseBasicParsing -TimeoutSec $TimeoutSec
        return ($r.StatusCode -eq 200 -and $r.Content -match '"ok"\s*:\s*true')
    } catch { return $false }
}

function Read-WslConfig {
    # Never changes the file. Returns the values we care about, or $null when there is no .wslconfig.
    $f = Join-Path $env:USERPROFILE '.wslconfig'
    if (-not (Test-Path $f)) { return $null }
    $res = @{ Path = $f; MemoryGB = $null; Processors = $null; Networking = $null }
    foreach ($line in (Get-Content -Path $f -ErrorAction SilentlyContinue)) {
        $l = ($line -replace '[#;].*$', '').Trim()
        if ($l -match '^memory\s*=\s*([0-9.]+)\s*(GB|MB|G|M)?') {
            $v = [double]$Matches[1]
            $u = if ($Matches.Count -gt 2) { $Matches[2] } else { '' }
            if ($u -match '^M') { $v = $v / 1024 }
            $res.MemoryGB = $v
        }
        if ($l -match '^processors\s*=\s*(\d+)') { $res.Processors = [int]$Matches[1] }
        if ($l -match '^networkingMode\s*=\s*(\w+)') { $res.Networking = $Matches[1].ToLower() }
    }
    return $res
}

function Save-Report([string]$Name) {
    try {
        if (-not (Test-Path $script:HomeDir)) { New-Item -ItemType Directory -Path $script:HomeDir -Force | Out-Null }
        $p = Join-Path $script:HomeDir $Name
        Set-Content -Path $p -Value ($script:ReportLines -join "`r`n") -Encoding Ascii
        return $p
    } catch { return $null }
}

function Read-BundleInfo([string]$Dir) {
    $info = @{}
    $f = Join-Path $Dir 'bundle.info'
    if (Test-Path $f) {
        foreach ($line in (Get-Content $f)) { if ($line -match '^([A-Z_]+)=(.*)$') { $info[$Matches[1]] = $Matches[2] } }
    }
    return $info
}
