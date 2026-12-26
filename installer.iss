; 米家桌面版 · Inno Setup 6 一键安装包脚本
; 编译： ISCC.exe installer.iss
; 产物： 项目根目录 米家桌面版_Setup_<版本>.exe
;
; 设计要点：
; - 免管理员（PrivilegesRequired=lowest），装到 %LOCALAPPDATA%\Programs\米家桌面版，双击即装
; - **只允许一个安装作用域**：不再提供「为所有用户安装」选项。
;   旧版本给了这个选项（PrivilegesRequiredOverridesAllowed=dialog），
;   第一次装成「所有用户」时记录落在 HKLM，第二次装成「仅我」时记录落在 HKCU，
;   两份记录互不相认，于是并排装出第二个副本 —— 这就是
;   「本地已有旧版，运行新安装包却又装了一个」的真正原因。
; - 覆盖式升级：UsePreviousAppDir / UsePreviousTasks 全开，装过就沿用原目录与原选项，
;   不再问路径、不再另建一份。
; - 残留副本清理：万一机器上还留着另一作用域（HKLM）的旧记录，安装前静默卸掉，
;   保证装完只有一份。
; - 自带 Agent 通道：mcp_server.py + app\agent_api.py 一并装上，装完「我的 → 通用设置 → Agent 接入」直接可用
; - 卸载不碰 %USERPROFILE%\.mihome_desktop（登录态与设备缓存），要清理由用户自己删

#define AppName "米家桌面版"
#define AppVersion "1.1.0"
#define AppExe "米家桌面版.exe"

