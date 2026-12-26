"""打包后自检：确认 exe 里没有混进用户的真实数据。

PyInstaller 打成单文件后，datas 与依赖全都塞进 CArchive。这里直接把归档目录读出来，
按路径规则检查——用户数据（登录态、设备缓存、头像、Agent 快照）一旦被顺手打进去，
分发出去就是别人的账号。

用法：
    python tools/check_bundle_data.py [exe 路径，默认根目录的 米家桌面版.exe]
退出码 0 = 干净，1 = 有问题（构建脚本据此中断）。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXE = ROOT / "米家桌面版.exe"

# 用户数据文件名：绝不该出现在包内
FORBIDDEN_NAMES = {
    "state.json",
    "cookies.json",
    "spec_cache.json",
    "avatar.jpg",
    "agent_snapshot.json",
    "cloud.log",
    "app_error.log",
    "winwatch.log",
}
# 用户数据目录名（含 Agent 的文件桥）
FORBIDDEN_PARTS = {".mihome_desktop", "agent_commands", "agent_results"}
# 只该待在开发目录、不该进包的东西
DEV_ONLY_TOP = {"tools", "shots", "build", "dist"}


def top_of(name: str) -> str:
    return name.replace("\\", "/").split("/", 1)[0]


def main() -> int:
    exe = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_EXE
    if not exe.is_absolute():
        exe = ROOT / exe
    if not exe.exists():
        print(f"[bundle] 找不到 {exe}，先跑 build_exe.bat")
        return 1

    try:
        from PyInstaller.archive.readers import CArchiveReader
    except ImportError as exc:                     # 没装 PyInstaller 时不该谎报干净
        print(f"[bundle] 无法导入 PyInstaller 归档读取器：{exc}")
        return 1

    reader = CArchiveReader(str(exe))
    toc = getattr(reader, "toc", None) or {}
    names = list(toc.keys())
    if not names:
        print("[bundle] 归档目录为空，PyInstaller 版本可能变了，自检未生效")
        return 1

    problems: list[str] = []
    for name in names:
        low = name.replace("\\", "/")
        base = low.rsplit("/", 1)[-1].lower()
        parts = {p.lower() for p in low.split("/")}
        if base in FORBIDDEN_NAMES or parts & FORBIDDEN_PARTS:
            problems.append(f"用户数据：{name}")
        elif top_of(name) in DEV_ONLY_TOP:
            problems.append(f"开发目录：{name}")

    print(f"[bundle] {exe.name}：{len(names)} 个归档条目，{exe.stat().st_size / 1048576:.0f} MB")
    if problems:
        print(f"[bundle] 发现 {len(problems)} 个不该进包的条目：")
        for line in problems[:20]:
            print(f"        {line}")
        print("[bundle] 打包内容不干净，停止构建。")
        return 1
    print("[bundle] 未发现用户数据 / 开发目录，打包干净")
    return 0


if __name__ == "__main__":
    sys.exit(main())
