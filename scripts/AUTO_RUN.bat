@echo off
setlocal EnableExtensions
REM ============================================================================
REM  AUTO_RUN.bat  --  one-click route-B live test (LOCAL / OFFLINE, owner's client)
REM  Runs straight from a repo checkout (scripts\ next to server\ and tools\), or from a
REM  FLAT folder holding this .bat and every .py together (the older eso_local\ layout).
REM  TLS files (cert.pem, key.pem, ca_cert.pem) go next to eso_server.py: server\ in a
REM  checkout, the same folder in the flat layout. All of them are gitignored.
REM  Logs every step to auto_run_log.txt; service windows use `cmd /k` so a crash
REM  stays visible. If auto-elevation is declined/blocked, it says so and pauses
REM  instead of vanishing -- in that case right-click the .bat > Run as administrator.
REM ============================================================================
title ESO AUTO-RUN (route B: exact-crypto server + auto pubkey patch)
set "LOCAL=%~dp0"
set "LOG=%LOCAL%auto_run_log.txt"
if exist "%LOCAL%..\server\eso_gameserver.py" (
    set "SERVER=%LOCAL%..\server\"
    set "TOOLS=%LOCAL%..\tools\"
) else (
    set "SERVER=%LOCAL%"
    set "TOOLS=%LOCAL%"
)
echo.>> "%LOG%"
echo ============================================================>> "%LOG%"
echo [START] %DATE% %TIME%>> "%LOG%"

REM --- 1) self-elevate (the pubkey 'watch' needs admin for Read/WriteProcessMemory) ---
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [%TIME%] not admin; relaunching elevated via RunAs>> "%LOG%"
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" 1>> "%LOG%" 2>&1
    if errorlevel 1 (
        echo [%TIME%] RunAs FAILED or was declined>> "%LOG%"
        echo.
        echo [!] Could not get administrator rights automatically.
        echo     Right-click AUTO_RUN.bat  ^>  "Run as administrator".
        echo.
        pause
    )
    exit /b
)
echo [%TIME%] running elevated OK>> "%LOG%"
cd /d "%LOCAL%"
echo [%TIME%] SERVER=%SERVER% TOOLS=%TOOLS%>> "%LOG%"
for %%f in (cert.pem key.pem ca_cert.pem Platforms_local.xml) do (
    if not exist "%SERVER%%%f" (
        echo [%TIME%] MISSING "%SERVER%%%f">> "%LOG%"
        echo [!] Missing %%f -- put it in "%SERVER%"
        pause & exit /b
    )
)

set "CLIENT=C:\Program Files (x86)\Steam\steamapps\common\Zenimax Online\The Elder Scrolls Online\game\client"

REM --- choose the launch binary + point the patcher at the SAME process ---
REM Launch STOCK eso64.exe: no file patch, so nothing for the client's guard to trip. The local CA
REM is already appended to cacert.pem above, and the pubkey write the patcher does is a runtime
REM MEMORY write, not a file patch. Steam must be running+logged in (SteamAPI_Init) and the client
REM is launched from its own folder (below) so Steam resolves its context.
set "GAMEEXE=eso64.exe"
set "GAME=%CLIENT%\%GAMEEXE%"
echo [%TIME%] launch target: %GAMEEXE%>> "%LOG%"
echo [*] launch target: %GAMEEXE%  ^(stock; Steam must be running^)

REM --- portable Python: prefer 'python', else the 'py -3' launcher ---
set "PY=python"
where python >nul 2>&1 || set "PY=py -3"
REM force UNBUFFERED python stdout so the per-server log files fill in real time (not on exit)
set "PYTHONUNBUFFERED=1"
echo [%TIME%] PY=%PY%>> "%LOG%"

REM --- 2) ensure the ONE shared server-static keypair (server + patch read the same file) ---
echo [%TIME%] emit keypair...>> "%LOG%"
%PY% "%TOOLS%eso_replace_pubkey.py" emit 1>> "%LOG%" 2>&1
if errorlevel 1 (
    echo [%TIME%] EMIT FAILED - is Python on PATH?>> "%LOG%"
    echo [!] keypair emit failed -- see auto_run_log.txt ^(is Python on PATH?^)
    pause & exit /b
)
echo [%TIME%] emit OK>> "%LOG%"

REM --- 3) back up (once) + apply the localhost redirect, exactly like CAP_1_start.bat ---
echo [%TIME%] applying redirect...>> "%LOG%"
if not exist "%CLIENT%\Platforms.xml.original" copy /y "%CLIENT%\Platforms.xml" "%CLIENT%\Platforms.xml.original" >nul
if not exist "%CLIENT%\cacert.pem.original"   copy /y "%CLIENT%\cacert.pem"   "%CLIENT%\cacert.pem.original"   >nul
copy /y "%SERVER%Platforms_local.xml" "%CLIENT%\Platforms.xml" >nul
copy /y "%CLIENT%\cacert.pem.original" "%CLIENT%\cacert.pem" >nul
echo.>> "%CLIENT%\cacert.pem"
type "%SERVER%ca_cert.pem" >> "%CLIENT%\cacert.pem"
echo [%TIME%] redirect applied>> "%LOG%"
echo [OK] redirect applied (Platforms.xml -^> localhost:8443, local CA appended)

