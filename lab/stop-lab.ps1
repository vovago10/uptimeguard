wsl.exe -d Ubuntu -u root -- systemctl stop uglab-traffic uptimeguard-agent nginx uglab-app
Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" | Where-Object { $_.CommandLine -like '*uglab-keepalive*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Write-Host "Лабораторію зупинено."
