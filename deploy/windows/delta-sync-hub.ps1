<#
.SYNOPSIS
  Make this Windows machine a Delta hub that peers reach only through the restricted sync endpoint.

.DESCRIPTION
  Run once from an elevated local PowerShell (one UAC prompt). It is safe to run again: every step
  checks what is already in place. It refuses to run over SSH, and it restarts sshd only through a
  one-off SYSTEM scheduled task.

  1. Local user "delta-sync": standard user, random password that is never shown or stored,
     local, RDP, batch and service logons denied, and hidden from the sign-in screen. Network logon
     is kept, because SSH key logons use it.
  2. Endpoint install in C:\ProgramData\delta (its own Python copy plus the Delta wheel).
     delta-sync can read and run it, but not change it.
  3. Share C:\ProgramData\delta-share (owner Full, delta-sync Modify; owners of new files get no extra
     rights), with this user's Delta data copied in.
  4. C:\ProgramData\ssh\delta_authorized_keys, writable by SYSTEM/Administrators only, holding only
     validated `restrict,command="...delta.endpoint..."` lines from -KeysFile.
  5. A managed "Match User delta-sync" block in sshd_config: that file only, public keys only, no TTY,
     no forwarding, no user rc. Then sshd -t, then the SYSTEM-task restart.
  6. This user's Delta switches data_dir to the share. Backups stay in this user's profile, with an
     explicit ACL (SYSTEM, Administrators, this user), which delta-sync can't open.

  A transcript goes to <profile>\archival\delta-sync-setup\. -Undo reverses every step except the
  share folder, which is kept and named in the summary.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\delta-sync-hub.ps1 -WheelSha256 <sha256>
#>
[CmdletBinding()]
param(
    [string]$Hub = $env:COMPUTERNAME.ToLowerInvariant(),
    [string]$Wheel = "$env:USERPROFILE\Repos\delta\dist\delta-0.14.0-py3-none-any.whl",
    [string]$WheelSha256 = "",
    [string]$KeysFile = "$env:USERPROFILE\archival\delta-sync-setup\delta-sync-keys.txt",
    [string]$PythonSource = "$env:APPDATA\uv\python\cpython-3.13.14-windows-x86_64-none",
    [string]$Uv = "$env:USERPROFILE\.local\bin\uv.exe",
    [string]$Delta = "$env:USERPROFILE\.local\bin\delta.exe",
    [switch]$SkipBatchDeny,
    [switch]$Undo
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

$User       = 'delta-sync'
$Owner      = $env:USERNAME
$Share      = 'C:\ProgramData\delta-share'
$Root       = 'C:\ProgramData\delta'
$EndpointPy = "$Root\tools\delta\Scripts\python.exe"
$KeysTarget = 'C:\ProgramData\ssh\delta_authorized_keys'
$SshdConfig = 'C:\ProgramData\ssh\sshd_config'
$Sshd       = "$env:SystemRoot\System32\OpenSSH\sshd.exe"
$KeyGen     = "$env:SystemRoot\System32\OpenSSH\ssh-keygen.exe"
$OldData    = "$env:USERPROFILE\.local\share\delta"
$Backups    = "$env:USERPROFILE\.local\share\delta-backups"
$LogDir     = "$env:USERPROFILE\archival\delta-sync-setup"
$Begin      = '# BEGIN delta-sync (managed by delta-sync-hub.ps1)'
$End        = '# END delta-sync'
$SYSTEM     = '*S-1-5-18'
$ADMINS     = '*S-1-5-32-544'
$OWNERRIGHTS = '*S-1-3-4'
$UserList   = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList'
$DenyRights = @('SeDenyInteractiveLogonRight', 'SeDenyRemoteInteractiveLogonRight', 'SeDenyServiceLogonRight')
if (-not $SkipBatchDeny) { $DenyRights += 'SeDenyBatchLogonRight' }

# --- guards -------------------------------------------------------------------------------------
$me = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run this from an elevated PowerShell (Run as administrator).'
}
if ($env:SSH_CLIENT -or $env:SSH_CONNECTION -or $env:SSH_TTY) {
    throw 'Run this from a local console, not over SSH (sshd gets restarted).'
}
if ($Hub -notmatch '^[a-z0-9-]{1,32}$') { throw "Hub name '$Hub' must be lowercase letters, digits and dashes." }
$needed = @($Sshd, $KeyGen, $Delta, $SshdConfig)
if (-not $Undo) { $needed += @($Uv, $Wheel, "$PythonSource\python.exe", $KeysFile) }
foreach ($path in $needed) { if (-not (Test-Path -LiteralPath $path)) { throw "Missing: $path" } }

