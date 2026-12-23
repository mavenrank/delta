# Dry-run test for delta-sync-hub.ps1 (run unelevated: powershell -ExecutionPolicy Bypass -File .\test-delta-sync-hub.ps1): runs the real script text, unelevated, under its own
# Set-StrictMode 2.0, with every privileged command stubbed and every path pointed at a temp folder
# (registry: HKCU). Nothing on the machine is changed outside $T and HKCU:\Software\DeltaHarness.
param([string]$Script = (Join-Path $PSScriptRoot 'delta-sync-hub.ps1'),
      [string]$Wheel = (Join-Path $PSScriptRoot '..\..\dist\delta-0.14.0-py3-none-any.whl'))
$ErrorActionPreference = 'Stop'
$T = Join-Path $env:TEMP 'delta-sync-hub-harness'
Remove-Item $T -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory $T, "$T\bin", "$T\old\machines", "$T\ssh", "$T\log" -Force | Out-Null

# --- stub executables (called by path) -------------------------------------------------------
Set-Content "$T\bin\sshd.cmd" -Encoding ascii -Value @'
@echo off
echo %*>> "%~dp0sshd-calls.txt"
if "%1"=="-T" (
  echo authorizedkeysfile __PROGRAMDATA__/ssh/delta_authorized_keys
  echo authenticationmethods publickey
  echo permittty no
  echo forcecommand none
)
exit /b %SSHD_EXIT%
'@
Set-Content "$T\bin\delta.cmd" -Encoding ascii -Value @'
@echo off
echo %*>> "%~dp0delta-calls.txt"
if "%1 %2"=="config show" echo data_dir: harness
exit /b 0
'@
Set-Content "$T\bin\uv.cmd" -Encoding ascii -Value "@echo off`r`necho %*>> `"%~dp0uv-calls.txt`"`r`nexit /b 0"
$env:SSHD_EXIT = '0'

# --- data and inputs -------------------------------------------------------------------------
Set-Content "$T\old\projects.yaml" "projects: []`n"
Set-Content "$T\old\machines\fjora.json" '{}'
# The machine's sshd_config without any managed delta-sync block (it may be set up already).
$pristine = "$T\sshd_config.pristine"
$raw = [IO.File]::ReadAllText('C:\ProgramData\ssh\sshd_config')
$raw = [regex]::Replace($raw, '(?s)\r?\n?# BEGIN delta-sync.*?# END delta-sync\r?\n?', "`r`n").TrimEnd() + "`r`n"
[IO.File]::WriteAllText($pristine, $raw)
Copy-Item $pristine "$T\ssh\sshd_config"
$realPy = "$env:APPDATA\uv\tools\delta\Scripts\python.exe"
$share = "$T\share"
$keys = "$T\keys.txt"
$pub = Get-Content "$env:USERPROFILE\.ssh\delta_ed25519.pub"   # any valid key; comment swapped below
$blob = ($pub -split ' ')[1]
"restrict,command=`"$realPy -I -m delta.endpoint --share $share --hub fjora --peer friday-mba`" ssh-ed25519 $blob delta@friday-mba" | Set-Content $keys -Encoding ascii
$ul = 'HKCU:\Software\DeltaHarness\SpecialAccounts\UserList'
Remove-Item 'HKCU:\Software\DeltaHarness' -Recurse -Force -ErrorAction SilentlyContinue
New-Item $ul -Force | Out-Null
New-ItemProperty $ul -Name CodexSandboxOffline -PropertyType DWord -Value 0 | Out-Null

# --- the script under test, with only its constants and the admin check rewritten ---------------
$text = Get-Content $Script -Raw
$swaps = [ordered]@{
    "if (-not `$me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {" = "if (`$false) {"
    "`$Share      = 'C:\ProgramData\delta-share'" = "`$Share      = '$share'"
    "`$Root       = 'C:\ProgramData\delta'" = "`$Root       = '$T\programdata-delta'"
    "`$EndpointPy = `"`$Root\tools\delta\Scripts\python.exe`"" = "`$EndpointPy = '$realPy'"
    "`$KeysTarget = 'C:\ProgramData\ssh\delta_authorized_keys'" = "`$KeysTarget = '$T\ssh\delta_authorized_keys'"
    "`$SshdConfig = 'C:\ProgramData\ssh\sshd_config'" = "`$SshdConfig = '$T\ssh\sshd_config'"
    "`$Sshd       = `"`$env:SystemRoot\System32\OpenSSH\sshd.exe`"" = "`$Sshd       = '$T\bin\sshd.cmd'"
    "`$OldData    = `"`$env:USERPROFILE\.local\share\delta`"" = "`$OldData    = '$T\old'"
    "`$Backups    = `"`$env:USERPROFILE\.local\share\delta-backups`"" = "`$Backups    = '$T\backups'"
    "`$LogDir     = `"`$env:USERPROFILE\archival\delta-sync-setup`"" = "`$LogDir     = '$T\log'"
    "`$UserList   = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList'" = "`$UserList   = '$ul'"
}
foreach ($k in $swaps.Keys) {
    if (-not $text.Contains($k)) { throw "harness: constant not found in script: $k" }
    $text = $text.Replace($k, $swaps[$k])
}
$copy = "$T\under-test.ps1"
Set-Content $copy $text -Encoding UTF8

Import-Module ScheduledTasks, Microsoft.PowerShell.LocalAccounts  # load first, so the stubs below win
# --- stub cmdlets and tools called by name (functions win over cmdlets and applications) -------
$global:Fake = $null; $global:SshdPid = 1000; $global:Rights = @{ SeDenyInteractiveLogonRight = 'Guest'; SeDenyBatchLogonRight = '' }
$global:Calls = New-Object System.Collections.ArrayList
function global:Get-LocalUser { [CmdletBinding()] param([string]$Name) if ($global:Fake -and $Name -eq $global:Fake.Name) { $global:Fake } }
function global:New-LocalUser { [CmdletBinding()] param($Name, $Password, $FullName, $Description, [switch]$PasswordNeverExpires, [switch]$UserMayNotChangePassword, [switch]$AccountNeverExpires)
    if ($Password -isnot [Security.SecureString] -or $Password.Length -lt 40) { throw 'harness: password not a 40-char SecureString' }
    $global:Fake = [pscustomobject]@{ Name = $Name; SID = [pscustomobject]@{ Value = 'S-1-5-21-111-222-333-1999' }; Enabled = $false; PasswordRequired = $true; PasswordExpires = $null }
    [void]$global:Calls.Add("New-LocalUser $Name") }
function global:Enable-LocalUser { [CmdletBinding()] param($Name) $global:Fake.Enabled = $true }
function global:Remove-LocalUser { [CmdletBinding()] param($Name) $global:Fake = $null; [void]$global:Calls.Add("Remove-LocalUser $Name") }
function global:Get-LocalGroupMember { [CmdletBinding()] param($Group, $Member) throw 'not a member' }
function global:Remove-LocalGroupMember { [CmdletBinding()] param($Group, $Member) [void]$global:Calls.Add("Remove-LocalGroupMember $Group") }
function global:Get-CimInstance { [CmdletBinding()] param([Parameter(Position = 0)]$ClassName, $Filter)
    if ($ClassName -eq 'Win32_Service') { [pscustomobject]@{ State = 'Running'; StartMode = 'Auto'; ProcessId = $global:SshdPid } } }
function global:Remove-CimInstance { [CmdletBinding()] param([Parameter(ValueFromPipeline)]$InputObject) }
function global:Register-ScheduledTask { [CmdletBinding()] param($TaskName, $Action, $Principal, [switch]$Force) [void]$global:Calls.Add("Register-ScheduledTask $TaskName as $($Principal.UserId)") }
function global:Start-ScheduledTask { [CmdletBinding()] param($TaskName) $global:SshdPid++; [void]$global:Calls.Add('sshd restarted') }
function global:Unregister-ScheduledTask { [CmdletBinding()] param($TaskName, [switch]$Confirm) [void]$global:Calls.Add("Unregister-ScheduledTask $TaskName") }
function global:net.exe { [void]$global:Calls.Add("net $($args -join ' ')"); $global:LASTEXITCODE = 0 }
function global:icacls.exe { [void]$global:Calls.Add("icacls $($args -join ' ')"); $global:LASTEXITCODE = 0 }
function global:robocopy.exe { param($src, $dst, $pattern)
    New-Item -ItemType Directory $dst -Force | Out-Null
    Get-ChildItem -LiteralPath $src -Filter $(if ($pattern -and -not $pattern.StartsWith('/')) { $pattern } else { '*' }) -File | Copy-Item -Destination $dst
    $global:LASTEXITCODE = 1 }
function global:secedit.exe {
    $i = [array]::IndexOf($args, '/cfg'); $cfg = $args[$i + 1]
    if ($args[0] -eq '/export') {
        # like the real secedit: a resolvable local account is listed by name, not as *SID
        $lines = @('[Unicode]', 'Unicode=yes', '[Privilege Rights]') + ($global:Rights.Keys | ForEach-Object { "$_ = $(($global:Rights[$_]).Replace('*S-1-5-21-111-222-333-1999', 'delta-sync'))" })
        Set-Content $cfg $lines -Encoding Unicode
    } else {
        foreach ($l in Get-Content $cfg) { if ($l -match '^(Se\w+) = (.*)$') { $global:Rights[$Matches[1]] = $Matches[2] } }
        [void]$global:Calls.Add("secedit configure: $((Get-Content $cfg | Where-Object { $_ -like 'Se*' }) -join ' ; ')")
    }
    $global:LASTEXITCODE = 0 }

$common = @{ Hub = 'fjora'; Wheel = $Wheel
             WheelSha256 = (Get-FileHash $Wheel -Algorithm SHA256).Hash; KeysFile = $keys
             Uv = "$T\bin\uv.cmd"; Delta = "$T\bin\delta.cmd" }
function Run([string]$Label, [hashtable]$Extra = @{}) {
    $global:Calls.Clear()
    Write-Host "`n######## $Label" -ForegroundColor Yellow
    $p = $common.Clone(); foreach ($k in $Extra.Keys) { $p[$k] = $Extra[$k] }
    try { & $copy @p *>&1 | Out-Null; $ok = $true } catch { $ok = $false; Write-Host "THREW: $($_.Exception.Message)  [$($_.FullyQualifiedErrorId)]" -ForegroundColor Red; try { Stop-Transcript | Out-Null } catch { } }
    Write-Host "result: $(if ($ok) { 'completed' } else { 'FAILED' })"
    $global:Calls | Where-Object { $_ -notlike 'icacls*' } | ForEach-Object { Write-Host "  call: $_" }
    Write-Host "  icacls calls: $(@($global:Calls | Where-Object { $_ -like 'icacls*' }).Count)"
    Write-Host "  user: $(if ($global:Fake) { "$($global:Fake.Name) enabled=$($global:Fake.Enabled)" } else { 'none' })"
    Write-Host "  rights: $(($global:Rights.Keys | Sort-Object | ForEach-Object { "$_=[$($global:Rights[$_])]" }) -join ' ')"
    Write-Host "  UserList: $((Get-ItemProperty $ul).PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | ForEach-Object { "$($_.Name)=$($_.Value)" })"
    Write-Host "  sshd block present: $([bool](Select-String -Path "$T\ssh\sshd_config" -Pattern 'BEGIN delta-sync' -Quiet))  keys file: $(Test-Path "$T\ssh\delta_authorized_keys")  share data: $(Test-Path "$share\projects.yaml")"
    return $ok
}

$results = [ordered]@{}
$results['fresh setup'] = Run 'fresh setup (no delta-sync user yet)'
$results['re-run'] = Run 're-run (idempotent)'
if (@($global:Calls | Where-Object { $_ -like 'secedit configure*' }).Count) { $results['re-run'] = $false; Write-Host 'FAIL: re-run changed rights' }
$last = Get-ChildItem "$T\log\setup-*.log" | Sort-Object LastWriteTime | Select-Object -Last 1
$denied = @(Select-String -Path $last.FullName -Pattern 'Se(Deny\w+)LogonRight\s+denied').Count
Write-Host "  summary rights lines showing denied: $denied (want 4)"
if ($denied -ne 4) { $results['re-run'] = $false }
$results['SkipBatchDeny'] = Run 're-run with -SkipBatchDeny' @{ SkipBatchDeny = $true }
Copy-Item $pristine "$T\ssh\sshd_config" -Force   # block gone, so the run must add it
$env:SSHD_EXIT = '1'
$results['bad sshd -t'] = -not (Run 'sshd -t fails after edit (expect a clean throw and restored config)' @{})  # block is present already; force a change first
$env:SSHD_EXIT = '0'
Write-Host "  config restored after the failed check: $((Get-FileHash "$T\ssh\sshd_config").Hash -eq (Get-FileHash $pristine).Hash)"
$results['setup again'] = Run 'setup again after the failure'
$results['undo'] = Run '-Undo' @{ Undo = $true }
$results['undo again'] = Run '-Undo again (nothing left)' @{ Undo = $true }
$results['missing input'] = -not (Run 'missing keys file (expect clean "Missing:")' @{ KeysFile = "$T\nope.txt" })

Write-Host "`n######## transcripts: $(@(Get-ChildItem "$T\log").Count) in $T\log"
Write-Host "sshd_config identical to the real one after undo: $((Get-FileHash "$T\ssh\sshd_config").Hash -eq (Get-FileHash $pristine).Hash)"
$results.GetEnumerator() | ForEach-Object { Write-Host ("{0,-16} {1}" -f $_.Key, $(if ($_.Value) { 'PASS' } else { 'FAIL' })) }
Remove-Item 'HKCU:\Software\DeltaHarness' -Recurse -Force
$failed = @($results.Values | Where-Object { -not $_ }).Count
Remove-Item $T -Recurse -Force
exit $failed
