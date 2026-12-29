#define AppName        "G3M"
#define AppVersion     "3.4.9"
#define AppExeName     "G3M.exe"
#define AppIcon        "assets\\icons\\icon.ico"
#define AppSmallIcon   "assets\\SmallIcon.bmp"
#define AppWizardImage "assets\\WizardImage.bmp"
#ifndef AppArchitecture
  #define AppArchitecture "x64compatible"
#endif
#ifndef AppArchitectureName
  #define AppArchitectureName "x86_64"
#endif

[Setup]
AppId={{6A8E9F32-1B3A-4F2F-9C0A-6E28B9B8C5D1}}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
Compression=lzma
SolidCompression=yes
SetupIconFile={#AppIcon}
WizardStyle=modern
DisableDirPage=no
UsePreviousAppDir=yes
UsePreviousTasks=yes
PrivilegesRequiredOverridesAllowed=commandline
UsePreviousPrivileges=no
Uninstallable=not IsFileUpdate
WizardSmallImageFile={#AppSmallIcon}
WizardImageFile={#AppWizardImage}
OutputBaseFilename={#AppName}_setup_{#AppVersion}_{#AppArchitectureName}
OutputDir=..\\Output
ArchitecturesAllowed={#AppArchitecture}
ArchitecturesInstallIn64BitMode={#AppArchitecture}
MinVersion=0,10.0.17763
ShowLanguageDialog=yes
LanguageDetectionMethod=uilanguage

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\\Spanish.isl"
Name: "russian"; MessagesFile: "compiler:Languages\\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[Files]
Source: "..\\dist\\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#AppIcon}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\\{#AppName}"; Filename: "{app}\\{#AppExeName}"; IconFilename: "{app}\\icon.ico"; Check: not IsFileUpdate
Name: "{autodesktop}\\{#AppName}"; Filename: "{app}\\{#AppExeName}"; IconFilename: "{app}\\icon.ico"; Tasks: desktopicon; Check: not IsFileUpdate

[Run]
Filename: "{app}\\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent shellexec

[Code]
function IsFileUpdate(): Boolean;
begin
  { A writable installation already has its machine-wide shortcuts and uninstaller. }
  Result := (not IsAdminInstallMode) and (ExpandConstant('{param:G3MUPDATE|0}') = '1');
end;

function InitializeSetup(): Boolean;
var
  Win: TWindowsVersion;
begin
  GetWindowsVersionEx(Win);

  if (Win.Major < 10) or ((Win.Major = 10) and (Win.Build < 17763)) then
  begin
    MsgBox('G3M supports only Windows 10 1809 and higher.'#13#10 +
           'Installation will be cancelled.', mbCriticalError, MB_OK);
    Result := False;
    Exit;
  end
  else
    Result := True;
end;