New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
Start-Transcript -Path "$LogDir\$(if ($Undo) { 'undo' } else { 'setup' })-$stamp.log" | Out-Null

function Step([string]$Name) { Write-Host ''; Write-Host "== $Name" -ForegroundColor Cyan }
function Done([string]$Text) { Write-Host "   $Text" }
function Invoke-Capture([string]$Exe, [string[]]$Arguments) {
    # Windows PowerShell turns a native tool's stderr into errors, which 'Stop' would make fatal.
    $saved = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $global:LASTEXITCODE = 0
    try {
        $lines = @(& $Exe @Arguments 2>&1 | ForEach-Object { "$_" })
        return [pscustomobject]@{ Code = $LASTEXITCODE; Lines = $lines }
    } finally { $ErrorActionPreference = $saved }
}
function Invoke-Native([string]$Exe, [string[]]$Arguments, [int[]]$Ok = @(0)) {
    $r = Invoke-Capture $Exe $Arguments
    if ($Ok -notcontains $r.Code) { throw "$Exe $($Arguments -join ' ') exited $($r.Code): $($r.Lines -join ' | ')" }
}
$RobocopyOk = @(0, 1, 2, 3, 4, 5, 6, 7)
function Test-Member([string]$Group) {
    try { return [bool](Get-LocalGroupMember -Group $Group -Member $User -ErrorAction Stop) } catch { return $false }
}

function Set-TightAcl([string]$Path, [string[]]$Grants) {
    # Explicit ACL only (no inheritance from C:\ProgramData, whose Users ACE allows creating files),
    # then every child takes it.
    Invoke-Native icacls.exe (@($Path, '/inheritance:r', '/grant:r') + $Grants + @('/Q'))
    $explicit = (Get-Acl $Path).Access | Where-Object { -not $_.IsInherited }
    $allowed = @('NT AUTHORITY\SYSTEM', 'BUILTIN\Administrators', "$env:COMPUTERNAME\$Owner", "$env:COMPUTERNAME\$User", 'OWNER RIGHTS')
    foreach ($ace in $explicit) {
        if ($allowed -notcontains $ace.IdentityReference.Value) {
            Invoke-Native icacls.exe @($Path, '/remove:g', $ace.IdentityReference.Value, '/Q')
        }
    }
    if (Get-ChildItem -LiteralPath $Path -Force -ErrorAction SilentlyContinue) {
        Invoke-Native icacls.exe @("$Path\*", '/reset', '/T', '/C', '/Q')
    }
}

# StrictMode 2 throws on a property of $null, so every lookup that can find nothing is checked first.
function Get-UserSid {
    $u = Get-LocalUser -Name $User -ErrorAction SilentlyContinue
    if ($u) { return $u.SID.Value }
    return $null
}

function Get-SshdService {
    $s = Get-CimInstance -ClassName Win32_Service -Filter "Name='sshd'"
    if (-not $s) { throw 'The sshd service is not installed on this machine.' }
    return $s
}

function Get-RegistryValue([string]$Path, [string]$Name) {
    try { return Get-ItemPropertyValue -Path $Path -Name $Name -ErrorAction Stop } catch { return $null }
}

# secedit lists a resolvable local account by name ("delta-sync"), not as *SID, so match every form.
function Test-Holder([string]$Value, [string]$Sid) {
    @("*$Sid", $User, "$env:COMPUTERNAME\$User") -contains $Value
}

