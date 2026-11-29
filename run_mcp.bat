@echo off
rem One command: plug-and-play MCP server (Loan Management Fully AI System)
rem   run_mcp.bat            -> stdio
rem   run_mcp.bat --http     -> shared team HTTP server (port 8765)
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
%PY% run_mcp_server.py %*
endlocal
