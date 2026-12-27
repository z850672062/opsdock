#requires -Version 5.1
<#
OpsDock 本地启动助手（Windows）
- 托盘图标常驻，只监听 127.0.0.1 的本机 HTTP 端口（默认 18765）
- 仅接受携带正确 X-OpsDock-Token 的 /launch 请求（令牌在 OpsDock「本地工具 → 本机助手」里复制）
- 支持：启动 exe（可带参数 / 工作目录 / 管理员运行）、打开文件夹
#>
param(
    [int]$Port = 0,
    [string]$Token = '',
    [string]$ConfigPath = ''
)

$ErrorActionPreference = 'Stop'
$script:scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not $ConfigPath) {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'OpsDockLauncher\config.json'),
        (Join-Path $script:scriptDir 'config.json')
    )
    foreach ($c in $candidates) {
        if (Test-Path -LiteralPath $c) { $ConfigPath = $c; break }
    }
}
if ($ConfigPath -and (Test-Path -LiteralPath $ConfigPath)) {
    try {
        $cfg = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if (-not $Port -and $cfg.port) { $Port = [int]$cfg.port }
        if (-not $Token -and $cfg.token) { $Token = [string]$cfg.token }
    } catch { }
}
if (-not $Port) { $Port = 18765 }

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

if (-not $Token) {
    [System.Windows.Forms.MessageBox]::Show(
        '未找到启动助手令牌。请到 OpsDock「本地工具 → 本机助手设置」复制令牌，然后重新运行 install-launcher.ps1 -Token "你的令牌"。',
        'OpsDock 启动助手', [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Warning) | Out-Null
    exit 1
}

$serverScript = {
    param([int]$Port, [string]$Token)

    $VERSION = '1.0.0'

    function Send-Response($stream, [int]$status, [string]$bodyJson) {
        $body = [System.Text.Encoding]::UTF8.GetBytes($bodyJson)
        $reason = 'OK'
        switch ($status) {
            200 { $reason = 'OK' }
            400 { $reason = 'Bad Request' }
            401 { $reason = 'Unauthorized' }
            404 { $reason = 'Not Found' }
            405 { $reason = 'Method Not Allowed' }
            500 { $reason = 'Internal Server Error' }
        }
        $head = "HTTP/1.1 $status $reason`r`n" +
                "Content-Type: application/json; charset=utf-8`r`n" +
                "Content-Length: $($body.Length)`r`n" +
                "Access-Control-Allow-Origin: *`r`n" +
                "Access-Control-Allow-Methods: GET, POST, OPTIONS`r`n" +
                "Access-Control-Allow-Headers: Content-Type, X-OpsDock-Token`r`n" +
                "Access-Control-Allow-Private-Network: true`r`n" +
                "Access-Control-Max-Age: 600`r`n" +
                "Connection: close`r`n`r`n"
        $hb = [System.Text.Encoding]::ASCII.GetBytes($head)
        $stream.Write($hb, 0, $hb.Length)
        if ($body.Length -gt 0) { $stream.Write($body, 0, $body.Length) }
        $stream.Flush()
    }

    function To-Json($obj) { return ($obj | ConvertTo-Json -Depth 5 -Compress) }

    $listener = $null
    try {
        $listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Port)
        $listener.Start()
        while ($true) {
            $client = $listener.AcceptTcpClient()
            $stream = $null
            try {
                $client.ReceiveTimeout = 5000
                $client.SendTimeout = 5000
                $stream = $client.GetStream()
                $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8, $false, 8192, $true)
                $requestLine = $reader.ReadLine()
                if ([string]::IsNullOrWhiteSpace($requestLine)) { $client.Close(); continue }
                $parts = $requestLine.Split(' ')
                $method = $parts[0].ToUpperInvariant()
                $path = '/'
                if ($parts.Length -gt 1) { $path = ($parts[1] -split '\?')[0] }
                $headers = @{}
                while ($true) {
                    $line = $reader.ReadLine()
                    if ($null -eq $line -or $line -eq '') { break }
                    $idx = $line.IndexOf(':')
                    if ($idx -gt 0) { $headers[$line.Substring(0, $idx).Trim().ToLowerInvariant()] = $line.Substring($idx + 1).Trim() }
                }
                $bodyText = ''
                if ($headers.ContainsKey('content-length')) {
                    $n = 0
                    if ([int]::TryParse($headers['content-length'], [ref]$n) -and $n -gt 0) {
                        if ($n -gt 65536) { $n = 65536 }
                        $buf = New-Object char[] $n
                        $read = 0
                        while ($read -lt $n) {
                            $r = $reader.Read($buf, $read, $n - $read)
                            if ($r -le 0) { break }
                            $read += $r
                        }
                        if ($read -gt 0) { $bodyText = [string]::new($buf, 0, $read) }
                    }
                }

                if ($method -eq 'OPTIONS') {
                    Send-Response $stream 200 '{}'
                    continue
                }
                if ($method -eq 'GET' -and $path -eq '/ping') {
                    Send-Response $stream 200 (To-Json @{ ok = $true; app = 'opsdock-launcher'; version = $VERSION; port = $Port })
                    continue
                }
                if ($method -eq 'POST' -and $path -eq '/launch') {
                    $given = ''
                    if ($headers.ContainsKey('x-opsdock-token')) { $given = [string]$headers['x-opsdock-token'] }
                    if (-not $Token -or $given -ne $Token) {
                        Send-Response $stream 401 (To-Json @{ ok = $false; message = '令牌无效：请在 OpsDock「本地工具 → 本机助手设置」复制最新令牌并重新安装助手' })
                        continue
                    }
                    try {
                        $req = $bodyText | ConvertFrom-Json
                        $ttype = [string]$req.target_type
                        $rawPath = [string]$req.path
                        $argLine = [string]$req.args
                        $workdir = [string]$req.workdir
                        $admin = [bool]$req.run_as_admin
                        if ([string]::IsNullOrWhiteSpace($rawPath)) { throw '未填写程序路径' }
                        if ($ttype -ne 'exe' -and $ttype -ne 'folder') { throw '启动助手仅支持 exe / folder 类型' }
                        $expanded = [Environment]::ExpandEnvironmentVariables($rawPath.Trim().Trim('"'))
                        if ($ttype -eq 'folder') {
                            if (-not (Test-Path -LiteralPath $expanded)) { throw "文件夹不存在：$expanded" }
                            Start-Process -FilePath $expanded
                        } else {
                            $resolved = $expanded
                            if (-not (Test-Path -LiteralPath $expanded -PathType Leaf)) {
                                $cmd = Get-Command $expanded -ErrorAction SilentlyContinue
                                if ($cmd -and $cmd.Source) { $resolved = $cmd.Source }
                                else { throw "找不到程序：$expanded（可在 OpsDock 中修改路径，或改用 %ProgramFiles% 等环境变量）" }
                            }
                            if (-not $workdir) { $workdir = Split-Path -Parent $resolved }
                            $p = @{ FilePath = $resolved }
                            if ($argLine -and $argLine.Trim()) { $p['ArgumentList'] = $argLine.Trim() }
                            if ($workdir -and (Test-Path -LiteralPath $workdir)) { $p['WorkingDirectory'] = $workdir }
                            if ($admin) { $p['Verb'] = 'RunAs' }
                            Start-Process @p
                        }
                        Send-Response $stream 200 (To-Json @{ ok = $true; message = '已启动'; path = $expanded })
                    } catch {
                        Send-Response $stream 500 (To-Json @{ ok = $false; message = [string]$_.Exception.Message })
                    }
                    continue
                }
                Send-Response $stream 404 (To-Json @{ ok = $false; message = 'not found' })
            } catch {
                try {
                    if ($stream) { Send-Response $stream 500 (To-Json @{ ok = $false; message = [string]$_.Exception.Message }) }
                } catch { }
            } finally {
                try { $client.Close() } catch { }
            }
        }
    } finally {
        if ($listener) { try { $listener.Stop() } catch { } }
    }
}

