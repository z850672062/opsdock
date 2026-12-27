#requires -Version 5.1
<#
安装 OpsDock 本地启动助手（Windows，绿色脚本，写入 %LOCALAPPDATA%\OpsDockLauncher 并设置登录自启）
用法（在解压后的 launcher 目录打开 PowerShell）：
    powershell -ExecutionPolicy Bypass -File .\install-launcher.ps1 -Token "在 OpsDock 本地工具页复制的令牌"
#>
param(
    [Parameter(Mandatory = $true)][string]$Token,
    [int]$Port = 18765,
    [switch]$NoStart
)

$ErrorActionPreference = 'Stop'
$srcDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$dst = Join-Path $env:LOCALAPPDATA 'OpsDockLauncher'
New-Item -ItemType Directory -Force -Path $dst | Out-Null

Copy-Item -LiteralPath (Join-Path $srcDir 'opsdock-launcher.ps1') -Destination (Join-Path $dst 'opsdock-launcher.ps1') -Force
if (Test-Path -LiteralPath (Join-Path $srcDir 'pick-dialog.ps1')) {
    Copy-Item -LiteralPath (Join-Path $srcDir 'pick-dialog.ps1') -Destination (Join-Path $dst 'pick-dialog.ps1') -Force
}
if (Test-Path -LiteralPath (Join-Path $srcDir 'uninstall-launcher.ps1')) {
    Copy-Item -LiteralPath (Join-Path $srcDir 'uninstall-launcher.ps1') -Destination (Join-Path $dst 'uninstall-launcher.ps1') -Force
}

$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
$cfg = @{ port = $Port; token = $Token.Trim() } | ConvertTo-Json
[System.IO.File]::WriteAllText((Join-Path $dst 'config.json'), $cfg, $utf8NoBom)

$launcherPath = Join-Path $dst 'opsdock-launcher.ps1'
$vbs = @"
Set shell = CreateObject("WScript.Shell")
shell.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""$launcherPath""", 0, False
"@
$vbsPath = Join-Path $dst 'start-hidden.vbs'
# VBS 用 UTF-16 LE 带 BOM 写入，wscript 才能正确处理含中文的路径
[System.IO.File]::WriteAllText($vbsPath, $vbs, [System.Text.Encoding]::Unicode)

# 先结束旧的助手进程（含之前 Start-Job 起的后台进程，以及仍占用端口的进程）
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like '*opsdock-launcher.ps1*' } |
    ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } catch { } }
Start-Sleep -Milliseconds 400
try {
    Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
        try { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue } catch { }
    }
} catch { }

# 开机自启（当前用户启动文件夹快捷方式）
try {
    $startup = [Environment]::GetFolderPath('Startup')
    $lnkPath = Join-Path $startup 'OpsDock Launcher.lnk'
    $ws = New-Object -ComObject WScript.Shell
    $sc = $ws.CreateShortcut($lnkPath)
    $sc.TargetPath = 'wscript.exe'
    $sc.Arguments = '"' + $vbsPath + '"'
    $sc.WorkingDirectory = $dst
    $sc.Description = 'OpsDock 本地启动助手'
    $sc.Save()
} catch {
    Write-Warning ('创建开机自启快捷方式失败（可稍后手动创建）：' + $_.Exception.Message)
}

if (-not $NoStart) {
    Start-Process -FilePath 'wscript.exe' -ArgumentList ('"' + $vbsPath + '"')
    Start-Sleep -Milliseconds 800
}

Write-Host ''
Write-Host '==============================================' -ForegroundColor Green
Write-Host ' OpsDock 本地启动助手安装完成！' -ForegroundColor Green
Write-Host (' 安装目录：' + $dst)
Write-Host (' 本机端口：127.0.0.1:' + $Port + '（仅本机可访问）')
Write-Host ' 已设置登录自动启动（启动文件夹快捷方式 OpsDock Launcher.lnk）'
Write-Host ' 托盘会出现图标；没看到可手动运行 start-hidden.vbs'
Write-Host ' 回到 OpsDock「本地工具」页面点一下工具卡片试试吧'
Write-Host '==============================================' -ForegroundColor Green
