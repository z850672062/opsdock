@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === OpsDock 启动中（首次构建需要几分钟） ===
docker compose up -d --build
if errorlevel 1 (
  echo.
  echo 启动失败：请确认 Docker Desktop 已启动后重试。
  pause
  exit /b 1
)
echo.
echo OpsDock 已启动：http://localhost:8080
start "" http://localhost:8080
echo.
echo 查看日志：docker compose logs -f
echo 停止服务：双击 stop.bat 或执行 docker compose down
pause
