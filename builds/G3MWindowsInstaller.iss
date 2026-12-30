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
AppendDefaultDirName=no
UsePreviousAppDir=yes
UsePreviousTasks=yes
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

[CustomMessages]
english.PortableUpdate=To update a portable copy, select the folder that contains G3M.exe.
spanish.PortableUpdate=Para actualizar una copia portátil, selecciona la carpeta que contiene G3M.exe.
russian.PortableUpdate=Чтобы обновить переносную копию, выберите папку с G3M.exe.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[Files]
Source: "..\\dist\\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#AppIcon}"; DestDir: "{app}"; Flags: ignoreversion; Check: not IsFileUpdate

[Icons]
Name: "{autoprograms}\\{#AppName}"; Filename: "{app}\\{#AppExeName}"; IconFilename: "{app}\\icon.ico"; Check: not IsFileUpdate
Name: "{autodesktop}\\{#AppName}"; Filename: "{app}\\{#AppExeName}"; IconFilename: "{app}\\icon.ico"; Tasks: desktopicon; Check: not IsFileUpdate

[Run]
Filename: "{app}\\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent shellexec

[Code]
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6A8E9F32-1B3A-4F2F-9C0A-6E28B9B8C5D1}';

var
  FileUpdate: Boolean;

procedure InitializeWizard();
begin
  WizardForm.SelectDirLabel.Caption := CustomMessage('PortableUpdate');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  InstalledDir: String;
begin
  Result := '';
  if not RegQueryStringValue(HKLM64, UninstallKey + '}_is1', 'InstallLocation', InstalledDir) then
    RegQueryStringValue(HKLM64, UninstallKey + '_is1', 'InstallLocation', InstalledDir);
  FileUpdate := FileExists(ExpandConstant('{app}\{#AppExeName}')) and
    (CompareText(AddBackslash(InstalledDir), AddBackslash(ExpandConstant('{app}'))) <> 0);
end;

function IsFileUpdate(): Boolean;
begin
  Result := FileUpdate;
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

