param(
  [string] $Server,
  [string] $Key,
  [string] $Url,
  [string] $LogDir,
  [switch] $Uninstall
)
$ErrorActionPreference = 'Stop'
$Task = 'UptimeGuardAgent'
$Dir = Join-Path $env:ProgramData 'UptimeGuard'
function Say($m) { Write-Host "[UptimeGuard] $m" -ForegroundColor Cyan }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw 'Запустіть PowerShell від імені адміністратора.' }

if ($Uninstall) {
  Stop-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName $Task -Confirm:$false -ErrorAction SilentlyContinue
  if (Test-Path $Dir) { Remove-Item $Dir -Recurse -Force }
  Say 'Агента видалено.'
  return
}
if (-not $Server -or -not $Key -or -not $Url) { throw 'Потрібні -Server, -Key і -Url.' }
$Url = $Url.TrimEnd('/')

if (-not $LogDir) {
  $LogDir = 'C:\inetpub\logs\LogFiles\W3SVC1'
  try {
    Import-Module WebAdministration -ErrorAction Stop
    $site = Get-ChildItem IIS:\Sites | Select-Object -First 1
    if ($site) { $LogDir = Join-Path ([Environment]::ExpandEnvironmentVariables($site.logFile.directory)) ("W3SVC" + $site.id) }
  } catch { }
}
Say "лог IIS: $LogDir"
try {
  Import-Module WebAdministration -ErrorAction Stop
  $f = (Get-WebConfigurationProperty -Filter 'system.applicationHost/sites/siteDefaults/logFile' -Name logExtFileFlags -PSPath 'IIS:\')
  if ("$f" -notmatch 'TimeTaken') {
    Set-WebConfigurationProperty -Filter 'system.applicationHost/sites/siteDefaults/logFile' -Name logExtFileFlags -PSPath 'IIS:\' -Value ("$f,TimeTaken")
    Say 'IIS: у лог додано поле time-taken'
  }
} catch { Say 'IIS: не вдалося перевірити поля логу (WebAdministration недоступний) — перевірте time-taken вручну' }

New-Item -ItemType Directory -Force $Dir | Out-Null
$agent = Join-Path $Dir 'uptimeguard_agent.ps1'
Invoke-WebRequest -UseBasicParsing "$Url/api/agent/uptimeguard_agent.ps1" -OutFile $agent
@{ Api = $Url; ServerId = $Server; Key = $Key; LogDir = $LogDir } | ConvertTo-Json | Set-Content (Join-Path $Dir 'agent.json') -Encoding UTF8
icacls $Dir /inheritance:r /grant:r 'SYSTEM:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null

$runner = Join-Path $Dir 'run.ps1'
@'
$c = Get-Content (Join-Path $PSScriptRoot 'agent.json') -Raw | ConvertFrom-Json
& (Join-Path $PSScriptRoot 'uptimeguard_agent.ps1') -Api $c.Api -ServerId $c.ServerId -Key $c.Key -LogDir $c.LogDir
'@ | Set-Content $runner -Encoding UTF8

$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$runner`""
$trigger = New-ScheduledTaskTrigger -AtStartup
$settings = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -RunLevel Highest -LogonType ServiceAccount
Stop-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName $Task -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName $Task
Start-Sleep 3
$state = (Get-ScheduledTask -TaskName $Task).State
Say "готово: завдання $Task — $state; лог $LogDir -> $Url ($Server)"
Say "видалення: ... -Uninstall"
