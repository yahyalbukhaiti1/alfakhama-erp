; Inno Setup 6 script for الفخامة موبايل (Alfakhama Mobile SaaS)
; Keeps Django source maintainable and EXCLUDES local DBs, backups, media, and secrets.

#define MyAppName "الفخامة"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "الفخامة موبايل"
#define MyAppExeName "launch_alfakhama.pyw"

[Setup]
AppId={{8F9E4C21-3B7A-4D56-9A12-0E7F6B4C8D90}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\AlfakhamaMobile
DefaultGroupName={#MyAppName}
OutputDir=D:\alfakhama_mobile_v2\desktop\dist
OutputBaseFilename=Alfakhama_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "إنشاء أيقونة الفخامة على سطح المكتب"; GroupDescription: "اختصارات:"

[Files]
Source: "D:\alfakhama_mobile_v2\manage.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "D:\alfakhama_mobile_v2\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "D:\alfakhama_mobile_v2\.env.example"; DestDir: "{app}"; Flags: ignoreversion
Source: "D:\alfakhama_mobile_v2\apps\*"; DestDir: "{app}\apps"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "*\__pycache__\*,*.pyc"
Source: "D:\alfakhama_mobile_v2\config\*"; DestDir: "{app}\config"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "*\__pycache__\*,*.pyc"
Source: "D:\alfakhama_mobile_v2\templates\*"; DestDir: "{app}\templates"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "D:\alfakhama_mobile_v2\static\*"; DestDir: "{app}\static"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "D:\alfakhama_mobile_v2\desktop\launch_alfakhama.pyw"; DestDir: "{app}\desktop"; Flags: ignoreversion
Source: "D:\alfakhama_mobile_v2\desktop\first_run_setup.py"; DestDir: "{app}\desktop"; Flags: ignoreversion
Source: "D:\alfakhama_mobile_v2\desktop\provision_postgres.ps1"; DestDir: "{app}\desktop"; Flags: ignoreversion
Source: "D:\alfakhama_mobile_v2\desktop\vendors\python_embed\*"; DestDir: "{app}\python_embed"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "D:\alfakhama_mobile_v2\desktop\vendors\postgresql-18.7-1-windows-x64.exe"; DestDir: "{app}\vendors"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\python_embed\pythonw.exe"; Parameters: """{app}\desktop\{#MyAppExeName}"""; WorkingDir: "{app}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\python_embed\pythonw.exe"; Parameters: """{app}\desktop\{#MyAppExeName}"""; WorkingDir: "{app}"; Tasks: desktopicon

[Dirs]
Name: "{localappdata}\AlfakhamaMobile\media"
Name: "{localappdata}\AlfakhamaMobile\backups"

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\desktop\provision_postgres.ps1"" -AppDir ""{app}"""; StatusMsg: "جارٍ تجهيز قاعدة بيانات PostgreSQL 18.7 محلياً..."; Flags: runhidden waituntilterminated
Filename: "{app}\python_embed\python.exe"; Parameters: """{app}\desktop\first_run_setup.py"""; WorkingDir: "{app}"; StatusMsg: "تشغيل معالج الإعداد الأولي..."; Flags: waituntilterminated postinstall skipifsilent
