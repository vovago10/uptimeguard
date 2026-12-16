param(
  [Parameter(Mandatory)] [string] $Api,
  [Parameter(Mandatory)] [string] $ServerId,
  [Parameter(Mandatory)] [string] $Key,
  [string] $LogDir = "C:\inetpub\logs\LogFiles\W3SVC1",
  [string] $Filter = "*.log",
  [int] $Interval = 10,
  [switch] $FromStart,
  [switch] $NoSystem
)
$ErrorActionPreference = "Stop"
$stateFile = Join-Path $PSScriptRoot ".agent_state_$ServerId.json"
$state = if (Test-Path $stateFile) { Get-Content $stateFile -Raw | ConvertFrom-Json } else { $null }
$file = if ($state) { $state.file } else { $null }
$offset = if ($state) { [long]$state.offset } else { 0 }
$fields = if ($state) { $state.fields } else { $null }
$uri = "$($Api.TrimEnd('/'))/api/servers/$ServerId/logs"
$hbUri = "$($Api.TrimEnd('/'))/api/servers/$ServerId/heartbeat"
$lastHeartbeat = [DateTime]::MinValue

function Get-SystemLoad {
  try {
    $cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
    $os = Get-CimInstance Win32_OperatingSystem
    $ram = (1 - $os.FreePhysicalMemory / $os.TotalVisibleMemorySize) * 100
    return @{ cpuPercent = [math]::Round([double]$cpu, 1); ramPercent = [math]::Round($ram, 1) }
  } catch { return $null }
}
Write-Host "UptimeGuard agent: $LogDir -> $Api ($ServerId). Ctrl+C - зупинка."

while ($true) {
  $latest = Get-ChildItem -Path $LogDir -Filter $Filter -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
  if (-not $latest) { Write-Host "Файли логу не знайдено в $LogDir" }
  else {
    if ($file -ne $latest.FullName) {
      $offset = if ($FromStart -or $file) { 0 } else { $latest.Length }
      $file = $latest.FullName
    }
    if ($latest.Length -lt $offset) { $offset = 0 }
    if ($latest.Length -gt $offset) {
      $fs = [IO.File]::Open($file, 'Open', 'Read', 'ReadWrite')
      try { $fs.Seek($offset, 'Begin') | Out-Null; $buf = New-Object byte[] ($latest.Length - $offset); $n = $fs.Read($buf, 0, $buf.Length) } finally { $fs.Close() }
      $text = [Text.Encoding]::UTF8.GetString($buf, 0, $n)
      $end = $text.LastIndexOf("`n") + 1
      if ($end -gt 0) {
        $lines = $text.Substring(0, $end) -split "`r?`n" | Where-Object { $_ -ne "" }
        foreach ($l in $lines) { if ($l.StartsWith("#Fields:")) { $fields = $l } }
        $data = @($lines | Where-Object { -not $_.StartsWith("#") })
        $ok = $true
        if ($data.Count -gt 0) {
          $body = (@($fields) + $data | Where-Object { $_ }) -join "`n"
          try {
            $r = Invoke-RestMethod -Method Post -Uri $uri -Headers @{ "X-API-Key" = $Key } -ContentType "text/plain; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
            Write-Host ("[{0:HH:mm:ss}] надіслано {1} рядків, сповіщень {2}" -f (Get-Date), $r.parsedLines, $r.alertsCreated)
          } catch { Write-Host "[$(Get-Date -Format HH:mm:ss)] помилка: $($_.Exception.Message)"; $ok = $false }
        }
        if ($ok) {
          $offset += [Text.Encoding]::UTF8.GetByteCount($text.Substring(0, $end))
          @{ file = $file; offset = $offset; fields = $fields } | ConvertTo-Json | Set-Content $stateFile -Encoding UTF8
        }
      }
    }
  }
  if (((Get-Date) - $lastHeartbeat).TotalSeconds -ge 60) {
    $load = if ($NoSystem) { $null } else { Get-SystemLoad }
    try {
      if ($load) {
        Invoke-RestMethod -Method Post -Uri $hbUri -Headers @{ "X-API-Key" = $Key } -ContentType "application/json" -Body ($load | ConvertTo-Json) | Out-Null
        Write-Host ("[{0:HH:mm:ss}] heartbeat: CPU {1} %, RAM {2} %" -f (Get-Date), $load.cpuPercent, $load.ramPercent)
      } else {
        Invoke-RestMethod -Method Post -Uri $hbUri -Headers @{ "X-API-Key" = $Key } | Out-Null
      }
      $lastHeartbeat = Get-Date
    } catch { Write-Host "[$(Get-Date -Format HH:mm:ss)] heartbeat не надіслано: $($_.Exception.Message)" }
  }
  Start-Sleep -Seconds $Interval
}
