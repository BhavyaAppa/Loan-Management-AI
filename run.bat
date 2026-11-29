@echo off
rem ──────────────────────────────────────────────────────────────────────
rem  Single-command runner for the Loan Management Fully AI System (Windows)
rem  Usage: run.bat            (start API server)
rem         run.bat demo       (end-to-end demo)
rem         run.bat init       (create credentials.env + policy + DB)
rem         run.bat agent      (run autonomous AI agent cycle)
rem         run.bat credentials set KEY VALUE
rem         run.bat --help
rem ──────────────────────────────────────────────────────────────────────
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY=py -3"
) else (
    set "PY=python"
)

%PY% run_loan_ai.py %*
endlocal
