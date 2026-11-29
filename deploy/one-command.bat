@echo off
rem One-command run (Windows). Usage: deploy\one-command.bat [mcp|mcp-http|demo|api]
setlocal
cd /d "%~dp0.."
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
set MODE=%1
if "%MODE%"=="" set MODE=api
if /I "%MODE%"=="mcp"      (%PY% run_mcp_server.py & goto :end)
if /I "%MODE%"=="mcp-http" (%PY% run_mcp_server.py --http & goto :end)
if /I "%MODE%"=="demo"     (%PY% run_loan_ai.py demo & goto :end)
%PY% run_loan_ai.py
:end
endlocal
