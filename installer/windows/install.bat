@echo off
setlocal EnableExtensions

title CobaltKey Password Manager - Windows Installer

echo ==================================================
echo   CobaltKey Password Manager - Windows Installer
echo ==================================================
echo.

for %%I in ("%~dp0.") do set "WINDOWS_DIR=%%~fI"
for %%I in ("%WINDOWS_DIR%\..") do set "INSTALLER_DIR=%%~fI"
for %%I in ("%WINDOWS_DIR%\..\..") do set "REPO_ROOT=%%~fI"
for %%I in ("%REPO_ROOT%\..") do set "REPO_PARENT=%%~fI"

set "INSTALLER_EXE="
set "DOWNLOADED_TEMP="
set "RELEASE_URL=https://github.com/hackerzcat/Secure-Password-Manager/releases/latest/download/CobaltKey-Setup-1.0.0-win64.exe"

echo Locating CobaltKey Windows installer...

call :find_installer "%WINDOWS_DIR%" && goto :run_installer
call :find_installer "%REPO_ROOT%\releases\windows" && goto :run_installer
call :find_installer "%REPO_ROOT%\releases" && goto :run_installer
call :find_installer "%INSTALLER_DIR%" && goto :run_installer
call :find_installer "%REPO_ROOT%" && goto :run_installer
call :find_installer "%REPO_PARENT%" && goto :run_installer
if defined USERPROFILE (
    call :find_installer "%USERPROFILE%\Downloads" && goto :run_installer
)

echo Local installer was not found. Attempting to download from GitHub Releases...
set "DOWNLOADED_TEMP=%TEMP%\CobaltKey-Setup-1.0.0-win64.exe"
if exist "%DOWNLOADED_TEMP%" del /f /q "%DOWNLOADED_TEMP%" >nul 2>&1

where curl.exe >nul 2>&1
if not errorlevel 1 (
    curl.exe -fL --silent --show-error -o "%DOWNLOADED_TEMP%" "%RELEASE_URL%"
    if not errorlevel 1 if exist "%DOWNLOADED_TEMP%" (
        set "INSTALLER_EXE=%DOWNLOADED_TEMP%"
        goto :run_installer
    )
)

where powershell.exe >nul 2>&1
if not errorlevel 1 (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri '%RELEASE_URL%' -OutFile '%DOWNLOADED_TEMP%' -UseBasicParsing" >nul 2>&1
    if not errorlevel 1 if exist "%DOWNLOADED_TEMP%" (
        set "INSTALLER_EXE=%DOWNLOADED_TEMP%"
        goto :run_installer
    )
)

if exist "%DOWNLOADED_TEMP%" del /f /q "%DOWNLOADED_TEMP%" >nul 2>&1

echo.
echo [ERROR] Could not locate or download the CobaltKey Windows installer ^(CobaltKey-Setup-*.exe^).
echo Please place CobaltKey-Setup-1.0.0-win64.exe in one of the following locations and double-click this file again:
echo   - "%WINDOWS_DIR%"
echo   - "%REPO_ROOT%\releases\windows"
echo.
pause
exit /b 1

:run_installer
echo Found installer: "%INSTALLER_EXE%"
echo Launching CobaltKey installation...
echo.

start "" /wait "%INSTALLER_EXE%"
set "INSTALL_EXIT=%errorlevel%"

if defined DOWNLOADED_TEMP (
    if exist "%DOWNLOADED_TEMP%" del /f /q "%DOWNLOADED_TEMP%" >nul 2>&1
)

if not "%INSTALL_EXIT%"=="0" (
    echo.
    echo [ERROR] CobaltKey installation did not complete ^(exit code %INSTALL_EXIT%^).
    echo.
    pause
    exit /b %INSTALL_EXIT%
)

echo.
echo CobaltKey installation completed successfully.
exit /b 0

:find_installer
set "SEARCH_DIR=%~1"
if not exist "%SEARCH_DIR%" exit /b 1
if exist "%SEARCH_DIR%\CobaltKey-Setup-1.0.0-win64.exe" (
    set "INSTALLER_EXE=%SEARCH_DIR%\CobaltKey-Setup-1.0.0-win64.exe"
    exit /b 0
)
for /f "delims=" %%F in ('dir /b /a-d /o-d "%SEARCH_DIR%\CobaltKey-Setup-*.exe" 2^>nul') do (
    set "INSTALLER_EXE=%SEARCH_DIR%\%%F"
    exit /b 0
)
exit /b 1
