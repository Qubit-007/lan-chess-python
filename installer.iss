#define AppName "LAN Chess"
#define AppVersion "1.0.0"

[Setup]
AppId={{4B36F15D-31E0-4A5D-9AC0-CB89D48FA7C2}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\LAN Chess
DefaultGroupName={#AppName}
OutputDir=dist
OutputBaseFilename=LANChess-Setup
PrivilegesRequired=lowest
WizardStyle=modern
UninstallDisplayIcon={app}\LANChess.exe

[Files]
Source: "dist\LANChess.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\LAN Chess"; Filename: "{app}\LANChess.exe"
Name: "{autodesktop}\LAN Chess"; Filename: "{app}\LANChess.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Registry]
Root: HKCU; Subkey: "Software\Classes\lan-chess"; ValueType: string; ValueName: ""; ValueData: "URL:LAN Chess Game"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\lan-chess"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\lan-chess\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\LANChess.exe"" ""%1"""

[Run]
Filename: "{app}\LANChess.exe"; Description: "Launch LAN Chess"; Flags: postinstall nowait skipifsilent
