#requires -Version 5.1
<#
OpsDock 启动助手 - 文件 / 文件夹选择框（独立 STA 进程，由 opsdock-launcher.ps1 调用）
参数通过环境变量传入：OPSDOCK_PICK_KIND(file|folder)、OPSDOCK_PICK_TITLE、OPSDOCK_PICK_INITIAL、OPSDOCK_PICK_OUT
结果写入 OPSDOCK_PICK_OUT（UTF-8）：选中的路径；取消则写空；出错写 "ERR:消息"
#>
$ErrorActionPreference = 'Stop'
$outFile = $env:OPSDOCK_PICK_OUT
$kind = $env:OPSDOCK_PICK_KIND
$title = $env:OPSDOCK_PICK_TITLE
$initial = $env:OPSDOCK_PICK_INITIAL

function Write-Result([string]$text) {
    if ($outFile) { [System.IO.File]::WriteAllText($outFile, $text, [System.Text.UTF8Encoding]::new($false)) }
}

try {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing

    $owner = New-Object System.Windows.Forms.Form
    $owner.TopMost = $true
    $owner.ShowInTaskbar = $false
    $owner.FormBorderStyle = 'None'
    $owner.StartPosition = 'Manual'
    $owner.Location = New-Object System.Drawing.Point(-2000, -2000)
    $owner.Size = New-Object System.Drawing.Size(1, 1)
    $owner.Show()

    $result = ''
    try {
        if ($kind -eq 'folder') {
            $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
            $dlg.Description = if ($title) { $title } else { '选择文件夹' }
            if ($initial -and (Test-Path -LiteralPath $initial -PathType Container)) { $dlg.SelectedPath = $initial }
            if ($dlg.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) { $result = [string]$dlg.SelectedPath }
        } else {
            $dlg = New-Object System.Windows.Forms.OpenFileDialog
            $dlg.Title = if ($title) { $title } else { '选择程序（exe）' }
            $dlg.Filter = '程序 (*.exe)|*.exe|所有文件 (*.*)|*.*'
            $dlg.CheckFileExists = $true
            if ($initial) {
                if (Test-Path -LiteralPath $initial -PathType Container) {
                    $dlg.InitialDirectory = $initial
                } elseif (Test-Path -LiteralPath $initial -PathType Leaf) {
                    $dlg.InitialDirectory = Split-Path -Parent $initial
                    $dlg.FileName = Split-Path -Leaf $initial
                } else {
                    $parent = Split-Path -Parent $initial
                    if ($parent -and (Test-Path -LiteralPath $parent -PathType Container)) { $dlg.InitialDirectory = $parent }
                }
            }
            if ($dlg.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) { $result = [string]$dlg.FileName }
        }
    } finally {
        try { $owner.Close(); $owner.Dispose() } catch { }
    }
    Write-Result $result
} catch {
    Write-Result ('ERR:' + $_.Exception.Message)
}
