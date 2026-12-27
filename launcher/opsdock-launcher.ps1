#requires -Version 5.1
<#
OpsDock 本地启动助手（Windows）
- 托盘图标常驻，只监听 127.0.0.1 的本机 HTTP 端口（默认 18765）
- 仅接受携带正确 X-OpsDock-Token 的 /launch、/pick 请求
- /launch：启动 exe（可带参数 / 工作目录 / 管理员运行）、打开文件夹
- /pick：用独立的 STA 进程（pick-dialog.ps1）弹出 Windows 原生文件 / 文件夹选择框
- 后台 HTTP 服务在 Job 里运行，托盘侧每 5 秒检查一次，Job 异常退出会自动重启
#>
param(
    [int]$Port = 0,
    [string]$Token = '',
    [string]$ConfigPath = ''
)

$ErrorActionPreference = 'Stop'
$script:scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:baseDir = Join-Path $env:LOCALAPPDATA 'OpsDockLauncher'
$script:logFile = Join-Path $script:baseDir 'launcher.log'

function Write-Log([string]$msg) {
    try {
        if (-not (Test-Path -LiteralPath $script:baseDir)) { New-Item -ItemType Directory -Force -Path $script:baseDir | Out-Null }
        Add-Content -LiteralPath $script:logFile -Value ('[' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '] ' + $msg) -Encoding UTF8
    } catch { }
}

