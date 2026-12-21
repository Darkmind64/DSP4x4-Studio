; Installeur DSP4x4 Studio (Inno Setup 6)
#define AppName "DSP4x4 Studio"
#define AppVersion "1.4.0"
[Setup]
AppId={{6F1C7E2A-4D3B-4B8E-9A21-D5F44A0C4C44}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Davy Eprinchard A.A.M.I
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=installer
OutputBaseFilename=DSP4x4-Studio-{#AppVersion}-setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#AppName}.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; installation par utilisateur : pas de demande d'administrateur, mises Ã  jour silencieuses possibles
PrivilegesRequired=lowest
CloseApplications=yes
RestartApplications=no
ArchitecturesInstallIn64BitMode=x64compatible
[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
[Tasks]
Name: "desktopicon"; Description: "CrÃ©er un raccourci sur le Bureau"; Flags: unchecked
[Files]
Source: "dist\{#AppName}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppName}.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\{#AppName}.exe"; Description: "Lancer {#AppName}"; Flags: nowait postinstall skipifsilent
; relance aprÃ¨s une mise Ã  jour automatique (installation silencieuse)
Filename: "{app}\{#AppName}.exe"; Flags: nowait skipifnotsilent
