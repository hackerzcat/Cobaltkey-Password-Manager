; Inno Setup script for CobaltKey (Windows Installer)
; Typically invoked by installer/build_release.py with /DSTAGING_DIR=... /DOUTPUT_DIR=...

#define MyAppName "CobaltKey"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "CobaltKey"
#define MyAppExeName "CobaltKey.exe"
#ifndef STAGING_DIR
  #define STAGING_DIR "..\..\.packaging_tmp\dist\CobaltKey"
#endif
#ifndef OUTPUT_DIR
  #define OUTPUT_DIR "..\..\releases\windows"
#endif

[Setup]
AppId={{7C4B91E2-8F14-4C9A-B7D3-9A2E5C1084F1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\CobaltKey
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=..\..\LICENSE
OutputDir={#OUTPUT_DIR}
OutputBaseFilename=CobaltKey-Setup-{#MyAppVersion}-win64
SetupIconFile=..\..\assets\icons\cobaltkey.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#STAGING_DIR}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
