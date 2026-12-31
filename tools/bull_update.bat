@echo off
setlocal
REM ---------------------------------------------------------------
REM  Bull Box flow update only (foreign / institutional net buying).
REM  Skips the 5-7 min Macrobox fetch: pull, tools\bull_flow.py,
REM  then commit + push docs\data\bull_flow.enc and nothing else.
REM
REM  Usage:
REM      double-click                    -> keeps the window open at the end
REM      tools\bull_update.bat nopause   -> for Task Scheduler
REM ---------------------------------------------------------------
for %%I in ("%~dp0..") do set "PROJ=%%~fI"
set LOG=%PROJ%\tools\update.log
set ENC=docs/data/bull_flow.enc
set RC=1
cd /d "%PROJ%" || exit /b 1

set PYTHONIOENCODING=utf-8
set PYTHONUNBUFFERED=1
set GIT_TERMINAL_PROMPT=0
set GIT_PAGER=cat

echo ================================================================>>"%LOG%"
call :say "bull start"

REM  Same stale lock guard as daily_update.bat. If git is really running
REM  (the scheduled Macrobox job), stop here and try again later.
if exist ".git\index.lock" (
    tasklist /fi "imagename eq git.exe" 2>nul | find /i "git.exe" >nul
    if errorlevel 1 (
        call :say "WARNING: stale .git\index.lock - removing"
        del /f /q ".git\index.lock"
    ) else (
        call :say "ERROR: git.exe is running and holds index.lock - aborting"
        goto :end
    )
)

git pull --no-rebase --no-edit
if errorlevel 1 call :say "WARNING: git pull failed - continuing with local state"

python tools\bull_flow.py
if errorlevel 1 (
    call :say "ERROR: bull_flow.py failed - nothing pushed, see the message above"
    goto :end
)

git add %ENC%
if errorlevel 1 (
    call :say "ERROR: git add failed - nothing will be pushed"
    goto :end
)
git diff --cached --quiet -- %ENC%
if not errorlevel 1 (
    call :say "bull no changes"
    set RC=0
    goto :end
)
REM  Path given on purpose: anything else already staged stays out.
git commit -m "data: Bull Box flow %date% %time%" -- %ENC%
if errorlevel 1 (
    call :say "ERROR: git commit failed"
    goto :end
)
git push
if errorlevel 1 (
    call :say "ERROR: git push failed - commit is local only"
    goto :end
)
call :say "bull pushed"
set RC=0

:end
if /i not "%~1"=="nopause" pause
exit /b %RC%

REM  echo to the screen and append the same line to the log
:say
echo [%date% %time%] %~1
echo [%date% %time%] %~1>>"%LOG%"
exit /b 0
