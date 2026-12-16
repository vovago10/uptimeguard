$keep = Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" | Where-Object { $_.CommandLine -like '*uglab-keepalive*' }
if (-not $keep) {
    Start-Process wsl.exe -ArgumentList '-d Ubuntu -u root -- bash -c "exec -a uglab-keepalive sleep infinity"' -WindowStyle Hidden
    Start-Sleep -Seconds 3
}
wsl.exe -d Ubuntu -u root -- systemctl start nginx uglab-app uptimeguard-agent uglab-traffic
wsl.exe -d Ubuntu -u root -- rm -f /run/uglab/pause /run/uglab/no-events
wsl.exe -d Ubuntu -u root -- systemctl is-active nginx uglab-app uptimeguard-agent uglab-traffic
Write-Host "Лабораторію запущено. Сайт: http://localhost:8090  ·  дані: UptimeGuard -> сервер «Ubuntu-WSL Nginx»"
