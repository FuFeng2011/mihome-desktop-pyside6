# 米家桌面版 · 项目约定

`D:\米家桌面版` — PySide6 写的米家桌面客户端（单文件 exe + Inno Setup 安装包）。

## 改完必须打包（一条命令）

```powershell
cmd /c "cd /d D:\米家桌面版 && build_exe.bat"
cmd /c "cd /d D:\米家桌面版 && build_installer.bat"
```

两条都用 `cmd /c "cd /d ... && xxx.bat"` 的形式调用；
直接 `cmd /c build_exe.bat` 会报 not recognized（不会切目录）。

- `build_exe.bat` → 项目根目录 `米家桌面版.exe`（约 213 MB，PyInstaller 单文件、无控制台）
- `build_installer.bat` → 项目根目录 `米家桌面版_Setup_<版本>.exe`（约 214 MB）
- 打包前先 `Get-Process -Name '米家桌面版' | Stop-Process -Force`，否则覆盖 exe 报错误代码 5

## 版本号只改一处

版本号唯一来源是 `app/__init__.py` 的 `__version__`，`diagnostics.py`、
`agent_api.py`、`pages/profile.py`、`mcp_server.py` 全部 `from app import __version__`。
改版本用：

```powershell
python tools\bump_version.py --minor   # 大更新：1.1.0 → 1.2.0
python tools\bump_version.py --patch   # 小更新：1.1.0 → 1.1.1
python tools\bump_version.py --set 2.0.0
```

它同时同步 `installer.iss` 的 `#define AppVersion` / `VersionInfoVersion` 与
`assets/version_info.txt` 的四个版本字段。手改 `app/__init__.py` 之后也要跑一次，
让其余文件跟上（版本号没变它也会照写）。

## 安装包

- `installer.iss` 必须是 **UTF-8 BOM + CRLF**。`edit`/`write` 工具改完会丢 BOM，
  补 BOM 时注意别补成两个（双 BOM 会让 ISCC 报 `Text is not inside a section`）。
  用 `tools/test_version_and_upgrade.py` 里的 `test_iss_in_sync` 兜底。
- `build_installer.bat` 是 **ASCII-only + CRLF**（cmd.exe 按 ANSI 读 .bat，中文会乱码）。
- 升级必须是**覆盖式**（原地替换），不能装出第二份。靠 `PrivilegesRequired=lowest`
  （只允许 per-user 一个作用域）+ `UsePreviousAppDir` / `UsePreviousTasks` /
  `DisableDirPage=auto` 实现。`tools/test_version_and_upgrade.py` 会真装两次验证。
- 卸载**刻意不删** `%USERPROFILE%\.mihome_desktop`（登录态与设备缓存）。
  不要加任何自动删数据的代码——历史上静默卸载真删过一次用户数据。

## 测试

```powershell
$env:QT_QPA_PLATFORM='offscreen'
Get-ChildItem tools\test_*.py | ForEach-Object { python -X utf8 $_.FullName }
```

- 全套 51 个，必须全绿再打包。
- **不要**注入 `MIHOME_DATA_DIR=%USERPROFILE%\.mihome_desktop`，
  `test_logged_out_empty.py` 会失败。
- 涉及真实账号会话的测试必须自己建临时 `session_path`，
  否则会读到本机真实 `cookies.json`（`test_valid_ssecurity.py` 踩过）。

## 离屏跑长脚本

PySide6 离屏脚本不能 `pwsh ... | Select-Object -Last N`（会等进程退出）。
用 `Start-Process -RedirectStandardOutput <log>` 再 `Get-Content`。

## 写文件

- 含中文的 `.py`/`.md` 只用 `write`/`edit`，不要用 pwsh 管道改（编码会坏）。
- `build_exe.bat` 是 GBK/ANSI；`build_installer.bat` 是 ASCII。
- `DEVLOG.md` 顶部追加一条：改了什么 / 为什么 / 验证。
