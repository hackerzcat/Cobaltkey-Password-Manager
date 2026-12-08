@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM Build and launch the CobaltKey Windows Setup Wizard via build_release.py.
REM Note: On a successful build, build_release.py moves CobaltKey-Setup-1.0.0-win64.exe
REM to the parent directory of this repository and deletes the repository folder.

if not "%~1"=="--__cobaltkey_runner" (
    for %%I in ("%~dp0.") do set "WINDOWS_DIR=%%~fI"
    for %%I in ("!WINDOWS_DIR!\..\..") do set "REPO_ROOT=%%~fI"
    for %%I in ("!REPO_ROOT!\..") do set "REPO_PARENT=%%~fI"
    set "RUNNER=%TEMP%\cobaltkey_install_%RANDOM%.bat"
    copy /y "%~f0" "!RUNNER!" >nul
    if errorlevel 1 (
        echo [ERROR] Failed to stage temporary installer runner in "%TEMP%".
        exit /b 1
    )
    cd /d "!REPO_PARENT!"
    "!RUNNER!" --__cobaltkey_runner "!WINDOWS_DIR!" "!REPO_ROOT!" "!REPO_PARENT!"
)

set "WINDOWS_DIR=%~2"
set "REPO_ROOT=%~3"
set "REPO_PARENT=%~4"
set "BUILD_SCRIPT=%WINDOWS_DIR%\build_release.py"
set "SETUP_EXE=%REPO_PARENT%\CobaltKey-Setup-1.0.0-win64.exe"
set "TEMP_VENV="
set "EXIT_CODE=1"

if not exist "%BUILD_SCRIPT%" (
    echo [ERROR] build_release.py was not found at: "%BUILD_SCRIPT%"
    goto :cleanup_and_exit
)

if not exist "%REPO_ROOT%\src\main.py" (
    echo [ERROR] CobaltKey source files were not found at: "%REPO_ROOT%\src\main.py"
    echo Please download or clone the full CobaltKey repository before running this script.
    goto :cleanup_and_exit
)

call :find_iscc
if errorlevel 1 (
    echo [ERROR] Inno Setup 6 or 7 ^(ISCC.exe^) was not found.
    echo Install Inno Setup from https://jrsoftware.org/isinfo.php ^(or run: winget install JRSoftware.InnoSetup^) and try again.
    goto :cleanup_and_exit
)

set "PYTHON_EXE="
if exist "%REPO_ROOT%\.venv\Scripts\python.exe" (
    "%REPO_ROOT%\.venv\Scripts\python.exe" -c "import sys" >nul 2>&1
    if not errorlevel 1 set "PYTHON_EXE=%REPO_ROOT%\.venv\Scripts\python.exe"
)

if not defined PYTHON_EXE (
    for /f "delims=" %%P in ('where python 2^>nul') do (
        if not defined PYTHON_EXE (
            "%%P" -c "import sys" >nul 2>&1
            if not errorlevel 1 set "PYTHON_EXE=%%P"
        )
    )
)

if not defined PYTHON_EXE (
    for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do (
        if not defined PYTHON_EXE (
            "%%P" -c "import sys" >nul 2>&1
            if not errorlevel 1 set "PYTHON_EXE=%%P"
        )
    )
)

if not defined PYTHON_EXE (
    echo [ERROR] Python 3 was not found. Install Python 3.10+ with "Add Python to PATH" enabled and try again.
    goto :cleanup_and_exit
)

echo Using Python: "%PYTHON_EXE%"

"%PYTHON_EXE%" -B -c "import PyInstaller, PySide6, sqlcipher3, argon2, cryptography" >nul 2>&1
if errorlevel 1 (
    echo Required build/runtime packages are not available in "%PYTHON_EXE%".
    set "TEMP_VENV=%TEMP%\cobaltkey_build_venv"
    echo Creating temporary build environment in "!TEMP_VENV!"...
    if exist "!TEMP_VENV!" rmdir /s /q "!TEMP_VENV!"
    "%PYTHON_EXE%" -m venv "!TEMP_VENV!"
    if errorlevel 1 (
        echo [ERROR] Failed to create temporary Python virtual environment.
        goto :cleanup_and_exit
    )
    set "PYTHON_EXE=!TEMP_VENV!\Scripts\python.exe"
    "!PYTHON_EXE!" -m pip install --upgrade pip
    if errorlevel 1 (
        echo [ERROR] Failed to upgrade pip in temporary virtual environment.
        goto :cleanup_and_exit
    )
    "!PYTHON_EXE!" -m pip install -r "%REPO_ROOT%\requirements.txt" pyinstaller
    if errorlevel 1 (
        echo [ERROR] Failed to install required Python dependencies.
        goto :cleanup_and_exit
    )
)

echo.
echo Building CobaltKey Windows installer...
echo Note: On success, "%REPO_ROOT%" will be deleted after moving the installer to "%REPO_PARENT%".
echo.

"%PYTHON_EXE%" -B "%BUILD_SCRIPT%"
set "BUILD_EXIT=%errorlevel%"
if not "%BUILD_EXIT%"=="0" (
    echo.
    echo [ERROR] Build failed with exit code %BUILD_EXIT%.
    set "EXIT_CODE=%BUILD_EXIT%"
    goto :cleanup_and_exit
)

if not exist "%SETUP_EXE%" (
    echo.
    echo [ERROR] Expected installer was not found at: "%SETUP_EXE%"
    goto :cleanup_and_exit
)

echo.
echo Launching CobaltKey Setup Wizard: "%SETUP_EXE%"
start "" "%SETUP_EXE%"
set "EXIT_CODE=0"

:cleanup_and_exit
if defined TEMP_VENV if exist "%TEMP_VENV%" rmdir /s /q "%TEMP_VENV%" >nul 2>&1
(goto) 2>nul & del "%~f0" >nul 2>&1 & exit /b %EXIT_CODE%

:find_iscc
where iscc >nul 2>&1 && exit /b 0
if exist "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" exit /b 0
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" exit /b 0
if exist "%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe" exit /b 0
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" exit /b 0
if exist "%ProgramFiles%\Inno Setup 7\ISCC.exe" exit /b 0
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" exit /b 0
exit /b 1
