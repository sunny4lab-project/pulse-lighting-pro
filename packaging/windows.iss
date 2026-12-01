[Setup]
AppId={{7C1860B5-5B45-4FF0-AEC3-BDA4A538289B}
AppName=Pulse Lighting Pro
AppVersion=0.1.0
DefaultDirName={localappdata}\Programs\Pulse Lighting Pro
DefaultGroupName=Pulse Lighting Pro
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\installers
OutputBaseFilename=PulseLightingPro-Windows-x64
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
Name: "{group}\Pulse Lighting Pro"; Filename: "{app}\PulseLightingPro.exe"

[Run]
Filename: "{app}\PulseLightingPro.exe"; WorkingDir: "{app}"; Description: "Launch Pulse Lighting Pro"; Flags: nowait postinstall skipifsilent
