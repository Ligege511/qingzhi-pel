@echo off
chcp 65001 >nul
setlocal

rem 双击运行时 cmdcmdline 含本脚本名；从终端调用则不含
set "PAUSE_AT_END="
echo %cmdcmdline% | find /i "publish.cmd" >nul && set "PAUSE_AT_END=1"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0publish.ps1" %*
set "CODE=%ERRORLEVEL%"

if defined PAUSE_AT_END (
    echo.
    echo 按任意键关闭窗口...
    pause >nul
)
exit /b %CODE%
