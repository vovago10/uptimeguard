param([switch]$KeepDocker)

$Root = 'D:\webserver'
$Port = '8088'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { $env:Path += ';D:\Docker\Desktop\resources\bin' }

Write-Host '== 1. Тунель Cloudflare' -ForegroundColor Cyan
$t = @(Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'" | Where-Object { $_.CommandLine -like "*localhost:$Port*" })
if ($t.Count -gt 0) {
    $t | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
    Write-Host "   зупинено процесів: $($t.Count)"
} else { Write-Host '   тунель не запущено' }

Write-Host '== 2. Лабораторія у WSL' -ForegroundColor Cyan
$running = (& wsl.exe -l --running 2>$null | Out-String) -replace "`0", ''
if ($running -match 'Ubuntu') {
    & powershell -NoProfile -ExecutionPolicy Bypass -File "$Root\lab\stop-lab.ps1" | ForEach-Object { "   $_" }
} else { Write-Host '   WSL Ubuntu не запущено' }

Write-Host '== 3. Контейнери' -ForegroundColor Cyan
if ($KeepDocker) {
    Write-Host '   лишаю працювати (-KeepDocker)'
} else {
    & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Set-Location $Root
        $env:WEB_PORT = $Port
        & docker compose down
    } else { Write-Host '   Docker не запущено' }
}
Write-Host 'Зупинено. Запустити знову: powershell -ExecutionPolicy Bypass -File D:\webserver\start-all.ps1'
