# -*- coding: utf-8 -*-
"""回归：ProfilePage 刷新不许被 device_updated 风暴拖垮

真机上 54 台设备同步时 device_updated 会连发几十次，
每次全量 _refresh_profile（含 QPixmap 读盘解码）会把主线程卡成幻灯片。
这里断言：①一串更新只触发一次刷新；②头像只解码一次。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

app = QApplication([])

from app.core.store import store          # noqa: E402
from app.pages.profile import MemberRow   # noqa: E402


def spin(ms: int):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


# 1) MemberRow：同一路径只解码一次
row = MemberRow()
row.show()
calls = {"n": 0}
_orig = row._cache.__class__


class CountingDict(dict):
    def __setitem__(self, k, v):
        calls["n"] += 1
        super().__setitem__(k, v)


row._cache = CountingDict()
members = [{"name": "A", "avatar_path": r"C:\Windows\Web\Screen\img100.jpg"},
           {"name": "B", "avatar_path": r"C:\Windows\Web\Screen\img101.png"}]
for _ in range(20):
    row.set_members(members)
assert calls["n"] <= 2, f"头像被重复解码 {calls['n']} 次"
print("1) MemberRow 头像缓存 ok")

# 2) ProfilePage：一串 device_updated 只刷新一次
import main                                       # noqa: E402

win = main.MainWindow()
win.resize(1280, 850)
win.show()
win.stack.switch_root(win._root_index(2))       # 切到「我的」页，页面必须可见
pp = win.profile_page
spin(150)
assert pp.isVisible(), "「我的」页没显示，测试前提不成立"

counts = {"n": 0}
_real = type(pp)._refresh_profile


def counting(self):
    counts["n"] += 1
    _real(self)


type(pp)._refresh_profile = counting
try:
    for i in range(40):
        store().device_updated.emit(f"dummy{i}")
    spin(400)
finally:
    type(pp)._refresh_profile = _real

assert 1 <= counts["n"] <= 2, f"40 次 device_updated 触发了 {counts['n']} 次刷新"
print(f"2) 防抖合并 ok（40 次更新 → {counts['n']} 次刷新）")

# 3) 页面不可见时不刷新，切回来补一次
win.stack.switch_root(win._root_index(0))
spin(150)
counts["n"] = 0
type(pp)._refresh_profile = counting
try:
    for i in range(20):
        store().device_updated.emit(f"x{i}")
    spin(300)
    assert counts["n"] == 0, f"不可见时仍刷新了 {counts['n']} 次"
    win.stack.switch_root(win._root_index(2))
    spin(300)
    assert counts["n"] >= 1, "切回「我的」页没有补刷新"
finally:
    type(pp)._refresh_profile = _real
print(f"3) 不可见只记脏 ok（切回补刷 {counts['n']} 次）")

print("test_profile_throttle: 3 项通过")
