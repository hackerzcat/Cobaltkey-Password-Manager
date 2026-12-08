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

set "REPO_OWNER=hackerzcat"
set "REPO_NAME=Cobaltkey-Password-Manager"
set "RELEASES_PAGE=https://github.com/%REPO_OWNER%/%REPO_NAME%/releases"
set "RELEASES_API=https://api.github.com/repos/%REPO_OWNER%/%REPO_NAME%/releases"

set "INSTALLER_EXE="
set "DOWNLOADED_TEMP="
set "RELEASE_META=%TEMP%\cobaltkey_release_%RANDOM%.tmp"
set "ASSET_NAME="
set "ASSET_URL="
set "QUERY_STATUS="
set "QUERY_DETAIL="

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

echo Local installer was not found. Checking GitHub Releases...
echo Repository: %RELEASES_PAGE%
echo.

where powershell.exe >nul 2>&1
if errorlevel 1 (
    echo [ERROR] PowerShell is required to query GitHub Releases but was not found on this system.
    goto :fail_with_pause
)

if exist "%RELEASE_META%" del /f /q "%RELEASE_META%" >nul 2>&1

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; try { $releases = Invoke-RestMethod -Uri '%RELEASES_API%' -Headers @{ 'User-Agent' = 'CobaltKey-Installer'; 'Accept' = 'application/vnd.github+json' }; } catch { Write-Output ('ERR_API|' + $_.Exception.Message); exit 0 }; if (-not $releases -or $releases.Count -eq 0) { Write-Output 'ERR_NO_RELEASE|No published releases exist in this repository.'; exit 0 }; $candidates = @($releases | Where-Object { -not $_.draft -and -not $_.prerelease }); if ($candidates.Count -eq 0) { $candidates = @($releases | Where-Object { -not $_.draft }); }; $selectedAsset = $null; foreach ($rel in $candidates) { $exeAssets = @($rel.assets | Where-Object { $_.name -match '\.exe$' -and $_.browser_download_url }); if ($exeAssets.Count -gt 0) { $selectedAsset = ($exeAssets | Where-Object { $_.name -match '(?i)setup|installer' } | Select-Object -First 1); if (-not $selectedAsset) { $selectedAsset = ($exeAssets | Select-Object -First 1); }; break } }; if (-not $selectedAsset) { Write-Output 'ERR_NO_ASSET|No Windows installer (.exe) asset was found in the published GitHub Releases.'; exit 0 }; Write-Output ('ASSET|' + $selectedAsset.name + '|' + $selectedAsset.browser_download_url)" > "%RELEASE_META%"

if errorlevel 1 (
    if exist "%RELEASE_META%" del /f /q "%RELEASE_META%" >nul 2>&1
    echo [ERROR] Failed to query GitHub Releases.
    echo Check available releases at:
    echo   %RELEASES_PAGE%
    goto :fail_with_pause
)

if not exist "%RELEASE_META%" (
    echo [ERROR] Failed to read GitHub Releases metadata.
    goto :fail_with_pause
)

for /f "usebackq tokens=1* delims=|" %%A in ("%RELEASE_META%") do (
    set "QUERY_STATUS=%%A"
    set "QUERY_DETAIL=%%B"
)
del /f /q "%RELEASE_META%" >nul 2>&1

if "%QUERY_STATUS%"=="ERR_API" (
    echo [ERROR] Failed to query GitHub Releases: %QUERY_DETAIL%
    echo Check your internet connection or verify the releases page:
    echo   %RELEASES_PAGE%
    goto :fail_with_pause
)

if "%QUERY_STATUS%"=="ERR_NO_RELEASE" (
    echo [ERROR] Installer asset is unavailable: %QUERY_DETAIL%
    echo No Windows installer has been published on GitHub Releases yet:
    echo   %RELEASES_PAGE%
    goto :fail_with_pause
)

if "%QUERY_STATUS%"=="ERR_NO_ASSET" (
    echo [ERROR] Installer asset is unavailable: %QUERY_DETAIL%
    echo Check available release files at:
    echo   %RELEASES_PAGE%
    goto :fail_with_pause
)

if "%QUERY_STATUS%"=="ASSET" (
    for /f "tokens=1* delims=|" %%N in ("%QUERY_DETAIL%") do (
        set "ASSET_NAME=%%N"
        set "ASSET_URL=%%O"
    )
)

if not defined ASSET_URL (
    echo [ERROR] Could not determine a downloadable Windows installer asset from GitHub Releases.
    echo Check available releases at:
    echo   %RELEASES_PAGE%
    goto :fail_with_pause
)

if not defined ASSET_NAME set "ASSET_NAME=CobaltKey-Setup.exe"
set "DOWNLOADED_TEMP=%TEMP%\%ASSET_NAME%"
if exist "%DOWNLOADED_TEMP%" del /f /q "%DOWNLOADED_TEMP%" >nul 2>&1

echo Found release asset: %ASSET_NAME%
echo Downloading from: %ASSET_URL%
echo.

set "DOWNLOAD_OK=0"

where curl.exe >nul 2>&1
if not errorlevel 1 (
    curl.exe -fL --progress-bar -o "%DOWNLOADED_TEMP%" "%ASSET_URL%"
    if not errorlevel 1 set "DOWNLOAD_OK=1"
)

if "%DOWNLOAD_OK%"=="0" (
    if exist "%DOWNLOADED_TEMP%" del /f /q "%DOWNLOADED_TEMP%" >nul 2>&1
    echo Attempting download via PowerShell...
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri '%ASSET_URL%' -OutFile '%DOWNLOADED_TEMP%' -Headers @{ 'User-Agent' = 'CobaltKey-Installer' } -UseBasicParsing"
    if not errorlevel 1 set "DOWNLOAD_OK=1"
)

if "%DOWNLOAD_OK%"=="0" (
    if exist "%DOWNLOADED_TEMP%" del /f /q "%DOWNLOADED_TEMP%" >nul 2>&1
    echo.
    echo [ERROR] Failed to download the CobaltKey Windows installer.
    echo Asset URL: %ASSET_URL%
    goto :fail_with_pause
)

if not exist "%DOWNLOADED_TEMP%" (
    echo.
    echo [ERROR] Downloaded installer file is missing: "%DOWNLOADED_TEMP%"
    goto :fail_with_pause
)

for %%S in ("%DOWNLOADED_TEMP%") do (
    if %%~zS LEQ 0 (
        del /f /q "%DOWNLOADED_TEMP%" >nul 2>&1
        echo.
        echo [ERROR] Downloaded installer file was empty ^(0 bytes^).
        goto :fail_with_pause
    )
)

set "INSTALLER_EXE=%DOWNLOADED_TEMP%"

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
    goto :fail_with_pause
)

echo.
echo CobaltKey installation completed successfully.
exit /b 0

:fail_with_pause
echo.
pause
exit /b 1

:find_installer
set "SEARCH_DIR=%~1"
if not exist "%SEARCH_DIR%" exit /b 1
for /f "delims=" %%F in ('dir /b /a-d /o-d "%SEARCH_DIR%\CobaltKey-Setup-*.exe" 2^>nul') do (
    set "INSTALLER_EXE=%SEARCH_DIR%\%%F"
    exit /b 0
)
exit /b 1
