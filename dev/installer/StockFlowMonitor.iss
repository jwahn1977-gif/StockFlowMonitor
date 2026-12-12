; StockFlowMonitor 설치판 (Inno Setup 6) — 팀원용. 사용자 폴더에 설치 (관리자 권한 없음, 설정 · 계좌 기록을 프로그램 폴더에 씀).
; 만들기: ISCC.exe /DAppVer=0.9.0 dev\installer\StockFlowMonitor.iss  (원본 = release\StockFlowMonitor, PyInstaller 결과)
; 받은 자료 캐시 (data) 는 넣지 않는다 — 설치한 PC 에서 처음부터 받는다.
#ifndef AppVer
  #define AppVer "0.0.0"
#endif
#ifndef SrcDir
  #define SrcDir "..\..\release\StockFlowMonitor"
#endif
#ifndef OutDir
  #define OutDir "..\..\release"
#endif

[Setup]
AppId={{4E8A1C37-9B2D-4F60-A5E1-7D3C2B9F0A64}
AppName=StockFlowMonitor
AppVersion={#AppVer}
AppVerName=StockFlowMonitor {#AppVer}
AppPublisher=RAONX
DefaultDirName={localappdata}\Programs\RAONX\StockFlowMonitor
DefaultGroupName=RAONX
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutDir}
OutputBaseFilename=StockFlowMonitor_Setup_v{#AppVer}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\..\app.ico
UninstallDisplayIcon={app}\StockFlowMonitor.exe
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SrcDir}\*"; DestDir: "{app}"; Excludes: "\data\*,\config\*"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\StockFlowMonitor"; Filename: "{app}\StockFlowMonitor.exe"; IconFilename: "{app}\app.ico"
Name: "{autodesktop}\StockFlowMonitor"; Filename: "{app}\StockFlowMonitor.exe"; IconFilename: "{app}\app.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\StockFlowMonitor.exe"; Description: "{cm:LaunchProgram,StockFlowMonitor}"; Flags: nowait postinstall skipifsilent
