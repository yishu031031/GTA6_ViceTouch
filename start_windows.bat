@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================================
echo   GTA6 · LarpCity MatePad 虚拟键鼠与画面直连服务 (Windows)
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 Python 3，请先从 https://www.python.org/downloads/ 安装 Python 3.10+
    echo        安装时请勾选 "Add Python to PATH"。
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] 正在创建独立运行环境 .venv ...
    python -m venv .venv
)

echo [2/3] 正在检查/安装画面采集组件 (mss, Pillow) ...
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements-windows.txt

echo [3/3] 正在启动服务（默认端口 8765，如弹出 Windows 防火墙请点【允许访问】）...
echo       建议：在 GTA6 / LarpCity 中按 Alt+Enter 切换为【无边框窗口】以获得最佳画面采集效果。
echo.
.venv\Scripts\python.exe -m server.app --host 0.0.0.0 --port 8765 --width 1280 --fps 30 --quality 65
pause
