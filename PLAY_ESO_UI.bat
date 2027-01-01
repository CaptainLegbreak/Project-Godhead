@echo off
rem Amaranth: starts the local Godhead server (if Python is installed) and the client.
rem ESO's own interface and addons (put them in the AddOns folder), run by the client. An experiment.
rem Usage: PLAY_ESO_UI.bat [world number]   Without a number a character goes where it last was, a new one to Bleakrock Isle.
rem With one it goes there: 300 Eyevea, 139 Bleakrock Isle, 426 Stros M'Kai, 142 Fungal Grotto
cd /d "%~dp0"
set WHERE=
if not "%1"=="" set WHERE=--world=%1
set ESO_DB_PATH=%~dp0server\amaranth.db
set ESO_WORLD_DATA=%~dp0cache
set ESO_WORLD_CONTENT=%~dp0content
set GODOT=godot\Godot_v4.4.1-stable_win64
rem Tell Godot about the Lua extension before its first start.
if exist addons\lua-gdextension if not exist .godot\extension_list.cfg (md .godot 2>nul & echo res://addons/lua-gdextension/luagdextension.gdextension>.godot\extension_list.cfg)
rem Godot keeps a list of the scripts it knows. Rebuild it when it is missing or older than the newest script.
findstr /c:"chooser.gd" ".godot\global_script_class_cache.cfg" >nul 2>nul || %GODOT%_console.exe --headless --path . --import
for %%W in (139 140 300) do if exist "content\%%W.json" if exist "cache\%%W\world.json" if not exist "cache\%%W\nav.bin" %GODOT%_console.exe --headless --path . -- --world=%%W --bake=1
rem One server holds every world. If it is already running, the second copy just closes.
where py >nul 2>nul && (start "Godhead server" /min py -3 server\eso_orchestrator.py & goto run)
where python >nul 2>nul && start "Godhead server" /min python server\eso_orchestrator.py
:run
start "" %GODOT%.exe --path . -- --front=1 --esoui=1 %WHERE%
