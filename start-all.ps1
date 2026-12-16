param([switch]$NoLab, [switch]$NoTunnel, [switch]$NewTunnel)

$ErrorActionPreference = 'Continue'
$Root = 'D:\webserver'
$Port = '8088'
$DockerExe = 'D:\Docker\Desktop\Docker Desktop.exe'
$Cloudflared = 'D:\Tools\cloudflared\cloudflared.exe'
$TunnelLog = 'D:\webserver\lab\tunnel.log'

function Write-Step($text) { Write-Host ''; Write-Host "== $text" -ForegroundColor Cyan }
function Write-Ok($text) { Write-Host "   OK  $text" -ForegroundColor Green }
function Write-Bad($text) { Write-Host "   ПОМИЛКА  $text" -ForegroundColor Red }

function Test-Docker {
    & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

Write-Step '1. Docker Desktop'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { $env:Path += ';D:\Docker\Desktop\resources\bin' }
if (Test-Docker) {
    Write-Ok 'Docker уже працює'
} else {
    if (-not (Get-Process 'Docker Desktop' -ErrorAction SilentlyContinue)) {
        Write-Host '   Запускаю Docker Desktop...'
        Start-Process $DockerExe
    }
    $deadline = (Get-Date).AddMinutes(4)
    while (-not (Test-Docker)) {
        if ((Get-Date) -gt $deadline) {
            Write-Bad 'Docker не відповів за 4 хв. Див. розділ "Типові проблеми" у ЗАПУСК_ВРУЧНУ.md'
            exit 1
        }
        Start-Sleep -Seconds 5
    }
    Write-Ok 'Docker запущено'
}

Write-Step "2. Контейнери db, backend, web (порт $Port)"
Set-Location $Root
$env:WEB_PORT = $Port
& docker compose up -d
if ($LASTEXITCODE -ne 0) { Write-Bad 'docker compose up не вдався'; exit 1 }
$deadline = (Get-Date).AddMinutes(3)
do {
    Start-Sleep -Seconds 3
    $states = & docker compose ps --format '{{.Service}}={{.Health}}'
    $notReady = @($states | Where-Object { $_ -notmatch '=healthy$' })
} while ($notReady.Count -gt 0 -and (Get-Date) -lt $deadline)
$states | ForEach-Object { "   $_" }
if ($notReady.Count -gt 0) { Write-Bad "не всі контейнери healthy: $($notReady -join ', ')"; exit 1 }
try {
    $h = Invoke-RestMethod "http://localhost:$Port/api/health" -TimeoutSec 10
    Write-Ok "сайт відповідає: http://localhost:$Port (api/health: $($h.status))"
} catch {
    Write-Bad "http://localhost:$Port/api/health не відповідає: $($_.Exception.Message)"
}

if ($NoLab) {
    Write-Step '3. Лабораторія у WSL: пропущено (-NoLab)'
} else {
    Write-Step '3. Лабораторія у WSL Ubuntu (nginx :8090, сайт, агент, генератор трафіку)'
    & powershell -NoProfile -ExecutionPolicy Bypass -File "$Root\lab\start-lab.ps1" | ForEach-Object { "   $_" }
}

function Get-OurTunnels {
    Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'" |
        Where-Object { $_.CommandLine -like "*localhost:$Port*" }
}
function Get-TunnelUrl {
    if (-not (Test-Path $TunnelLog)) { return $null }
    $m = Select-String -Path $TunnelLog -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -AllMatches |
        ForEach-Object { $_.Matches } | Select-Object -Last 1
    if ($m) { return $m.Value } else { return $null }
}

$url = $null
if ($NoTunnel) {
    Write-Step '4. Тунель: пропущено (-NoTunnel)'
} else {
    Write-Step '4. Тунель Cloudflare (публічне посилання https://...trycloudflare.com)'
    if ($NewTunnel) {
        Get-OurTunnels | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
        Start-Sleep -Seconds 1
    }
    if (Get-OurTunnels) {
        $url = Get-TunnelUrl
        Write-Ok 'тунель уже працює (нове посилання: запустити з -NewTunnel)'
    } else {
        for ($try = 1; $try -le 3 -and -not $url; $try++) {
            if (Test-Path $TunnelLog) { Remove-Item $TunnelLog -Force }
            $proc = Start-Process $Cloudflared -WindowStyle Hidden -PassThru -ArgumentList @(
                'tunnel', '--no-autoupdate', '--url', "http://localhost:$Port", '--logfile', $TunnelLog)
            $deadline = (Get-Date).AddSeconds(45)
            while (-not ($url = Get-TunnelUrl) -and -not $proc.HasExited -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 2 }
            if (-not $url) {
                $last = if (Test-Path $TunnelLog) { (Select-String -Path $TunnelLog -Pattern '"level":"(error|fatal)"' | Select-Object -Last 1).Line } else { '' }
                Write-Host "   спроба $try не вдалася $last"
                if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
                Start-Sleep -Seconds 3
            }
        }
        if ($url) { Write-Ok 'тунель запущено (посилання нове при кожному запуску)' } else { Write-Bad "тунель не запустився, див. $TunnelLog" }
    }
}

Write-Step 'Готово'
Write-Host "   Локально:   http://localhost:$Port      (Swagger: http://localhost:$Port/docs)"
if ($url) { Write-Host "   Публічно:   $url" -ForegroundColor Yellow }
if (-not $NoLab) { Write-Host '   Лабораторія: http://localhost:8090 (сервер "Ubuntu-WSL Nginx" у дашборді)' }
Write-Host '   Входи: D:\webserver\.demo-credentials.txt'
Write-Host '   Бот: написати йому /status або /report у Telegram'
Write-Host '   Зупинити все: powershell -ExecutionPolicy Bypass -File D:\webserver\stop-all.ps1'
