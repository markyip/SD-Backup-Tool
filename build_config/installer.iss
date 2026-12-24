; Installer for the Photo Video Backup Tool. Compiled by build.py, which passes
; AppVersion and SourceDir.
;
; Installs for the current user, so no administrator password is needed.
; Run with /ALLUSERS to install for everybody instead.

[Setup]
; Same id as earlier versions, so they are upgraded in place.
AppId=Photo Video Backup Tool
AppName={cm:AppTitle}
AppVersion={#AppVersion}
AppVerName={cm:AppTitle} {#AppVersion}
AppPublisher=Mark Yip
AppPublisherURL=https://github.com/markyip/SD-Backup-Tool
UninstallDisplayName={cm:AppTitle}
UninstallDisplayIcon={app}\SD_Backup_Tool.exe
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\Photo Video Backup Tool
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
UsedUserAreasWarning=no
; Created by the program while it runs: never replace or remove it mid-backup.
AppMutex=SDBackupTool_Running
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; One question (desktop icon), then install.
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
WizardStyle=modern
SetupIconFile=..\assets\icon.ico
OutputBaseFilename=SD_Backup_Tool_Installer_v{#AppVersion}
Compression=lzma2/max
SolidCompression=yes

[Languages]
; The Windows language is used; English comes first as the fallback.
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "zh_TW"; MessagesFile: "compiler:Default.isl,ChineseTraditional.isl"

[CustomMessages]
en.AppTitle=Photo Video Backup Tool

[Messages]
en.ConfirmUninstall=Remove %1 from this computer?%n%nYour photos, videos and backups will NOT be deleted.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Program files of earlier versions
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\assets"
Type: files; Name: "{app}\Instructions.txt"
Type: filesandordirs; Name: "{autoprograms}\Photo Video Backup Tool"
Type: files; Name: "{autodesktop}\Photo Video Backup Tool.lnk"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{cm:AppTitle}"; Filename: "{app}\SD_Backup_Tool.exe"
Name: "{autodesktop}\{cm:AppTitle}"; Filename: "{app}\SD_Backup_Tool.exe"; Tasks: desktopicon

[Registry]
; Start in the installer's language; removing the program removes its settings.
Root: HKCU; Subkey: "Software\SDBackupTool"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\SDBackupTool\PhotoVideoBackupTool"; ValueType: string; ValueName: "language"; ValueData: "{language}"; Flags: createvalueifdoesntexist

[Run]
Filename: "{app}\SD_Backup_Tool.exe"; Description: "{cm:LaunchProgram,{cm:AppTitle}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Log files
Type: filesandordirs; Name: "{localappdata}\SDBackupTool"
