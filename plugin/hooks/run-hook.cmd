: << 'CMDBLOCK'
@echo off
REM Runs the Seivings hook, which comes with the seivings command
REM (pipx install seivings). If it is not installed, does nothing, so
REM Claude reads images as usual. Works from cmd.exe on Windows and from
REM sh or bash everywhere else (this first part is a no-op there).
where seivings-hook >nul 2>&1 || exit /b 0
seivings-hook
exit /b %ERRORLEVEL%
CMDBLOCK

command -v seivings-hook >/dev/null 2>&1 || exit 0
exec seivings-hook