REM --- 3b) ensure STOCK bink2w64.dll. Route B needs NO in-process DLL (the watcher writes
REM         memory externally); a leftover scan/capture proxy here crashes eso64.exe at startup.
REM         bink2w64_orig.dll is the saved stock codec -- restore it every run to be safe. ---
if exist "%CLIENT%\bink2w64_orig.dll" (
    copy /y "%CLIENT%\bink2w64_orig.dll" "%CLIENT%\bink2w64.dll" >nul
    echo [%TIME%] stock bink2w64.dll ensured>> "%LOG%"
    echo [OK] stock bink2w64.dll ensured (removed any in-process proxy)
)

REM --- 3c) clear stale servers/clients from earlier runs: kill our game exes + free our two ports.
REM         Targeted (only eso64* and ports 8443+24507) so your other Python (ComfyUI etc.) is safe. ---
taskkill /F /IM eso64.exe >nul 2>&1
taskkill /F /IM eso64_local.exe >nul 2>&1
for /f "tokens=5" %%p in ('netstat -ano ^| findstr "LISTENING" ^| findstr ":8443"') do taskkill /F /PID %%p >nul 2>&1
for /f "tokens=5" %%p in ('netstat -ano ^| findstr "LISTENING" ^| findstr ":24507"') do taskkill /F /PID %%p >nul 2>&1
echo [%TIME%] cleared stale eso64 clients + freed ports 8443/24507>> "%LOG%"
echo [OK] cleared stale clients + freed server ports

REM --- 4) start the auth + exact-crypto game servers. Each logs to a file (readable later) AND
REM        keeps its window (cmd /k) so a bind error / traceback is visible. ---
echo [%TIME%] starting auth(8443) + game(24507) servers>> "%LOG%"
start "ESO Auth (8443)" cmd /k "%PY% "%SERVER%eso_server.py" > "%LOCAL%auth_server.log" 2>&1"
timeout /t 2 /nobreak >nul
start "ESO Game v4 (24507 exact-key CTR)" cmd /k "%PY% "%SERVER%eso_gameserver.py" > "%LOCAL%game_server.log" 2>&1"
timeout /t 2 /nobreak >nul

REM --- 5) start the pubkey auto-patcher; waits for the client, writes our FakePubKey into
REM        the static-key composite and RE-ASSERTS it across the handshake connect.
REM        25s re-assert window is deliberately generous (raise --seconds if the race is lost). ---
echo [%TIME%] starting pubkey watch>> "%LOG%"
start "ESO Pubkey Watch (ADMIN)" cmd /k "%PY% "%TOOLS%eso_replace_pubkey.py" watch --proc %GAMEEXE% --seconds 25 > "%LOCAL%watch.log" 2>&1"
timeout /t 1 /nobreak >nul

REM --- 6) launch the client and wait for it to exit ---
echo [%TIME%] launching client: %GAME%>> "%LOG%"
echo.
echo [*] Launching ESO. Log in (any user/pass), pick the realm, reach character-select.
echo     Watch the "ESO Game v4" window for:  *** NS ENVELOPE OK ... opcode=0x41xx
REM Launch FROM THE CLIENT DIR: Steam reads steam_appid.txt from the current dir (else it does the
REM RestartAppIfNecessary exit), and the client resolves its data relative to its own folder.
pushd "%CLIENT%"
start /wait "" "%GAME%"
popd
echo [%TIME%] client exited>> "%LOG%"

REM --- restore the client config on exit ---
echo.
echo [*] Client exited -- restoring Platforms.xml + cacert.pem ...
if exist "%CLIENT%\Platforms.xml.original" copy /y "%CLIENT%\Platforms.xml.original" "%CLIENT%\Platforms.xml" >nul
if exist "%CLIENT%\cacert.pem.original"   copy /y "%CLIENT%\cacert.pem.original"   "%CLIENT%\cacert.pem"   >nul
echo [%TIME%] restored; done>> "%LOG%"
echo [OK] restored.
echo.
echo Capture (if the channel decrypted) is in:  %SERVER%captures\v2_*_ctx_plain.txt
echo Parse it:  %PY% "%TOOLS%ingest_plaintext.py" "%SERVER%captures\<file>"
echo Handshake dumps for a failed run:  %PY% "%SERVER%eso_pairing.py" "%SERVER%captures\v2_<ts>_handshake.json"
echo (Leave the Auth / Game / Watch windows open to read logs; close them when done.)
pause
