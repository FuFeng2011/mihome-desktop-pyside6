"""开机自启：写 HKCU 的 Run 键（不需要管理员权限，也不需要建快捷方式）"""

from __future__ import annotations

import sys
from pathlib import Path

try:
    import winreg
except ImportError:                                     # 非 Windows 环境
    winreg = None

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "米家桌面版"
FLAG = "--autostart"


def command() -> str:
    """开机时执行的命令行：带 --autostart，启动后直接进托盘不弹窗"""
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable)}" {FLAG}'
    # 开发态优先用打包版：从源码开的自启会让机器上同时跑两份代码，
    # 用户改了哪份、生效的是哪份就说不清了。
    root = Path(__file__).resolve().parent.parent
    for exe in (root / "米家桌面版.exe", root / "dist" / "米家桌面版.exe"):
        if exe.exists():
            return f'"{exe}" {FLAG}'
    # 没有打包版才退回 pythonw，否则开机时先弹一个黑框
    py = Path(sys.executable).with_name("pythonw.exe")
    script = root / "main.py"
    return f'"{py}" "{script}" {FLAG}'


def _target(value: str) -> str:
    """从 Run 键的值里取出可执行文件路径（值形如 `"C:\\x\\a.exe" --autostart`）。"""
    v = (value or "").strip()
    if v.startswith('"'):
        end = v.find('"', 1)
        return v[1:end] if end > 0 else v.strip('"')
    return v.split(" ")[0]


def enabled() -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, VALUE)
    except OSError:
        return False
    if not value:
        return False
    # 键在、但指向的文件已经不在了（换目录、换成安装版）也算没开：
    # 否则设置页会显示「已开启」，而开机其实什么都没发生。
    target = _target(str(value))
    return not target or Path(target).exists()


def set_enabled(on: bool) -> bool:
    """成功返回 True；写不进去（组策略/权限）返回 False"""
    if winreg is None:
        return False
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if on:
                winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, command())
            else:
                try:
                    winreg.DeleteValue(key, VALUE)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
