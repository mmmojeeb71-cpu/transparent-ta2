[Setup]
AppName=Transparent TA
AppVersion=1.0.0
AppPublisher=AL-MUJEEB
DefaultDirName={autopf}\Transparent TA
DefaultGroupName=Transparent TA
OutputDir=..\dist
OutputBaseFilename=TransparentTA-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\windows\runner\resources\app_icon.ico
UninstallDisplayIcon={app}\transparent_ta.exe

[Files]
Source: "..\build\windows\x64\runner\Release\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Transparent TA"; Filename: "{app}\transparent_ta.exe"
Name: "{autodesktop}\Transparent TA"; Filename: "{app}\transparent_ta.exe"

[Run]
Filename: "{app}\transparent_ta.exe"; Description: "تشغيل Transparent TA"; Flags: nowait postinstall skipifsilent
