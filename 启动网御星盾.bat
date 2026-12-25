@echo off
chcp 65001 >nul
title 网御·星盾 - 通信网络级联故障自愈超级智能体

echo ============================================
echo   网御·星盾  启动中...
echo   通信网络级联故障自愈超级智能体
echo ============================================
echo.

cd /d "%~dp0"

:: 设置必要环境变量
set WORKSPACE_PATH=%~dp0work_space

:: 确保 work_space 目录存在
if not exist "%WORKSPACE_PATH%" mkdir "%WORKSPACE_PATH%"

echo [OK] 工作目录: %WORKSPACE_PATH%
echo [OK] 服务端口: 7789
echo.

:: 启动服务
echo 正在启动 FastAPI 服务...
start "" http://127.0.0.1:7789/demo

.\.venv\Scripts\python -m uvicorn network_guard_demo:app --host 127.0.0.1 --port 7789

pause
