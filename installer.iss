; Inno Setup Script for All-in-one Converter
; Produces a fast-starting, non-admin Windows installer with optional right-click context menu integration.

#define MyAppName "All-in-one Converter"
#define MyAppVersion "1.2.1"
#define MyAppPublisher "All-in-one Converter Contributors"
#define MyAppURL "https://github.com/DanielLam1111/All-in-one-Converter"
#define MyAppExeName "AllInOneConverter.exe"

[Setup]
AppId={{8F54C712-9B8A-4D2E-A139-22D8A6B8F41E}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\AllInOneConverter
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=LICENSE
OutputDir=Output
OutputBaseFilename=AllInOneConverter-Setup-{#MyAppVersion}
SetupIconFile=assets\app.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "contextmenu"; Description: "Add 'Convert with All-in-one Converter' to Windows right-click menu"; GroupDescription: "Windows Integration:"

[Files]
Source: "dist\AllInOneConverter\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Register per-user Windows Explorer context menu (cleanly removed on uninstall)
Root: HKCU; Subkey: "Software\Classes\*\shell\AllInOneConverter"; ValueType: string; ValueName: ""; ValueData: "Convert with All-in-one Converter"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\AllInOneConverter"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#MyAppExeName}"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\AllInOneConverter"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Document"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\AllInOneConverter\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: contextmenu

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
