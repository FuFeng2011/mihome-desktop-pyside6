"""版本号与安装包脚本的自检。

守三件事：

1. 版本号只有一处来源（app/__init__.py），其余位置读它，不再各写一份；
2. installer.iss / assets/version_info.txt 与 __version__ 一致（升版本没漏）；
3. **覆盖升级**：装过旧版再跑新安装包，是原地替换，不是装出第二份。

第 3 条会真的在本机临时目录装两次、卸一次。它改的是 HKCU 的卸载记录，
所以结束前一定恢复：先卸掉测试副本，再确认注册表键已消失。
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import winreg
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FAILED = []


def check(name, fn):
    try:
        fn()
    except AssertionError as e:
        FAILED.append(name)
        print(f"[FAIL] {name}: {e}")
    except Exception as e:                    # noqa: BLE001
        FAILED.append(name)
        print(f"[FAIL] {name}: {type(e).__name__}: {e}")
    else:
        print(f"[ok]   {name}")


UNINSTALL_KEY = (r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
                 r"\{8F3C2B7A-5D4E-4A9B-9C1D-2E3F4A5B6C7D}_is1")


def read_reg(name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def test_single_source():
    from app import __version__ as v
    assert re.fullmatch(r"\d+\.\d+\.\d+", v), f"版本号格式不对: {v}"

    from app import diagnostics as D
    assert D.APP_VERSION == v, (D.APP_VERSION, v)

    from app import agent_api as A
    assert A.__version__ == v, (A.__version__, v)

    # 其余代码里不该再有硬编码的版本串
    src = (ROOT / "app" / "pages" / "profile.py").read_text(encoding="utf-8")
    assert "1.0.0" not in src, "profile.py 里还有硬编码的 1.0.0"
    assert "__version__" in src, "profile.py 没有从 app 读版本号"


def test_iss_in_sync():
    from app import __version__ as v
    text = (ROOT / "installer.iss").read_text(encoding="utf-8-sig")
    m = re.search(r'#define AppVersion "([^"]+)"', text)
    assert m, "installer.iss 里没有 #define AppVersion"
    assert m[1] == v, f"installer.iss AppVersion={m[1]}，app/__init__.py={v}"

    m = re.search(r"^VersionInfoVersion=(.+)$", text, re.MULTILINE)
    assert m, "installer.iss 里没有 VersionInfoVersion"
    assert m[1].strip() == v + ".0", f"VersionInfoVersion={m[1]}，应为 {v}.0"

    raw = (ROOT / "installer.iss").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), "installer.iss 丢了 UTF-8 BOM（中文会乱码）"


def test_version_info_in_sync():
    from app import __version__ as v
    text = (ROOT / "assets" / "version_info.txt").read_text(encoding="utf-8")
    quad = v + ".0"
    nums = ", ".join(v.split(".")) + ", 0"
    assert f"filevers=({nums})" in text, "version_info.txt 的 filevers 没同步"
    assert f"prodvers=({nums})" in text, "version_info.txt 的 prodvers 没同步"
    assert f"'FileVersion', '{quad}'" in text, "version_info.txt 的 FileVersion 没同步"
    assert f"'ProductVersion', '{quad}'" in text, "version_info.txt 的 ProductVersion 没同步"


def test_iss_has_upgrade_flags():
    """覆盖升级靠这几条，删掉任何一条都会退回「再装一份」。"""
    text = (ROOT / "installer.iss").read_text(encoding="utf-8-sig")
    for flag in ("UsePreviousAppDir=yes", "UsePreviousTasks=yes", "DisableDirPage=auto"):
        assert flag in text, f"installer.iss 缺少 {flag}"
    # 只看指令行，不看注释：注释里提到旧写法是解释原因，不是配置
    body = "\n".join(line for line in text.splitlines()
                     if line.strip() and not line.strip().startswith((";", "//")))
    assert "PrivilegesRequiredOverridesAllowed" not in body, (
        "installer.iss 又允许了 admin/user 双作用域，会导致同一产品出现两份安装记录"
    )
    assert "StaleInstallDir" in text, "缺少旧作用域副本清理逻辑"


def find_setup():
    from app import __version__ as v
    p = ROOT / f"米家桌面版_Setup_{v}.exe"
    return p if p.exists() else None


def _install(setup, extra=(), log=None):
    args = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/NOCANCEL"]
    args.extend(extra)
    if log:
        args.append(f"/LOG={log}")
    return subprocess.run([str(setup), *args], capture_output=True,
                          timeout=600).returncode


def _uninstall_in(dir_path):
    exe = Path(dir_path) / "unins000.exe"
    if not exe.exists():
        return
    subprocess.run([str(exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                   capture_output=True, timeout=600)


def test_upgrade_is_in_place():
    """装旧版 → 跑新版安装包（不给 /DIR）→ 必须还是同一个目录、只有一份。"""
    setup = find_setup()
    if setup is None:
        print("       (跳过：还没编译出当前版本的安装包)")
        return

    before = read_reg("InstallLocation")
    if before:                                  # 机器上已有真实安装，不拿它做实验
        raise AssertionError(f"本机已装有 {before}，跳过升级实装测试，避免动到真实安装")

    tmp = Path(tempfile.mkdtemp(prefix="mihome_upg_"))
    old_dir = tmp / "old"
    try:
        assert _install(setup, [f"/DIR={old_dir}"]) == 0, "首次安装失败"
        assert read_reg("InstallLocation"), "首次安装后没有卸载记录"
        first = read_reg("InstallLocation")

        # 关键：不给 /DIR，模拟用户双击新安装包
        assert _install(setup) == 0, "覆盖安装失败"
        second = read_reg("InstallLocation")

        assert Path(second).resolve() == Path(first).resolve(), (
            f"覆盖安装换了目录：{first} -> {second}")
        assert read_reg("DisplayVersion"), "覆盖安装后卸载记录丢了版本号"

        # 同一个目录里只该有一份卸载器（两个作用域并排装会出现两份）
        unins = list(Path(second).glob("unins*.exe"))
        assert len(unins) == 1, f"安装目录里有 {len(unins)} 个卸载器：{[p.name for p in unins]}"

        default_dir = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "米家桌面版"
        if default_dir.resolve() != Path(second).resolve():
            assert not default_dir.exists(), f"默认目录里又冒出一份：{default_dir}"
    finally:
        loc = read_reg("InstallLocation")
        if loc:
            _uninstall_in(loc)
        shutil.rmtree(tmp, ignore_errors=True)
        assert not read_reg("InstallLocation"), "测试结束后卸载记录没清干净"


if __name__ == "__main__":
    check("版本号单一来源", test_single_source)
    check("installer.iss 与版本同步", test_iss_in_sync)
    check("version_info.txt 与版本同步", test_version_info_in_sync)
    check("installer.iss 覆盖升级选项", test_iss_has_upgrade_flags)
    check("覆盖升级不装第二份", test_upgrade_is_in_place)

    print()
    if FAILED:
        print(f"FAILED: {len(FAILED)} 项 -> {', '.join(FAILED)}")
        sys.exit(1)
    print("全部通过：版本号单一来源 / 脚本同步 / 覆盖升级原地替换")
