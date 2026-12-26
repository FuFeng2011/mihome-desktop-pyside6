# -*- coding: utf-8 -*-
"""升版本：一处改，全仓同步。

版本规则（用户 2026-12-13 定）：

- 大更新（新增功能、行为改变）→ MINOR +1，PATCH 归零：1.0.0 → 1.1.0
- 小更新（修 bug、调文案）    → PATCH +1，MINOR 不动：1.1.0 → 1.1.1

用法：
    python tools\\bump_version.py --minor      # 大更新
    python tools\\bump_version.py --patch      # 小更新
    python tools\\bump_version.py --set 1.2.0  # 直接指定

只改这三处，别手改其余位置（其余代码都从 app/__init__.py 读）：

    app\\__init__.py          __version__ = "x.y.z"
    assets\\version_info.txt  filevers/prodvers + FileVersion/ProductVersion
    installer.iss            #define AppVersion / VersionInfoVersion

改完记得重新打包（build_exe.bat → build_installer.bat）。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT_PY = ROOT / "app" / "__init__.py"
VERSION_INFO = ROOT / "assets" / "version_info.txt"
INSTALLER = ROOT / "installer.iss"

_RE_VERSION = re.compile(r'^__version__ = "(\d+)\.(\d+)\.(\d+)"$', re.MULTILINE)


def read_current() -> tuple[int, int, int]:
    text = INIT_PY.read_text(encoding="utf-8")
    m = _RE_VERSION.search(text)
    if not m:
        raise SystemExit(f'[bump] 在 {INIT_PY} 里找不到 __version__ = "x.y.z"')
    return int(m[1]), int(m[2]), int(m[3])


def write_init(ver: str) -> None:
    text = INIT_PY.read_text(encoding="utf-8")
    new, n = _RE_VERSION.subn(f'__version__ = "{ver}"', text)
    if n != 1:
        raise SystemExit(f"[bump] {INIT_PY} 里 __version__ 匹配到 {n} 处，应为 1")
    INIT_PY.write_text(new, encoding="utf-8")


def write_version_info(ver: str) -> None:
    quad = ver + ".0"
    text = VERSION_INFO.read_text(encoding="utf-8")
    text = re.sub(r"filevers=\(\d+, \d+, \d+, \d+\)", f"filevers=({ver.replace('.', ', ')}, 0)", text)
    text = re.sub(r"prodvers=\(\d+, \d+, \d+, \d+\)", f"prodvers=({ver.replace('.', ', ')}, 0)", text)
    text = re.sub(r"StringStruct\('FileVersion', '[^']*'\)", f"StringStruct('FileVersion', '{quad}')", text)
    text = re.sub(r"StringStruct\('ProductVersion', '[^']*'\)", f"StringStruct('ProductVersion', '{quad}')", text)
    VERSION_INFO.write_text(text, encoding="utf-8")


def write_installer(ver: str) -> None:
    """installer.iss 是 UTF-8 BOM + LF，写回时必须原样保留 BOM。

    丢了 BOM 的后果不是报错，而是中文全部变成乱码写进安装向导（Inno 按 ANSI 读）。
    """
    raw = INSTALLER.read_bytes()
    had_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    text = re.sub(r'#define AppVersion "[^"]*"', f'#define AppVersion "{ver}"', text)
    text = re.sub(r"^VersionInfoVersion=.*$", f"VersionInfoVersion={ver}.0", text, flags=re.MULTILINE)
    out = text.encode("utf-8")
    if had_bom:
        out = b"\xef\xbb\xbf" + out
    INSTALLER.write_bytes(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="同步升版本号")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--minor", action="store_true", help="大更新：MINOR +1，PATCH 归零")
    g.add_argument("--patch", action="store_true", help="小更新：PATCH +1")
    g.add_argument("--set", metavar="X.Y.Z", help="直接指定版本")
    args = ap.parse_args()

    major, minor, patch = read_current()
    old = f"{major}.{minor}.{patch}"
    if args.set:
        if not re.fullmatch(r"\d+\.\d+\.\d+", args.set):
            raise SystemExit("[bump] --set 需要 X.Y.Z 形式")
        new = args.set
    elif args.minor:
        new = f"{major}.{minor + 1}.0"
    else:
        new = f"{major}.{minor}.{patch + 1}"

    if new == old:
        # 即使版本号没变也照样写一遍三处文件：曾经手改过 app/__init__.py，
        # version_info.txt / installer.iss 还停在旧号，那才是真正要修的漂移。
        print(f"[bump] 版本未变（{old}），仍同步其余文件以消除漂移")
    else:
        print(f"[bump] {old} -> {new}")

    write_init(new)
    write_version_info(new)
    write_installer(new)
    print("[bump] 已同步 app/__init__.py · assets/version_info.txt · installer.iss")
    print("[bump] 下一步：build_exe.bat 然后 build_installer.bat")
    return 0


if __name__ == "__main__":
    sys.exit(main())
