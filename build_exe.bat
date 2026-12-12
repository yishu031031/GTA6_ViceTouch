@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo 正在打包 Windows 单文件可执行程序 (GTA6-MatePad-Bridge.exe)...
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
)
.venv\Scripts\python.exe -m pip install -q -r requirements-windows.txt pyinstaller
.venv\Scripts\pyinstaller.exe --onefile --name GTA6-MatePad-Bridge ^
  --add-data "web;web" ^
  --add-data "config;config" ^
  server/app.py

echo.
echo 打包完成！输出路径：dist\GTA6-MatePad-Bridge.exe
pause
