@echo off
chcp 65001 >nul
setlocal
set PYTHONUTF8=1
cd /d "%~dp0"

echo ==================================================================
echo   GTA6 · ViceTouch Lite (NVENC + gfxcapture + MediaMTX WebRTC)
echo ==================================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 Python 3，请先安装或激活 miniconda3。
    pause
    exit /b 1
)

if not exist "bin\mediamtx.exe" (
    echo [提示] 未检测到 bin\mediamtx.exe，正在自动下载最新 Windows MediaMTX ...
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
      "$ErrorActionPreference='Stop'; New-Item -ItemType Directory -Force -Path 'bin' | Out-Null; $rel=Invoke-RestMethod 'https://api.github.com/repos/bluenviron/mediamtx/releases/latest'; $asset=$rel.assets | Where-Object { $_.name -match 'windows_amd64\.zip$' } | Select-Object -First 1; Invoke-WebRequest -Uri $asset.browser_download_url -OutFile 'bin\mediamtx.zip'; Expand-Archive -Force 'bin\mediamtx.zip' 'bin'; Remove-Item -Force 'bin\mediamtx.zip'"
)

echo [启动] 请务必在游戏所在的 Windows 交互式桌面会话中运行本脚本！
echo        防火墙需放行 TCP 8765 与 UDP/TCP 8189。
echo.
python -m server.app --host 0.0.0.0 --port 8765 --target-exe larp.exe --width 1280 --height 720 --fps 30 --capture-fps 60 --bitrate 4M --webrtc-port 8189
pause
