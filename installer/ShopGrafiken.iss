#ifndef AppVersion
  #define AppVersion "0.2.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\ShopGrafiken"
#endif

[Setup]
AppId={{7B6F4C1E-9C3D-4E57-A8D9-5C1F7E3B2A10}
AppName=ZQP Shop-Grafiken
AppVersion={#AppVersion}
AppVerName=ZQP Shop-Grafiken {#AppVersion}
AppPublisher=Stiftung ZQP (Zentrum für Qualität in der Pflege)
AppPublisherURL=https://www.zqp.de
AppSupportURL=https://github.com/ZQP/Shop-Grafiken/releases
AppUpdatesURL=https://github.com/ZQP/Shop-Grafiken/releases
DefaultDirName={autopf}\ZQP Shop-Grafiken
PrivilegesRequired=lowest
DefaultGroupName=ZQP Shop-Grafiken
DisableProgramGroupPage=yes
OutputDir=..\dist\installer
OutputBaseFilename=ShopGrafiken-Setup-{#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
CloseApplicationsFilter=*.exe
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\ShopGrafiken.exe

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\ZQP Shop-Grafiken"; Filename: "{app}\ShopGrafiken.exe"
Name: "{group}\ZQP Shop-Grafiken deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\ZQP Shop-Grafiken"; Filename: "{app}\ShopGrafiken.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ShopGrafiken.exe"; Description: "{cm:LaunchProgram,ZQP Shop-Grafiken}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\ShopGrafiken.exe"; Flags: nowait; Check: IsAutoUpdate

[Code]
function IsAutoUpdate: Boolean;
begin
  Result := ExpandConstant('{param:AUTOUPDATE|0}') = '1';
end;