function Set-DenyRights([string]$Sid, [bool]$Present) {
    $tmp = Join-Path $env:TEMP "delta-secedit-$stamp"
    New-Item -ItemType Directory -Path $tmp -Force | Out-Null
    try {
        Invoke-Native secedit.exe @('/export', '/cfg', "$tmp\current.inf", '/areas', 'USER_RIGHTS', '/quiet')
        $current = Get-Content "$tmp\current.inf"
        $changes = @()
        # Every managed right reaches its wanted state, so a re-run with -SkipBatchDeny lifts that one.
        foreach ($right in @('SeDenyInteractiveLogonRight', 'SeDenyRemoteInteractiveLogonRight', 'SeDenyServiceLogonRight', 'SeDenyBatchLogonRight')) {
            $want = $Present -and ($DenyRights -contains $right)
            $line = $current | Where-Object { $_ -match "^$right\s*=" } | Select-Object -First 1
            $values = @()
            if ($line) { $values = @(($line -split '=', 2)[1].Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
            $has = [bool]@($values | Where-Object { Test-Holder $_ $Sid }).Count
            if ($want -and -not $has) { $values += "*$Sid" }
            elseif (-not $want -and $has) { $values = @($values | Where-Object { -not (Test-Holder $_ $Sid) }) }
            else { continue }
            $changes += "$right = $($values -join ',')"
        }
        if ($changes.Count) {
            $inf = @('[Unicode]', 'Unicode=yes', '[Version]', 'signature="$CHICAGO$"', 'Revision=1', '[Privilege Rights]') + $changes
            Set-Content -Path "$tmp\delta.inf" -Value $inf -Encoding Unicode
            Invoke-Native secedit.exe @('/configure', '/db', "$tmp\delta.sdb", '/cfg', "$tmp\delta.inf", '/areas', 'USER_RIGHTS', '/quiet')
        }
        return $changes.Count
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Get-DenyState([string]$Sid) {
    $tmp = Join-Path $env:TEMP "delta-secedit-check-$stamp"
    New-Item -ItemType Directory -Path $tmp -Force | Out-Null
    try {
        Invoke-Native secedit.exe @('/export', '/cfg', "$tmp\c.inf", '/areas', 'USER_RIGHTS', '/quiet')
        $current = Get-Content "$tmp\c.inf"
        foreach ($right in @('SeDenyInteractiveLogonRight', 'SeDenyRemoteInteractiveLogonRight', 'SeDenyBatchLogonRight', 'SeDenyServiceLogonRight', 'SeDenyNetworkLogonRight')) {
            $line = $current | Where-Object { $_ -match "^$right\s*=" } | Select-Object -First 1
            $on = $false
            if ($line) { $on = [bool]@(($line -split '=', 2)[1].Split(',') | ForEach-Object { $_.Trim() } | Where-Object { Test-Holder $_ $Sid }).Count }
            '{0,-36} {1}' -f $right, $(if ($on) { 'denied' } else { 'not denied' })
        }
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Set-SshdBlock([bool]$Present) {
    $text = [IO.File]::ReadAllText($SshdConfig)
    $pattern = '(?s)\r?\n?' + [regex]::Escape($Begin) + '.*?' + [regex]::Escape($End) + '\r?\n?'
    $clean = [regex]::Replace($text, $pattern, "`r`n").TrimEnd() + "`r`n"
    $new = $clean
    if ($Present) {
        $block = @(
            '', $Begin,
            "Match User $User",
            "`tAuthorizedKeysFile __PROGRAMDATA__/ssh/delta_authorized_keys",
            "`tAuthenticationMethods publickey",
            "`tPasswordAuthentication no",
            "`tKbdInteractiveAuthentication no",
            "`tPermitTTY no",
            "`tDisableForwarding yes",
            "`tAllowTcpForwarding no",
            "`tAllowAgentForwarding no",
            "`tAllowStreamLocalForwarding no",
            "`tX11Forwarding no",
            "`tPermitTunnel no",
            "`tGatewayPorts no",
            "`tPermitUserRC no",
            $End, '') -join "`r`n"
        $new = $clean + $block
    }
    if ($new -eq $text) { Done 'sshd_config already as wanted'; return $false }
    $backup = "$SshdConfig.bak-delta-$stamp"
    Copy-Item -LiteralPath $SshdConfig -Destination $backup
    [IO.File]::WriteAllText($SshdConfig, $new, (New-Object Text.UTF8Encoding $false))
    $check = Invoke-Capture $Sshd @('-t')
    $check.Lines | ForEach-Object { Done "sshd -t: $_" }
    if ($check.Code -ne 0) {
        Copy-Item -LiteralPath $backup -Destination $SshdConfig -Force
        throw "sshd -t rejected the new sshd_config; the backup was put back ($backup)."
    }
    Done "sshd -t passed (backup: $backup)"
    return $true
}

function Restart-SshdViaSystemTask {
    $name = 'Delta one-off sshd restart'
    $before = (Get-SshdService).ProcessId
    $action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
        -Argument '-NoProfile -NonInteractive -Command "Restart-Service -Name sshd -Force"'
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    Register-ScheduledTask -TaskName $name -Action $action -Principal $principal -Force | Out-Null
    try {
        Start-ScheduledTask -TaskName $name
        $deadline = (Get-Date).AddSeconds(45)
        do {
            Start-Sleep -Milliseconds 500
            $svc = Get-SshdService
        } while (($svc.State -ne 'Running' -or $svc.ProcessId -eq $before) -and (Get-Date) -lt $deadline)
        if ($svc.State -ne 'Running' -or $svc.ProcessId -eq $before) { throw "sshd did not restart (state $($svc.State))." }
        Done "sshd restarted by SYSTEM task (pid $before -> $($svc.ProcessId))"
    } finally {
        Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    }
}

function Write-Keys {
    if (-not (Test-Path -LiteralPath $KeysFile)) { throw "Keys file not found: $KeysFile" }
    $prefix = 'restrict,command="' + $EndpointPy + ' -I -m delta.endpoint --share ' + $Share + ' --hub ' + $Hub + ' --peer '
    $valid = @()
    foreach ($raw in Get-Content -LiteralPath $KeysFile) {
        $line = $raw.Trim()
        if (-not $line -or $line.StartsWith('#')) { continue }
        if (-not $line.StartsWith($prefix)) { throw "Rejected key line (not the endpoint forced command): $($line.Substring(0, [Math]::Min(60, $line.Length)))..." }
        $rest = $line.Substring($prefix.Length)
        if ($rest -notmatch '^([a-z0-9-]{1,32})" ssh-ed25519 [A-Za-z0-9+/]+={0,3} delta@([a-z0-9-]{1,32})$') { throw 'Rejected key line (bad peer, key or comment).' }
        if ($Matches[1] -ne $Matches[2]) { throw "Rejected key line: --peer $($Matches[1]) but the key is delta@$($Matches[2])." }
        if ($Matches[1] -eq $Hub) { throw 'Rejected key line: the hub cannot be its own peer.' }
        $valid += $line
    }
    if (-not $valid.Count) { throw "No key lines in $KeysFile" }
    $body = ($valid -join "`n") + "`n"
    $same = (Test-Path -LiteralPath $KeysTarget) -and ([IO.File]::ReadAllText($KeysTarget) -eq $body)
    if (-not $same) { [IO.File]::WriteAllText($KeysTarget, $body, (New-Object Text.ASCIIEncoding)) }
    Invoke-Native icacls.exe @($KeysTarget, '/setowner', $ADMINS, '/Q')
    Invoke-Native icacls.exe @($KeysTarget, '/inheritance:r', '/grant:r', "${SYSTEM}:F", "${ADMINS}:F", '/Q')
    Done "$($valid.Count) key line(s) $(if ($same) { 'already in place' } else { 'written' }): $KeysTarget"
}

function Show-Summary {
    Step 'Summary'
    $u = Get-LocalUser -Name $User -ErrorAction SilentlyContinue
    if ($u) {
        $groups = @(Get-LocalGroup | Where-Object { Test-Member $_.Name } | ForEach-Object { $_.Name })
        $hidden = (Get-RegistryValue $UserList $User) -eq 0
        Done "Hidden    : $(if ($hidden) { 'yes (not on the sign-in screen)' } else { 'no' })"
        Done "Account   : $User  enabled=$($u.Enabled)  password-required=$($u.PasswordRequired)  password-expires=$([bool]$u.PasswordExpires)  groups=$(if ($groups) { $groups -join ',' } else { 'none' })"
        Done 'Rights    :'
        Get-DenyState $u.SID.Value | ForEach-Object { Done "            $_" }
    } else { Done "Account   : $User does not exist" }
    foreach ($p in @($Share, $Root, $KeysTarget, $Backups)) {
        if (Test-Path -LiteralPath $p) {
            Done "ACL       : $p"
            (Get-Acl -LiteralPath $p).Access | ForEach-Object { Done ('              {0,-34} {1}{2}' -f $_.IdentityReference, $_.FileSystemRights, $(if ($_.IsInherited) { ' (inherited)' } else { '' })) }
        }
    }
    Done "sshd -t   : exit $((Invoke-Capture $Sshd @('-t')).Code)"
    if ($u) {
        $eff = (Invoke-Capture $Sshd @('-T', '-C', "user=$User,host=peer,addr=100.64.0.1")).Lines |
            Where-Object { $_ -match '^(authorizedkeysfile|authenticationmethods|permittty|disableforwarding|allowtcpforwarding|allowagentforwarding|permituserrc|permituserenvironment|passwordauthentication|forcecommand) ' }
        $eff | ForEach-Object { Done "  effective for ${User}: $_" }
    }
    $svc = Get-SshdService
    Done "sshd      : $($svc.State), start $($svc.StartMode), pid $($svc.ProcessId)"
    $shell = Get-RegistryValue 'HKLM:\SOFTWARE\OpenSSH' 'DefaultShell'
    Done "Shell     : $(if ($shell) { $shell } else { 'cmd.exe (default)' }) runs the forced command"
    if (Test-Path -LiteralPath $KeysTarget) {
        (Invoke-Capture $KeyGen @('-lf', $KeysTarget)).Lines | ForEach-Object { Done "Key       : $_" }
    }
    if (Test-Path -LiteralPath $EndpointPy) {
        $env:SSH_ORIGINAL_COMMAND = 'version'
        $v = (Invoke-Capture $EndpointPy @('-I', '-m', 'delta.endpoint', '--share', $Share, '--hub', $Hub, '--peer', 'selftest')).Lines -join ' '
        Remove-Item Env:\SSH_ORIGINAL_COMMAND
        Done "Endpoint  : $v"
    }
    if (Test-Path -LiteralPath $Delta) {
        $dd = (Invoke-Capture $Delta @('config', 'show')).Lines | Where-Object { $_ -match '^data_dir:' }
        Done "Delta     : $dd"
    }
}

# --- undo ---------------------------------------------------------------------------------------
if ($Undo) {
    Step 'sshd_config: remove the delta-sync block'
    if (Set-SshdBlock $false) { Restart-SshdViaSystemTask }
    Step 'Keys file'
    if (Test-Path -LiteralPath $KeysTarget) { Remove-Item -LiteralPath $KeysTarget -Force; Done 'removed' } else { Done 'not present' }
    Step 'Delta data_dir back to the profile'
    if (Test-Path -LiteralPath "$Share\projects.yaml") {
        Invoke-Native robocopy.exe @($Share, $OldData, 'projects.yaml', '/R:1', '/W:1', '/NJH', '/NJS', '/NP') $RobocopyOk
        Invoke-Native robocopy.exe @("$Share\machines", "$OldData\machines", '*.json', '/R:1', '/W:1', '/NJH', '/NJS', '/NP') $RobocopyOk
    }
    Invoke-Native $Delta @('config', 'data-dir', '~/.local/share/delta')
    if (Test-Path -LiteralPath $Backups) { Invoke-Native icacls.exe @($Backups, '/inheritance:e', '/Q'); Done "inheritance back on for $Backups" }
    Done "data_dir: $OldData (the share $Share is kept; delete it by hand if wanted)"
    $sid = Get-UserSid
    if ($sid) {
        Step 'Logon rights and account'
        Done "rights changed: $(Set-DenyRights $sid $false)"
        Get-CimInstance Win32_UserProfile | Where-Object { $_.SID -eq $sid } | Remove-CimInstance
        Remove-LocalUser -Name $User
        Done "removed $User and its profile"
    }
    if ($null -ne (Get-RegistryValue $UserList $User)) {
        Remove-ItemProperty -Path $UserList -Name $User
        Done 'removed the sign-in screen entry'
    }
    Step 'Endpoint install'
    if (Test-Path -LiteralPath $Root) { Remove-Item -LiteralPath $Root -Recurse -Force; Done "removed $Root" }
    Show-Summary
    Stop-Transcript | Out-Null
    return
}

# --- setup --------------------------------------------------------------------------------------
Step "1. Account $User"
if (-not (Get-UserSid)) {
    $alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!#%+-=?@^_'
    $bytes = New-Object byte[] 40
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $secret = New-Object Security.SecureString
    foreach ($b in $bytes) { $secret.AppendChar($alphabet[$b % $alphabet.Length]) }
    [Array]::Clear($bytes, 0, $bytes.Length)
    New-LocalUser -Name $User -Password $secret -FullName 'Delta sync' -Description 'Delta sync endpoint: SSH forced command only' `
        -PasswordNeverExpires -UserMayNotChangePassword -AccountNeverExpires | Out-Null
    $secret.Dispose()
    Done 'created (random password, not shown or stored)'
} else { Done 'exists' }
Enable-LocalUser -Name $User
Invoke-Native net.exe @('user', $User, '/passwordreq:yes')   # New-LocalUser leaves "password not required" set
foreach ($g in @('Administrators', 'Remote Desktop Users', 'Remote Management Users', 'OpenSSH Users')) {
    if (Get-LocalGroup -Name $g -ErrorAction SilentlyContinue) {
        if (Test-Member $g) { Remove-LocalGroupMember -Group $g -Member $User; Done "removed from $g" }
    }
}
if (-not (Test-Path -Path $UserList)) { New-Item -Path $UserList -Force | Out-Null }  # never -Force an existing key: it would drop its values
New-ItemProperty -Path $UserList -Name $User -PropertyType DWord -Value 0 -Force | Out-Null
Done 'hidden from the sign-in screen'
$Sid = Get-UserSid

Step '2. Logon rights'
Done "rights changed: $(Set-DenyRights $Sid $true) (denied: $($DenyRights -join ', '); network logon stays allowed for SSH)"

Step "3. Endpoint in $Root"
if ($WheelSha256) {
    $actual = (Get-FileHash -LiteralPath $Wheel -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $WheelSha256.ToLowerInvariant()) { throw "Wheel SHA256 mismatch: $actual" }
    Done "wheel SHA256 ok"
} else { Done "wheel SHA256 not checked (pass -WheelSha256)" }
New-Item -ItemType Directory -Path "$Root\python" -Force | Out-Null
$py = Join-Path "$Root\python" (Split-Path $PythonSource -Leaf)
if (-not (Test-Path -LiteralPath "$py\python.exe")) {
    Invoke-Native robocopy.exe @($PythonSource, $py, '/E', '/R:1', '/W:1', '/NJH', '/NJS', '/NP', '/NFL', '/NDL') $RobocopyOk
    Done "copied Python from $PythonSource"
}
$wanted = ([IO.Path]::GetFileName($Wheel) -split '-')[1]
$installed = ''
if (Test-Path -LiteralPath $EndpointPy) { $installed = ((Invoke-Capture $EndpointPy @('-I', '-c', 'import delta; print(delta.__version__)')).Lines -join '').Trim() }
if ($installed -eq $wanted) {
    Done "endpoint $installed already installed (not reinstalled, so a sync in progress is not disturbed)"
} else {
    $env:UV_TOOL_DIR = "$Root\tools"; $env:UV_TOOL_BIN_DIR = "$Root\bin"; $env:UV_LINK_MODE = 'copy'
    $env:UV_PYTHON_INSTALL_DIR = "$Root\python"; $env:UV_PYTHON_DOWNLOADS = 'never'
    $install = Invoke-Capture $Uv @('tool', 'install', '--force', '--offline', '--python', "$py\python.exe", $Wheel)
    if ($install.Code -ne 0) {
        Done 'offline install failed (packages not cached); retrying with the package index'
        Invoke-Native $Uv @('tool', 'install', '--force', '--python', "$py\python.exe", $Wheel)
    }
    'UV_TOOL_DIR', 'UV_TOOL_BIN_DIR', 'UV_LINK_MODE', 'UV_PYTHON_INSTALL_DIR', 'UV_PYTHON_DOWNLOADS' | ForEach-Object { Remove-Item "Env:\$_" -ErrorAction SilentlyContinue }
    Done "installed endpoint $wanted$(if ($installed) { " (was $installed)" })"
}
if (-not (Test-Path -LiteralPath $EndpointPy)) { throw "Endpoint interpreter missing: $EndpointPy" }
Set-TightAcl $Root @("${SYSTEM}:(OI)(CI)F", "${ADMINS}:(OI)(CI)F", "${Owner}:(OI)(CI)F", "${User}:(OI)(CI)RX")
Done "installed; $User has read/execute only"

Step "4. Share $Share"
New-Item -ItemType Directory -Path "$Share\machines" -Force | Out-Null
Set-TightAcl $Share @("${SYSTEM}:(OI)(CI)F", "${ADMINS}:(OI)(CI)F", "${Owner}:(OI)(CI)F", "${User}:(OI)(CI)M", "${OWNERRIGHTS}:(OI)(CI)M")
Done "$Owner Full, $User Modify (owners of new files get no extra rights)"

Step '5. Authorized keys'
Write-Keys

Step '6. sshd_config'
if (Set-SshdBlock $true) { Restart-SshdViaSystemTask } else {
    if ((Get-Service sshd).Status -ne 'Running') { Restart-SshdViaSystemTask }
}

Step '7. Delta data folder'
if (-not (Test-Path -LiteralPath "$Share\projects.yaml") -and (Test-Path -LiteralPath "$OldData\projects.yaml")) {
    Invoke-Native robocopy.exe @($OldData, $Share, 'projects.yaml', '/R:1', '/W:1', '/NJH', '/NJS', '/NP') $RobocopyOk
    Invoke-Native robocopy.exe @("$OldData\machines", "$Share\machines", '*.json', '/R:1', '/W:1', '/NJH', '/NJS', '/NP') $RobocopyOk
    Invoke-Native icacls.exe @("$Share\*", '/reset', '/T', '/C', '/Q')
    Done "copied projects.yaml and machines\ from $OldData (left in place as it was)"
} else { Done 'share already holds the data' }
Invoke-Native $Delta @('config', 'data-dir', $Share)
New-Item -ItemType Directory -Path $Backups -Force | Out-Null
Set-TightAcl $Backups @("${SYSTEM}:(OI)(CI)F", "${ADMINS}:(OI)(CI)F", "${Owner}:(OI)(CI)F")
Done "this user's Delta now uses $Share; backups stay in $Backups (SYSTEM, Administrators and $Owner only)"

Show-Summary
Write-Host ''
Write-Host "Done. Transcript: $LogDir" -ForegroundColor Green
Stop-Transcript | Out-Null
