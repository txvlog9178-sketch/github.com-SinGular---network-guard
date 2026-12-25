@echo off
chcp 65001 >nul
title 网御·星盾 - 通信网络级联故障自愈智能体
setlocal
cd /d "%~dp0"
set "WORKSPACE_PATH=%~dp0work_space"
if not exist "%WORKSPACE_PATH%" mkdir "%WORKSPACE_PATH%"

rem ---- 选择 Python：优先 .venv，其次 PATH 中的 python / py ----
set "PYTHON="
if exist "%~dp0.venv\Scripts\python.exe" set "PYTHON=%~dp0.venv\Scripts\python.exe"
if not defined PYTHON where python >nul 2>nul && set "PYTHON=python"
if not defined PYTHON where py >nul 2>nul && set "PYTHON=py"

if not defined PYTHON (
    echo [错误] 未检测到 Python。请安装 Python 3.10+，或在项目根目录创建 .venv 虚拟环境。
    echo        首次运行请先安装依赖: pip install -r requirements-core.txt
    pause
    exit /b 1
)

echo [OK] Python: %PYTHON%
echo [OK] 工作目录: %WORKSPACE_PATH%
echo.

rem ---- 依赖自检：缺失则尝试安装核心依赖 ----
"%PYTHON%" -c "import fastapi, uvicorn" >nul 2>nul
if errorlevel 1 (
    echo [提示] 缺少依赖，正在安装 requirements-core.txt ...
    "%PYTHON%" -m pip install -r requirements-core.txt
)

echo 正在启动 FastAPI 服务: http://127.0.0.1:7789/demo
start "" http://127.0.0.1:7789/demo
"%PYTHON%" -m uvicorn network_guard_demo:app --host 127.0.0.1 --port 7789
pause
