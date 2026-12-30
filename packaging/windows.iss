#ifdef CommissioningEdition
#define ProductName "Pulse Lighting Pro Hardware Commissioning"
#define ProductID "{{E7E9F7EE-CC8A-45EE-906D-A5B91D1E2572}"
#define PackageName "PulseLightingPro-Commissioning-Windows-x64"
#elif defined(TrialEdition)
#define ProductName "Pulse Lighting Pro Trial 10"
#define ProductID "{{5D0B7C9E-3A42-4F6E-9B1D-7E27C4A8F107}"
#define PackageName "PulseLightingPro-Trial10-Windows-x64"
#else
#define ProductName "Pulse Lighting Pro"
#define ProductID "{{7C1860B5-5B45-4FF0-AEC3-BDA4A538289B}"
#define PackageName "PulseLightingPro-Windows-x64"
#endif
[Setup]
AppId={#ProductID}
AppName={#ProductName}
AppVersion=0.1.0
DefaultDirName={localappdata}\Programs\{#ProductName}
DefaultGroupName={#ProductName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\installers
OutputBaseFilename={#PackageName}
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\PulseLightingPro.exe
#ifdef SignWindows
SignTool=PulseSigning
SignedUninstaller=yes
#endif

[Files]
Source: "..\dist\PulseLightingPro\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#ProductName}"; Filename: "{app}\PulseLightingPro.exe"

[Run]
Filename: "{app}\PulseLightingPro.exe"; WorkingDir: "{app}"; Description: "Launch {#ProductName}"; Flags: nowait postinstall skipifsilent
