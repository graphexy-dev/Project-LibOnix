#define MyAppName "Project LibOnix"
#define MyAppVersion "1.0.1-pre"
#define MyAppExeName "LIBRADAT.exe"

[Setup]
AppId={{D38B9D81-6B3A-4A9A-A2D5-4DAA9E14F2F1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Project LibOnix
DefaultDirName={localappdata}\Programs\Project LibOnix
DefaultGroupName=Project LibOnix
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
WizardStyle=modern
Compression=lzma2/ultra64
SolidCompression=yes
LicenseFile=..\LICENSE
OutputDir=..\dist\installer
OutputBaseFilename=Project-LibOnix-Setup-{#MyAppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
english.CreateDesktopIcon=Create a desktop shortcut
spanish.CreateDesktopIcon=Crear un acceso directo en el escritorio
english.LaunchProgram=Launch Project LibOnix
spanish.LaunchProgram=Iniciar Project LibOnix

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "..\dist\LIBRADAT.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Project LibOnix"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\Project LibOnix"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram}"; Flags: postinstall nowait skipifsilent
