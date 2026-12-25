# Windows Installer (`installer/windows_installer/`)

This directory contains the PyInstaller specification (`CobaltKey.spec`) and Inno Setup 6 script (`CobaltKey.iss`) used to build the **unsigned** Windows distribution of CobaltKey v1.0.0.

## Build Process (Unsigned)

1. Stage and compile the obfuscated production bundle (`dist/production/CobaltKey/`):
   ```powershell
   .\.venv\Scripts\python.exe build_scripts\build_production.py
   ```
2. Verify the compiled binary launches in isolation:
   ```powershell
   .\.venv\Scripts\python.exe build_scripts\verify_binary_launch.py --binary dist\production\CobaltKey\CobaltKey.exe
   ```
3. Build the Inno Setup installer (requires Inno Setup 6):
   ```powershell
   & "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\windows_installer\CobaltKey.iss
   ```
   Output: `releases/windows/CobaltKey-Setup-1.0.0-win64.exe`

4. (Optional) Create the portable ZIP archive:
   ```powershell
   Compress-Archive -Path "dist\production\CobaltKey\*" -DestinationPath "releases\windows\CobaltKey-1.0.0-win64-portable.zip" -Force
   ```

## Notes

- **Unsigned Distribution**: No Authenticode code-signing certificate is used. Users may see a Windows SmartScreen prompt on first launch (*More info → Run anyway*).
- **Per-User Install**: `CobaltKey.iss` sets `PrivilegesRequired=lowest` so installation does not require administrator privileges by default.
- **Data Preservation**: Uninstalling removes application binaries and shortcuts while preserving `%LOCALAPPDATA%\.ckdata`.