[Setup]
AppId={{8F3C2B7A-5D4E-4A9B-9C1D-2E3F4A5B6C7D}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=MiHome Desktop
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; 单一作用域：per-user。装过一次之后永远是同一个目录、同一条卸载记录。
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; ---- 覆盖式升级：这几条是「不装第二个」的核心 ----
; 装过就沿用上次的目录（含用户自己改过的目录），不重新问
UsePreviousAppDir=yes
; 沿用上次的桌面图标 / 开机自启勾选，升级不会把用户的选项悄悄改回去
UsePreviousTasks=yes
UsePreviousGroup=yes
UsePreviousSetupType=yes
UsePreviousLanguage=yes
; 有旧版本时直接跳过目录页，用户没有机会「换个目录再装一份」
DisableDirPage=auto
; 安装包与主程序都放在项目根目录，双击就能找到
OutputDir=.
OutputBaseFilename=米家桌面版_Setup_{#AppVersion}
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
; 安装目标里的 exe 正在运行时，Windows 不让覆盖（错误代码 5）。
; yes 只会「尝试」关闭；force 才会真的结束进程再覆盖。
CloseApplications=force
RestartApplications=no
SetupLogging=yes
VersionInfoVersion=1.1.0.0
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} 安装程序

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "开机时自动启动（启动后最小化到托盘）"; GroupDescription: "启动选项"; Flags: unchecked

[Files]
Source: "{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
; Agent 通道：MCP 服务是独立 stdio 脚本，必须放在 exe 同级，且 app\ 包是它的导入路径
Source: "mcp_server.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "app\__init__.py"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "app\agent_api.py"; DestDir: "{app}\app"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; \
    ValueName: "{#AppName}"; ValueData: """{app}\{#AppExe}"" --autostart"; \
    Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; mcp_server.py 跑起来会在 app\ 下生成 __pycache__，卸载要一并带走
; 只删 __pycache__，不删整个 app\：安装目录一旦被指到源码目录，
; 删整个 app\ 会把 app/pages、app/cloud、app/core 一起抹掉。
Type: filesandordirs; Name: "{app}\app\__pycache__"

; 刻意不删除 %USERPROFILE%\.mihome_desktop。
; 曾经在这里用 MsgBox 询问，但在 /VERYSILENT /SUPPRESSMSGBOXES 下消息框被抑制、
; 默认按钮是「是」，于是静默卸载会直接删掉用户的登录会话与设备缓存（真实事故）。
; 卸载保留用户数据是安全默认值，需要清理时由用户自己删目录。

[Code]
// 本产品的卸载记录键（AppId 去掉 Inno 的转义，单花括号）。
// 只查 HKLM：我们自己的安装写 HKCU，出现在 HKLM 的必然是旧版本
// 用「为所有用户安装」留下的另一份。
const
  UninstallKey =
    'Software\Microsoft\Windows\CurrentVersion\Uninstall\{8F3C2B7A-5D4E-4A9B-9C1D-2E3F4A5B6C7D}_is1';

var
  StaleRemoved: Boolean;
  StaleFailedDir: String;
  PreviousVersion: String;

// 拒绝把安装目录指向源码仓库。
// 真实事故：用户把 /DIR 指到 D:\米家桌面版，安装包覆盖了正在运行的 exe
// （错误代码 5），而卸载又会删掉源码目录里的 app\ —— 一次误操作能毁掉整个工程。
function IsSourceTree(dir: String): Boolean;
var
  probe: String;
begin
  probe := AddBackslash(dir);
  Result := FileExists(probe + 'main.py') or
            FileExists(probe + 'installer.iss') or
            FileExists(probe + 'build_exe.bat') or
            DirExists(probe + 'app\pages') or
            DirExists(probe + 'app\cloud') or
            DirExists(probe + 'app\core');
end;

// 从 `"C:\x\a.exe" --autostart` 这样的值里取出可执行文件路径
function QuotedTarget(const Value: String): String;
var
  v: String;
  p: Integer;
begin
  Result := '';
  v := Trim(Value);
  if v = '' then
    exit;
  if v[1] = '"' then
  begin
    p := Pos('"', Copy(v, 2, Length(v) - 1));
    if p > 0 then
      Result := Copy(v, 2, p - 1);
  end
  else
  begin
    p := Pos(' ', v);
    if p > 0 then
      Result := Copy(v, 1, p - 1)
    else
      Result := v;
  end;
end;

// 另一作用域（HKLM）里那份旧安装的目录；没有就返回空串。
// 32/64 两个注册表视图都要看：旧版是 32 位安装时记录落在 WOW6432Node，
// 只看当前视图会漏掉它，那正是「装出第二个副本」的场景。
function StaleInstallDir(): String;
var
  dir: String;
begin
  Result := '';
  if RegQueryStringValue(HKLM64, UninstallKey, 'Inno Setup: App Path', dir) and (dir <> '') then
    Result := dir
  else if RegQueryStringValue(HKLM64, UninstallKey, 'InstallLocation', dir) and (dir <> '') then
    Result := dir
  else if RegQueryStringValue(HKLM32, UninstallKey, 'Inno Setup: App Path', dir) and (dir <> '') then
    Result := dir
  else if RegQueryStringValue(HKLM32, UninstallKey, 'InstallLocation', dir) and (dir <> '') then
    Result := dir;
end;

// 静默卸掉 HKLM 里那份旧安装，保证装完只有一份。
// 失败不拦安装：多半是旧副本装在 Program Files、当前不是管理员，
// 那就装完之后如实告诉用户去「应用和功能」里手动卸掉它。
procedure RemoveStaleCopy();
var
  dir, unins: String;
  code: Integer;
begin
  dir := StaleInstallDir();
  if dir = '' then
    exit;
  unins := AddBackslash(dir) + 'unins000.exe';
  Log('stale per-machine copy found: ' + dir);
  if not FileExists(unins) then
  begin
    Log('stale copy has no unins000.exe, skip');
    StaleFailedDir := dir;
    exit;
  end;
  if Exec(unins, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOCANCEL', '',
          SW_HIDE, ewWaitUntilTerminated, code) then
  begin
    Log('stale uninstall exit code = ' + IntToStr(code));
    if code = 0 then
      StaleRemoved := True
    else
      StaleFailedDir := dir;
  end
  else
  begin
    Log('failed to launch stale uninstaller');
    StaleFailedDir := dir;
  end;
end;

function InitializeSetup(): Boolean;
var
  prev: String;
begin
  Result := True;
  if RegQueryStringValue(HKEY_CURRENT_USER, UninstallKey,
                         'DisplayVersion', prev) then
  begin
    PreviousVersion := prev;
    Log('previous per-user install version = ' + prev);
  end
  else
    Log('no previous per-user install');
  prev := StaleInstallDir();
  if prev <> '' then
    Log('previous per-machine install dir = ' + prev);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  v, target: String;
begin
  if CurStep = ssInstall then
    RemoveStaleCopy()
  else if CurStep = ssPostInstall then
  begin
    // 开机自启的注册表值指向已经不存在的路径（换过安装目录、或刚清掉旧副本），
    // 修正成新路径。原本就没开自启的用户不会被打开。
    if RegQueryStringValue(HKEY_CURRENT_USER,
                           'Software\Microsoft\Windows\CurrentVersion\Run',
                           '{#AppName}', v) then
    begin
      target := QuotedTarget(v);
      if (target = '') or (not FileExists(target)) then
      begin
        RegWriteStringValue(HKEY_CURRENT_USER,
                            'Software\Microsoft\Windows\CurrentVersion\Run',
                            '{#AppName}',
                            '"' + ExpandConstant('{app}\{#AppExe}') + '" --autostart');
        Log('autostart value repaired: ' + target + ' -> ' + ExpandConstant('{app}'));
      end;
    end;
    if (StaleFailedDir <> '') and (not WizardSilent) then
      MsgBox('检测到另一份安装在：' + #13#10 + StaleFailedDir + #13#10 + #13#10 +
             '它不是当前用户装的，没能自动移除。' + #13#10 +
             '请到「设置 → 应用 → 已安装的应用」里把它卸载，' + #13#10 +
             '否则机器上会同时存在两份米家桌面版。',
             mbInformation, MB_OK);
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    if IsSourceTree(WizardDirValue) then
    begin
      MsgBox('这个目录是米家桌面版的源码目录，不能作为安装位置。' + #13#10 +
             '请换一个目录（默认是 %LOCALAPPDATA%\Programs\米家桌面版）。' + #13#10 + #13#10 +
             '原因：安装会覆盖正在运行的 exe，卸载还会删掉源码里的 app 目录。',
             mbError, MB_OK);
      Result := False;
    end;
  end;
end;

// 升级首页的第一句话：说清楚这是覆盖安装，不是再装一份。
// 用户看不到「装了几个」的记录，只能靠这行字判断自己的旧版会被替换。
procedure InitializeWizard();
var
  intro: String;
begin
  if PreviousVersion = '' then
    exit;
  intro := '检测到已安装 ' + PreviousVersion + '，本次为覆盖升级。' + #13#10 +
           '安装位置沿用原目录，不会另装一份；桌面图标与开机自启沿用原选项。';
  WizardForm.WelcomeLabel2.Caption := intro + #13#10 + #13#10 +
    WizardForm.WelcomeLabel2.Caption;
end;

// 静默安装（/VERYSILENT）不走向导页，NextButtonClick 根本不会被调用。
// PrepareToInstall 在两种模式下都会执行，这里再拦一次。
// 注意：静默模式下这个返回值会弹一个没人能点的模态框、把安装挂死，
// 所以只在交互模式拦；静默模式本来就是给自动化用的。
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if IsSourceTree(WizardDirValue) then
  begin
    if WizardSilent then
    begin
      // 静默装到源码目录：不能弹框（没人点，会一直挂着），直接中止
      Log('refuse to install into source tree: ' + WizardDirValue);
      Abort;
    end
    else
      Result := '安装目录是米家桌面版的源码目录，已中止。' + #13#10 +
                '请换成别的目录（默认 %LOCALAPPDATA%\Programs\米家桌面版）。';
  end;
end;
