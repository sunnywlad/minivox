; Makes dist\MiniVox-Setup.exe from dist\MiniVox, with Inno Setup 6. See package.sh.
; Installed for the current user only: no administrator needed, and the settings
; live in the same folder.

[Setup]
AppId={{6C0F4B0B-3B0E-4A51-9B7A-6D9C6B1E52F1}
AppName=MiniVox
AppVersion={#Version}
AppPublisher=MiniVox
AppPublisherURL=https://github.com/sunnywlad/minivox
DefaultDirName={localappdata}\Programs\MiniVox
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
WizardStyle=modern
SetupIconFile=..\..\assets\logo.ico
UninstallDisplayIcon={app}\assets\logo.ico
SourceDir=..\..\dist\MiniVox
OutputDir=..
OutputBaseFilename=MiniVox-Setup
Compression=lzma2
SolidCompression=yes
; run.py holds it: Setup asks to quit MiniVox before replacing it.
AppMutex=MiniVox

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Files]
Source: "*"; Excludes: "\src\config.yaml"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
; A new version keeps the settings.
Source: "src\config.yaml"; DestDir: "{app}\src"; Flags: onlyifdoesntexist

[Icons]
Name: "{autoprograms}\MiniVox"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\run.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\logo.ico"

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\run.py"""; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,MiniVox}"; Flags: nowait postinstall skipifsilent

[Registry]
; Written by "Start with the computer" in the settings; removed with the application.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "MiniVox"; Flags: uninsdeletevalue dontcreatekey

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
