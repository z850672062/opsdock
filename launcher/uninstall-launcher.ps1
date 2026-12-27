#requires -Version 5.1
<# 卸载 OpsDock 本地启动助手 #>
$ErrorActionPreference = 'SilentlyContinue'
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
    Where-Object { $_.CommandLine -like '*opsdock-launcher.ps1*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
$startup = [Environment]::GetFolderPath('Startup')
Remove-Item -LiteralPath (Join-Path $startup 'OpsDock Launcher.lnk') -Force
$dst = Join-Path $env:LOCALAPPDATA 'OpsDockLauncher'
if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Recurse -Force }
Write-Host 'OpsDock 本地启动助手已卸载。' -ForegroundColor Green
