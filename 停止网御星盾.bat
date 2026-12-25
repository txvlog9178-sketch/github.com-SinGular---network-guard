@echo off
chcp 65001 >nul
title 停止 网御·星盾
setlocal enabledelayedexpansion

set "PORT=7789"
echo 正在停止监听端口 %PORT% 的服务进程...
set "FOUND="
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":%PORT%" ^| findstr "LISTENING"') do (
    set "FOUND=1"
    taskkill /f /pid %%p >nul 2>nul && echo [OK] 已结束 PID %%p
)

if not defined FOUND echo [INFO] 端口 %PORT% 上没有正在运行的服务。
echo.
pause
