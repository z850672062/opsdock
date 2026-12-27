OpsDock 本地启动助手（Windows）使用说明
==========================================

作用：让 OpsDock 网页「本地工具」里点的软件（CrystalDiskInfo、CrystalDiskMark、AIDA64、Wireshark、自己写的程序等）
直接在你自己的 Windows 电脑上启动。浏览器不能直接运行 exe，所以需要这个只监听本机的小助手。

安装步骤
--------
1. 打开 OpsDock →「本地工具」→ 右上角「本机助手」→ 复制令牌（Token）
   （如果网页提示助手未运行，弹窗里也有下载按钮）
2. 下载并解压 opsdock-launcher.zip（或仓库 launcher 目录）
3. 在解压目录空白处 Shift + 右键 →「在此处打开 PowerShell 窗口」；或打开 PowerShell 后 cd 到该目录，执行：
       powershell -ExecutionPolicy Bypass -File .\install-launcher.ps1 -Token "粘贴你的令牌"
4. 完成后屏幕右下角托盘出现图标即成功，并已设置为登录自动启动。
5. 回到 OpsDock「本地工具」页（可刷新一下），点卡片即可启动本机程序。

说明与安全
----------
- 助手只监听 127.0.0.1:18765（仅本机），每次启动请求都要校验令牌；令牌可在 OpsDock 里重置。
- 启动路径在 OpsDock 网页里维护；支持 %ProgramFiles% 等环境变量（如 %ProgramFiles%\Wireshark\Wireshark.exe）。
- 勾选「管理员运行」时每次启动会弹 UAC 确认（抓包 / 硬件传感器类工具常需要）。
- 每个运维人员的电脑各装一次；同一套工具清单共用，个别电脑路径不同可在本机 config.json 里改？
  当前版本以网页路径为准，如某台电脑装在不同位置，可以在网页再建一个同名不同路径的工具，或修改网页路径后通知大家。
- 卸载：运行 install 目录下的 uninstall-launcher.ps1（或删除 %LOCALAPPDATA%\OpsDockLauncher 与启动文件夹里的 OpsDock Launcher.lnk）。
