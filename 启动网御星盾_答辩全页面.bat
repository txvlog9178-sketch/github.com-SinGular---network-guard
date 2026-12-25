@echo off
title Network Guard - Defense Demo (All Pages Auto-Open)

echo ============================================
echo   Network Guard - Defense Demo Server
echo   Port: 7789
echo ============================================
echo.

cd /d "%~dp0"

set WORKSPACE_PATH=%~dp0work_space
if not exist "%WORKSPACE_PATH%" mkdir "%WORKSPACE_PATH%"

echo [OK] workspace: %WORKSPACE_PATH%
echo [OK] port: 7789
echo.

rem Open 3 pages 5 seconds after the server starts:
rem   /demo          front-end DAG demo (Demo 1 & 3)
rem   /docs          Swagger API panel (Demo 2)
rem   /causal-graph  causal graph (optional)
start "" /b cmd /c "timeout /t 5 /nobreak >nul && start http://127.0.0.1:7789/demo && start http://127.0.0.1:7789/docs && start http://127.0.0.1:7789/causal-graph"

echo Starting FastAPI service...
.\.venv\Scripts\python -m uvicorn network_guard_demo:app --host 127.0.0.1 --port 7789

pause
