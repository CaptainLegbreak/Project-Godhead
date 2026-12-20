@echo off
REM ============================================================================
REM  AUTO_RESTORE.bat -- undo the localhost redirect (restore the client config).
REM  Run this if AUTO_RUN.bat was interrupted before its own restore step.
REM ============================================================================
title ESO AUTO-RESTORE
set "CLIENT=C:\Program Files (x86)\Steam\steamapps\common\Zenimax Online\The Elder Scrolls Online\game\client"
if exist "%CLIENT%\Platforms.xml.original" copy /y "%CLIENT%\Platforms.xml.original" "%CLIENT%\Platforms.xml" >nul
if exist "%CLIENT%\cacert.pem.original"   copy /y "%CLIENT%\cacert.pem.original"   "%CLIENT%\cacert.pem"   >nul
echo [OK] restored Platforms.xml + cacert.pem from the .original backups.
pause
