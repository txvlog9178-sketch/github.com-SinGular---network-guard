@echo off
chcp 65001 >nul
title 停止 网御·星盾

echo 正在停止 网御·星盾 服务...

:: 查找并停止 uvicorn 进程
for /f "tokens=2" %%a in ('tasklist /fi "imagename eq python.exe" /fo list ^| findstr /i "PID"') do (
    set PID=%%a
)

taskkill /f /im python.exe 2>nul

if %errorlevel% equ 0 (
    echo [OK] 服务已停止
) else (
    echo [INFO] 没有正在运行的 Python 进程
)

pause
