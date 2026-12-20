<#
=====================================================================================
 setup_local_build.ps1  --  provision a frozen, offline, bring-your-own-client build
 -------------------------------------------------------------------------------------
 ONE-TIME setup. Turns YOUR OWN installed ESO client into a self-contained local
 build that plays against the local servers and never talks to (or updates from)
 the live service.

 AzerothCore model: this project distributes TOOLS + SERVER CODE only. It ships NO
 client and NO game assets. This script copies nothing from the project into the
 client -- it operates on files YOU already own, on YOUR machine. The "frozen
 client" is a thing each user builds locally from their own install; it is never
 redistributed.

 What it does (all against a copy of a client you own):
   1. Locate + sanity-check your installed client (expects build 3318083 / 12.1.7).
   2. FREEZE it: mirror the install into a self-contained folder OUTSIDE steamapps,
      so Steam can neither update nor "verify/repair" it. This is the pin.
   3. Bake in the localhost redirect (Platforms.xml) and local CA trust (cacert.pem)
      PERMANENTLY in the frozen copy -- no per-run swap, no restore dance.
   4. Ensure the shared local TLS material + the server-static DH keypair exist.
   5. Drop a PLAY.bat into the frozen folder that launches the local servers + client.

 What it deliberately does NOT do:
   - Ship or copy any Blizzard/ZOS asset, binary, or depot file. Bring your own.
   - Patch the client's integrity verifier. Because cacert.pem IS in the JWS-signed
     manifest (WinPubPlayerClient.json), the appended-CA path still logs error 201
     at startup but the client proceeds and connects (documented in docs/*). A truly
     static key-bake that silences the manifest is the advanced path and is NOT
     scripted here -- see the note printed at the end.

 Run from an elevated PowerShell:
   powershell -ExecutionPolicy Bypass -File setup_local_build.ps1 `
       -Source "C:\Program Files (x86)\Steam\steamapps\common\Zenimax Online\The Elder Scrolls Online" `
       -Dest   "$env:USERPROFILE\ESO-Local"
=====================================================================================
#>

[CmdletBinding()]
param(
    # Your installed client (the folder that contains \game\client\eso64.exe).
    [string]$Source = "C:\Program Files (x86)\Steam\steamapps\common\Zenimax Online\The Elder Scrolls Online",
    # Where the frozen, self-contained build will live (must be OUTSIDE steamapps).
    [string]$Dest   = "$env:USERPROFILE\ESO-Local",
    # The build this project targets. The frozen copy is pinned to exactly this.
    [string]$ExpectBuild = "3318083",
    [string]$ExpectVer   = "12.1.7",
    # Skip the big mirror (re-run config steps only against an existing $Dest).
    [switch]$ConfigOnly,
    # Steam App ID for ESO (written as steam_appid.txt so the client inits in Offline Mode).
    [string]$AppId = "306130"
)

$ErrorActionPreference = "Stop"
function Say($m){ Write-Host "[*] $m" }
function OK ($m){ Write-Host "[OK] $m" -ForegroundColor Green }
function Warn($m){ Write-Host "[!] $m" -ForegroundColor Yellow }
function Die ($m){ Write-Host "[X] $m" -ForegroundColor Red; exit 1 }

$RepoScripts = Split-Path -Parent $MyInvocation.MyCommand.Path          # ...\scripts
$RepoRoot    = Split-Path -Parent $RepoScripts
$Server      = Join-Path $RepoRoot "server"
$Tools       = Join-Path $RepoRoot "tools"

# --- python resolver (matches AUTO_RUN.bat's 'python' || 'py -3') -------------------
$PY = "python"; if(-not (Get-Command python -ErrorAction SilentlyContinue)){ $PY = "py -3" }

# =====================================================================================
# 1) LOCATE + SANITY-CHECK the source client
# =====================================================================================
Say "Source client: $Source"
$SrcClient = Join-Path $Source "game\client"
$SrcExe    = Join-Path $SrcClient "eso64.exe"
if(-not (Test-Path $SrcExe)){ Die "eso64.exe not found under $SrcClient -- point -Source at your ESO install root." }

# Build check is best-effort: confirm the pinned build so a mismatched client
# doesn't silently desync from the server's opcodes/schemas/crypto.
# NOTE: confirm the exact version-marker file on your install and set $verFile.
#       Candidates seen in the wild: a 'eso.live.<build>' depot marker, the
#       launcher's ProgramData state, or the version embedded in eso64.exe.
$verHit = $false
$verFiles = @(
    (Join-Path $Source "The Elder Scrolls Online.mnf"),   # depot marker name often carries the build
    (Join-Path $SrcClient "eso64.exe")
) | Where-Object { Test-Path $_ }
foreach($f in $verFiles){
    try {
        $bytes = [IO.File]::ReadAllText($f, [Text.Encoding]::ASCII)
        if($bytes -match [regex]::Escape($ExpectBuild)){ $verHit = $true; break }
    } catch {}
}
if($verHit){ OK "Build marker $ExpectBuild found." }
else       { Warn "Could not confirm build $ExpectBuild / $ExpectVer on this install. Continuing, but a different build WILL desync from the server. Verify before relying on it." }

# =====================================================================================
# 2) FREEZE -- mirror the owned client OUT of steamapps into a self-contained folder
# =====================================================================================
if($Dest -like "*\steamapps\*"){ Die "-Dest must be OUTSIDE steamapps (that's the whole point of freezing)." }

if($ConfigOnly){
    Say "ConfigOnly: skipping the mirror; using existing $Dest"
    if(-not (Test-Path (Join-Path $Dest "game\client\eso64.exe"))){ Die "No frozen client at $Dest yet -- run once without -ConfigOnly first." }
} else {
    $srcSize = (Get-ChildItem -LiteralPath $Source -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
    Say ("Freezing client -> {0}  (~{1:N1} GB, this is a full copy of YOUR install)" -f $Dest, ($srcSize/1GB))
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    # robocopy /MIR = exact mirror; resumable if interrupted; /XJ avoids junction loops.
    # (A hardlink clone would save disk but Steam could still touch the originals, so copy.)
    robocopy $Source $Dest /MIR /XJ /R:1 /W:1 /NFL /NDL /NP /MT:16 | Out-Null
    if($LASTEXITCODE -ge 8){ Die "robocopy failed (exit $LASTEXITCODE)." }
    OK "Frozen copy in place (Steam can no longer update or verify it)."
}

$DstClient = Join-Path $Dest "game\client"

# steam_appid.txt lets the frozen exe satisfy SteamAPI_Init in OFFLINE mode without
# the Steam library entry. Steam still has to be running in Offline Mode at play time
# (documented in scripts/README.md) -- nothing contacts the live service.
Set-Content -Path (Join-Path $DstClient "steam_appid.txt") -Value $AppId -NoNewline -Encoding Ascii
OK "steam_appid.txt written ($AppId)."

# Pin against accidental re-patch: if the standalone patcher/launcher got copied in,
# neutralize it so a stray double-click can't try to update the frozen tree.
Get-ChildItem -Path $Dest -Recurse -Include "Bethesda.net_Launcher*.exe","*Patch*.exe" -ErrorAction SilentlyContinue |
    ForEach-Object { Rename-Item $_.FullName "$($_.Name).disabled" -ErrorAction SilentlyContinue; Warn "Disabled updater: $($_.Name)" }

# =====================================================================================
# 3) BAKE IN the localhost redirect + local CA (permanent in the frozen copy)
# =====================================================================================
$PlatLocal = Join-Path $Server "Platforms_local.xml"
if(-not (Test-Path $PlatLocal)){ Die "server\Platforms_local.xml missing from the repo." }

$PlatDst = Join-Path $DstClient "Platforms.xml"
if((Test-Path $PlatDst) -and -not (Test-Path "$PlatDst.original")){ Copy-Item $PlatDst "$PlatDst.original" }
Copy-Item $PlatLocal $PlatDst -Force
OK "Platforms.xml -> localhost (baked in; .original kept)."

# Local CA: generate once if absent, then append to the frozen cacert.pem. The append
# trips the manifest hash (error 201) but the client still connects -- see header note.
$CaCert = Join-Path $Dest "ca_cert.pem"
$CaKey  = Join-Path $Dest "ca_key.pem"
$SrvCert= Join-Path $Dest "cert.pem"
$SrvKey = Join-Path $Dest "key.pem"
if(-not (Test-Path $CaCert)){
    if(Get-Command openssl -ErrorAction SilentlyContinue){
        Say "Generating local CA + server cert (openssl)..."
        openssl req -x509 -newkey rsa:2048 -nodes -keyout $CaKey -out $CaCert -days 3650 `
            -subj "/CN=ESO-Local-CA" -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" 2>$null
        openssl req -newkey rsa:2048 -nodes -keyout $SrvKey -out "$Dest\srv.csr" -subj "/CN=localhost" 2>$null
        openssl x509 -req -in "$Dest\srv.csr" -CA $CaCert -CAkey $CaKey -CAcreateserial -out $SrvCert -days 3650 `
            -extfile (New-TemporaryFile).FullName 2>$null
        Remove-Item "$Dest\srv.csr" -ErrorAction SilentlyContinue
        OK "Local CA + server cert generated."
    } else {
        Warn "openssl not found -- generate ca_cert.pem/ca_key.pem + cert.pem/key.pem yourself and re-run with -ConfigOnly. (CA must be CA:TRUE + keyCertSign; see docs/channel-crypto.md.)"
    }
}
$CaBundle = Join-Path $DstClient "cacert.pem"
if((Test-Path $CaBundle) -and (Test-Path $CaCert)){
    if(-not (Test-Path "$CaBundle.original")){ Copy-Item $CaBundle "$CaBundle.original" }
    Copy-Item "$CaBundle.original" $CaBundle -Force
    Add-Content $CaBundle "`n"
    Get-Content $CaCert | Add-Content $CaBundle
    OK "Local CA appended to cacert.pem (expect error 201 at startup; client still connects)."
}

# =====================================================================================
# 4) SHARED server-static DH keypair (server + runtime pubkey-install read ONE file)
# =====================================================================================
# eso_replace_pubkey.py emit creates server_static_key.json if absent. Keep it next to
# the server scripts in the frozen build; it is key material and is .gitignored.
Say "Ensuring server-static keypair..."
Push-Location $Tools
& $PY.Split()[0] (Join-Path $Tools "eso_replace_pubkey.py") "emit"
Pop-Location
OK "Keypair ensured (server/server_static_key.json)."

# =====================================================================================
# 5) Drop the local server bundle + a PLAY.bat into the frozen build
# =====================================================================================
# Flat layout the .bats expect: all .py in one folder next to PLAY.bat.
$Bundle = Join-Path $Dest "local_server"
New-Item -ItemType Directory -Force -Path $Bundle | Out-Null
Copy-Item (Join-Path $Server "*.py") $Bundle -Force
Copy-Item (Join-Path $Tools "eso_replace_pubkey.py"),(Join-Path $Tools "ingest_plaintext.py") $Bundle -Force
Copy-Item $SrvCert,$SrvKey -Destination $Bundle -Force -ErrorAction SilentlyContinue
if(Test-Path (Join-Path $Tools "server_static_key.json")){ Copy-Item (Join-Path $Tools "server_static_key.json") $Bundle -Force }

$Play = @"
@echo off
setlocal
REM PLAY.bat -- frozen offline ESO. No config swap, no restore: this client is
REM already baked for localhost. Start Steam in OFFLINE MODE first (no live contact).
title ESO (frozen offline build)
net session >nul 2>&1 || ( echo [!] Right-click PLAY.bat ^> Run as administrator ^(the pubkey install needs it^). & pause & exit /b )
set "BUNDLE=%~dp0local_server"
set "CLIENT=%~dp0game\client"
set "PY=python"
where python >nul 2>&1 || set "PY=py -3"
set "PYTHONUNBUFFERED=1"
taskkill /F /IM eso64.exe >nul 2>&1
start "ESO Auth (8443)"   cmd /k "%PY% %BUNDLE%\eso_server.py     > %BUNDLE%\auth_server.log 2>&1"
timeout /t 2 /nobreak >nul
start "ESO Game (24507)"  cmd /k "%PY% %BUNDLE%\eso_gameserver.py > %BUNDLE%\game_server.log 2>&1"
timeout /t 2 /nobreak >nul
start "ESO Pubkey Watch"  cmd /k "%PY% %BUNDLE%\eso_replace_pubkey.py watch --proc eso64.exe --seconds 25 > %BUNDLE%\watch.log 2>&1"
timeout /t 1 /nobreak >nul
pushd "%CLIENT%"
start /wait "" "%CLIENT%\eso64.exe"
popd
echo [*] Client exited. (Config stays baked -- nothing to restore.)
pause
"@
Set-Content -Path (Join-Path $Dest "PLAY.bat") -Value $Play -Encoding Ascii
OK "PLAY.bat + local_server\ bundle written into the frozen build."

# =====================================================================================
# Summary
# =====================================================================================
Write-Host ""
OK "Frozen build ready: $Dest"
Write-Host "    - Play:    start Steam in Offline Mode, then run $Dest\PLAY.bat (as admin)"
Write-Host "    - Updates: this copy is outside steamapps, so ZOS patches can't reach it."
Write-Host "               It is pinned to build $ExpectBuild; a newer build would need re-RE."
Write-Host ""
Warn "Advanced (NOT scripted): the baked cacert.pem still trips the JWS manifest"
Warn "(WinPubPlayerClient.json) -> error 201 at startup; the client proceeds anyway."
Warn "To silence it / bake the server-static key statically instead of the runtime"
Warn "'watch' install, you'd have to handle the manifest verifier itself (patch the"
Warn "integrity check or re-sign the manifest, which means patching the JWS public key"
Warn "in the binary). That's deeper, more fragile, and the heaviest legal exposure --"
Warn "keep it to a client you own and never redistribute the result."
