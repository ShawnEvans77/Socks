; The installer, for Inno Setup 6. Run it through release/build.py, which passes
; Version, Files (the folder PyInstaller made) and Output.
; It needs no administrator password: everything goes in the user's own folders.

[Setup]
AppId={{6E3B0B0D-3C0B-4C39-9F0B-50C5A1D6C7E1}
AppName=Socks
AppVersion={#Version}
AppPublisher=Shawn Evans
AppPublisherURL=https://github.com/ShawnEvans77/Socks
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\Socks
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
MinVersion=10.0.14393
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force
RestartApplications=no
OutputDir={#Output}
OutputBaseFilename=SocksSetup
SetupIconFile=..\desktop\socks.ico
UninstallDisplayIcon={app}\Socks.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

[Tasks]
Name: desktop; Description: "Put Socks on my desktop"
Name: desktopcmd; Description: "Put the command line version on my desktop too"; Flags: unchecked

[InstallDelete]
; An update must not leave the last version's files behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Files}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Socks"; Filename: "{app}\Socks.exe"
Name: "{autoprograms}\Socks Command Line"; Filename: "{app}\SocksCmd.exe"
Name: "{autodesktop}\Socks"; Filename: "{app}\Socks.exe"; Tasks: desktop
Name: "{autodesktop}\Socks Command Line"; Filename: "{app}\SocksCmd.exe"; Tasks: desktopcmd

[Run]
Filename: "{app}\Socks.exe"; Description: "Open Socks"; Flags: nowait postinstall skipifsilent
; An update started from inside Socks runs silently, then opens the program it came from.
Filename: "{app}\Socks.exe"; Flags: nowait; Check: Reopen('window')
Filename: "{app}\SocksCmd.exe"; Flags: nowait; Check: Reopen('cmd')

[UninstallDelete]
; The window's cache. The database and the timesheets are the user's, so they stay.
Type: filesandordirs; Name: "{localappdata}\Socks\window"

[Code]
// Socks draws its window with WebView2, which Windows 11 and most Windows 10
// computers already have. If it is missing, get Microsoft's own installer for it.
function HasVersion(Root: Integer; Key: String): Boolean;
var
  Found: String;
begin
  Result := RegQueryStringValue(Root, Key + '\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Found)
    and (Found <> '') and (Found <> '0.0.0.0');
end;

function HasWebView2: Boolean;
begin
  Result := HasVersion(HKLM, 'SOFTWARE\WOW6432Node') or HasVersion(HKCU, 'Software');
end;

// /reopen=window or /reopen=cmd on the command line.
function Reopen(Name: String): Boolean;
begin
  Result := CompareText(ExpandConstant('{param:reopen|}'), Name) = 0;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if HasWebView2 then
    exit;
  try
    DownloadTemporaryFile('https://go.microsoft.com/fwlink/p/?LinkId=2124703', 'WebView2Setup.exe', '', nil);
    Exec(ExpandConstant('{tmp}\WebView2Setup.exe'), '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Code);
  except
    // No internet, say. Socks explains what is missing when it opens.
    Log(GetExceptionMessage);
  end;
end;