$serverJob = Start-Job -ScriptBlock $serverScript -ArgumentList $Port, $Token
Start-Sleep -Milliseconds 300

$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = [System.Drawing.SystemIcons]::Application
$notify.Text = ('OpsDock 启动助手（端口 ' + $Port + '）')
$notify.Visible = $true

$menu = New-Object System.Windows.Forms.ContextMenuStrip
$itemStatus = $menu.Items.Add('OpsDock 启动助手：运行中（端口 ' + $Port + '）')
$itemStatus.Enabled = $false
[void]$menu.Items.Add('-')
$itemCfg = $menu.Items.Add('打开配置文件夹')
$itemCfg.Add_Click({
    $dir = Join-Path $env:LOCALAPPDATA 'OpsDockLauncher'
    if ($ConfigPath) { Start-Process explorer.exe -ArgumentList ('/select,"' + $ConfigPath + '"') }
    elseif (Test-Path -LiteralPath $dir) { Start-Process explorer.exe -ArgumentList $dir }
})
$itemExit = $menu.Items.Add('退出')
$itemExit.Add_Click({
    try { $notify.Visible = $false } catch { }
    try { Stop-Job -Job $serverJob -ErrorAction SilentlyContinue; Remove-Job -Job $serverJob -Force -ErrorAction SilentlyContinue } catch { }
    try { $notify.Dispose() } catch { }
    [System.Windows.Forms.Application]::Exit()
})
$notify.ContextMenuStrip = $menu
$notify.ShowBalloonTip(2500, 'OpsDock 启动助手', ('已在本机端口 ' + $Port + ' 运行，可在 OpsDock 网页「本地工具」中直接启动软件。'), [System.Windows.Forms.ToolTipIcon]::Info)

try {
    [System.Windows.Forms.Application]::Run()
} finally {
    try { $notify.Visible = $false; $notify.Dispose() } catch { }
    try { Stop-Job -Job $serverJob -ErrorAction SilentlyContinue; Remove-Job -Job $serverJob -Force -ErrorAction SilentlyContinue } catch { }
}
