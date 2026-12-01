@echo off
rem Preview the documentation site (VitePress) at http://localhost:5173
rem VitePress cannot create node_modules links inside Google Drive, so the site is copied to a local folder and run there.
rem The folder is outside AppData: packaged apps redirect AppData writes, and VitePress then sees one file under two paths.
rem After editing docs/, run this file again to see the changes.
setlocal
cd /d "%~dp0"
set "WORK=%USERPROFILE%\.cache\elabftw-toolkit-docs"

where node >nul 2>&1 || (echo Node.js is required: https://nodejs.org/ & pause & exit /b 1)

node scripts\sync-manual.mjs || (pause & exit /b 1)
robocopy docs "%WORK%\docs" /MIR /XD cache dist /NFL /NDL /NJH /NJS /NP >nul
copy /y package.json "%WORK%\package.json" >nul

for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":5173 " ^| findstr "LISTENING"') do (
    taskkill /f /pid %%a >nul 2>&1
)

cd /d "%WORK%"
if not exist "node_modules\vitepress" (
    echo Installing VitePress into %WORK% ...
    call npm install --silent || (pause & exit /b 1)
)

start "elabftw-toolkit docs" powershell -NoExit -Command "Set-Location -LiteralPath '%WORK%'; npx vitepress dev docs --port 5173"

:wait
timeout /t 1 /nobreak >nul
netstat -an | findstr ":5173 " | findstr "LISTENING" >nul 2>&1
if errorlevel 1 goto wait

start http://localhost:5173