if (-not $ConfigPath) {
    $candidates = @(
        (Join-Path $script:baseDir 'config.json'),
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

$pickerScript = ''
foreach ($c in @((Join-Path $script:baseDir 'pick-dialog.ps1'), (Join-Path $script:scriptDir 'pick-dialog.ps1'))) {
    if (Test-Path -LiteralPath $c) { $pickerScript = $c; break }
}
if (-not $pickerScript) { $pickerScript = Join-Path $script:scriptDir 'pick-dialog.ps1' }

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

if (-not $Token) {
    [System.Windows.Forms.MessageBox]::Show(
        '未找到启动助手令牌。请到 OpsDock「本地工具 → 本机助手设置」复制令牌，然后重新运行 install-launcher.ps1 -Token "你的令牌"。',
        'OpsDock 启动助手', [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Warning) | Out-Null
    exit 1
}

$serverScript = {
    param([int]$Port, [string]$Token, [string]$PickerScript)

    $VERSION = '1.3.0'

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

    function Find-HeaderEnd([byte[]]$bytes) {
        for ($i = 0; $i -le $bytes.Length - 4; $i++) {
            if ($bytes[$i] -eq 13 -and $bytes[$i + 1] -eq 10 -and $bytes[$i + 2] -eq 13 -and $bytes[$i + 3] -eq 10) { return $i }
        }
        return -1
    }

    function Test-Token($headers, [string]$Token) {
        $given = ''
        if ($headers.ContainsKey('x-opsdock-token')) { $given = [string]$headers['x-opsdock-token'] }
        return ($Token -and $given -eq $Token)
    }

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

                # 1) 按字节读取请求头，直到 \r\n\r\n
                $raw = New-Object 'System.Collections.Generic.List[byte]'
                $buf = New-Object byte[] 4096
                $headEnd = -1
                while ($headEnd -lt 0 -and $raw.Count -lt 65536) {
                    $n = $stream.Read($buf, 0, $buf.Length)
                    if ($n -le 0) { break }
                    for ($i = 0; $i -lt $n; $i++) { $raw.Add($buf[$i]) }
                    if ($raw.Count -ge 4) { $headEnd = Find-HeaderEnd ($raw.ToArray()) }
                }
                if ($headEnd -lt 0) { continue }

                $arr = $raw.ToArray()
                $headText = [System.Text.Encoding]::ASCII.GetString($arr, 0, $headEnd)
                $headLines = $headText -split "`r`n"
                if ($headLines.Length -eq 0) { continue }
                $parts = $headLines[0].Split(' ')
                $method = $parts[0].ToUpperInvariant()
                $path = '/'
                if ($parts.Length -gt 1) { $path = ($parts[1] -split '\?')[0] }
                $headers = @{}
                for ($i = 1; $i -lt $headLines.Length; $i++) {
                    $idx = $headLines[$i].IndexOf(':')
                    if ($idx -gt 0) {
                        $headers[$headLines[$i].Substring(0, $idx).Trim().ToLowerInvariant()] = $headLines[$i].Substring($idx + 1).Trim()
                    }
                }

                # 2) 按 Content-Length（字节数）读完请求体，再按 UTF-8 解码
                $contentLength = 0
                if ($headers.ContainsKey('content-length')) {
                    [void][int]::TryParse($headers['content-length'], [ref]$contentLength)
                }
                if ($contentLength -lt 0) { $contentLength = 0 }
                if ($contentLength -gt 65536) { $contentLength = 65536 }
                $bodyBytes = New-Object 'System.Collections.Generic.List[byte]'
                $bodyStart = $headEnd + 4
                for ($i = $bodyStart; $i -lt $arr.Length -and $bodyBytes.Count -lt $contentLength; $i++) { $bodyBytes.Add($arr[$i]) }
                while ($bodyBytes.Count -lt $contentLength) {
                    $want = [Math]::Min($buf.Length, $contentLength - $bodyBytes.Count)
                    $n = $stream.Read($buf, 0, $want)
                    if ($n -le 0) { break }
                    for ($i = 0; $i -lt $n; $i++) { $bodyBytes.Add($buf[$i]) }
                }
                $bodyText = ''
                if ($bodyBytes.Count -gt 0) {
                    $bodyText = [System.Text.Encoding]::UTF8.GetString($bodyBytes.ToArray())
                }

                if ($method -eq 'OPTIONS') {
                    Send-Response $stream 200 '{}'
                    continue
                }
                if ($method -eq 'GET' -and $path -eq '/ping') {
                    Send-Response $stream 200 (To-Json @{ ok = $true; app = 'opsdock-launcher'; version = $VERSION; port = $Port })
                    continue
                }

                if ($method -eq 'POST' -and $path -eq '/pick') {
                    if (-not (Test-Token $headers $Token)) {
                        Send-Response $stream 401 (To-Json @{ ok = $false; message = '令牌无效：请在 OpsDock「本地工具 → 本机助手设置」复制最新令牌并重新安装助手' })
                        continue
                    }
                    $outFile = [System.IO.Path]::GetTempFileName()
                    try {
                        if (-not $PickerScript -or -not (Test-Path -LiteralPath $PickerScript)) {
                            throw '缺少 pick-dialog.ps1，请重新运行 install-launcher.ps1 更新启动助手'
                        }
                        $req = $null
                        if ($bodyText) { $req = $bodyText | ConvertFrom-Json }
                        $kind = 'file'
                        if ($req -and [string]$req.kind -eq 'folder') { $kind = 'folder' }
                        $title = ''
                        if ($req -and $req.title) { $title = [string]$req.title }
                        $initial = ''
                        if ($req -and $req.initial_dir) { $initial = [string]$req.initial_dir }
                        $env:OPSDOCK_PICK_KIND = $kind
                        $env:OPSDOCK_PICK_TITLE = $title
                        $env:OPSDOCK_PICK_INITIAL = $initial
                        $env:OPSDOCK_PICK_OUT = $outFile
                        $dlgArgs = '-NoProfile -STA -ExecutionPolicy Bypass -File "' + $PickerScript + '"'
                        Start-Process -FilePath 'powershell.exe' -ArgumentList $dlgArgs -WindowStyle Hidden -Wait
                        $picked = ''
                        if (Test-Path -LiteralPath $outFile) {
                            $picked = [string](Get-Content -LiteralPath $outFile -Raw -Encoding UTF8)
                        }
                        if ($picked) { $picked = $picked.Trim() }
                        if ($picked.StartsWith('ERR:')) { throw $picked.Substring(4) }
                        if ($picked) {
                            Send-Response $stream 200 (To-Json @{ ok = $true; path = $picked })
                        } else {
                            Send-Response $stream 200 (To-Json @{ ok = $false; cancelled = $true; message = '已取消选择' })
                        }
                    } catch {
                        Send-Response $stream 500 (To-Json @{ ok = $false; message = [string]$_.Exception.Message })
                    } finally {
                        try { Remove-Item -LiteralPath $outFile -Force -ErrorAction SilentlyContinue } catch { }
                    }
                    continue
                }

                if ($method -eq 'POST' -and $path -eq '/launch') {
                    if (-not (Test-Token $headers $Token)) {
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

$script:serverJob = Start-Job -ScriptBlock $serverScript -ArgumentList $Port, $Token, $pickerScript
Start-Sleep -Milliseconds 300
Write-Log ('launcher v1.3.0 started (port=' + $Port + ', picker=' + $pickerScript + ', job=' + $script:serverJob.State + ')')

$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = [System.Drawing.SystemIcons]::Application
$notify.Text = ('OpsDock 启动助手（端口 ' + $Port + '）')
$notify.Visible = $true

$watchTimer = New-Object System.Windows.Forms.Timer
$watchTimer.Interval = 5000
$watchTimer.Add_Tick({
    try {
        if ($script:serverJob.State -eq 'Failed' -or $script:serverJob.State -eq 'Completed') {
            $why = ''
            try { $why = Receive-Job -Job $script:serverJob -ErrorAction SilentlyContinue 2>&1 | Out-String } catch { }
            Write-Log ('server job stopped (' + $script:serverJob.State + '), restarting... ' + $why)
            try { Remove-Job -Job $script:serverJob -Force -ErrorAction SilentlyContinue } catch { }
            $script:serverJob = Start-Job -ScriptBlock $serverScript -ArgumentList $Port, $Token, $pickerScript
        }
    } catch { }
})
$watchTimer.Start()

$menu = New-Object System.Windows.Forms.ContextMenuStrip
$itemStatus = $menu.Items.Add('OpsDock 启动助手：运行中（端口 ' + $Port + '）')
$itemStatus.Enabled = $false
[void]$menu.Items.Add('-')
$itemCfg = $menu.Items.Add('打开配置文件夹')
$itemCfg.Add_Click({
    $dir = $script:baseDir
    if ($ConfigPath) { Start-Process explorer.exe -ArgumentList ('/select,"' + $ConfigPath + '"') }
    elseif (Test-Path -LiteralPath $dir) { Start-Process explorer.exe -ArgumentList $dir }
})
$itemLog = $menu.Items.Add('查看运行日志')
$itemLog.Add_Click({
    if (Test-Path -LiteralPath $script:logFile) { Start-Process notepad.exe -ArgumentList ('"' + $script:logFile + '"') }
})
$itemExit = $menu.Items.Add('退出')
$itemExit.Add_Click({
    try { $watchTimer.Stop() } catch { }
    try { $notify.Visible = $false } catch { }
    try { Stop-Job -Job $script:serverJob -ErrorAction SilentlyContinue; Remove-Job -Job $script:serverJob -Force -ErrorAction SilentlyContinue } catch { }
    try { $notify.Dispose() } catch { }
    [System.Windows.Forms.Application]::Exit()
})
$notify.ContextMenuStrip = $menu
$notify.ShowBalloonTip(2500, 'OpsDock 启动助手', ('已在本机端口 ' + $Port + ' 运行，可在 OpsDock 网页「本地工具」中直接启动软件。'), [System.Windows.Forms.ToolTipIcon]::Info)

try {
    [System.Windows.Forms.Application]::Run()
} finally {
    try { $watchTimer.Stop(); $watchTimer.Dispose() } catch { }
    try { $notify.Visible = $false; $notify.Dispose() } catch { }
    try { Stop-Job -Job $script:serverJob -ErrorAction SilentlyContinue; Remove-Job -Job $script:serverJob -Force -ErrorAction SilentlyContinue } catch { }
    Write-Log 'launcher exited'
}
