"""窗口原生命中测试自检：标题栏必须是 HTCAPTION（原生拖动/Aero 贴边/下拉还原全靠它），
边缘必须能缩放，正文必须 HTCLIENT，标题栏按钮必须 HTCLIENT。跑法:
    python tools\test_window_hit.py
注意：会真的弹一下窗口（约 2 秒）。
"""
import ctypes
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
if app.platformName() == "offscreen":
    # 离屏平台没有真 HWND，SendMessageW(WM_NCHITTEST) 会永久挂住。
    # 这个自检必须开真窗口跑：python tools\test_window_hit.py
    print("跳过：需要真实窗口（当前 offscreen）")
    raise SystemExit(0)
import main

w = main.MainWindow()
w.resize(1280, 850)
w.show()
u = ctypes.windll.user32


class RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                ("r", ctypes.c_long), ("b", ctypes.c_long)]


def hit(hwnd, x, y):
    lp = (y << 16) | (x & 0xFFFF)
    return u.SendMessageW(hwnd, 0x0084, 0, ctypes.c_void_p(lp)) & 0xFFFF


def probe():
    hwnd = ctypes.c_void_p(int(w.winId()))
    r = RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    cx, cy = (r.l + r.r) // 2, (r.t + r.b) // 2
    got = {
        "title": hit(hwnd, cx, r.t + 14),
        "left": hit(hwnd, r.l + 2, cy),
        "right": hit(hwnd, r.r - 3, cy),
        "top": hit(hwnd, cx, r.t + 2),
        "bottom": hit(hwnd, cx, r.b - 3),
        "body": hit(hwnd, cx, r.b - 200),
    }
    want = {"title": 2, "left": 10, "right": 11, "top": 12, "bottom": 13, "body": 1}
    bad = {k: (got[k], want[k]) for k in want if got[k] != want[k]}
    print("命中测试:", got)
    assert not bad, f"命中结果不对（实得, 期望）: {bad}"
    assert w.isMaximized() is False
    u.ShowWindow(hwnd, 3)                      # SW_MAXIMIZE
    QTimer.singleShot(600, probe_max)


def probe_max():
    hwnd = ctypes.c_void_p(int(w.winId()))
    r = RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    cx = (r.l + r.r) // 2
    assert u.IsZoomed(hwnd), "窗口没最大化"
    assert (r.r - r.l, r.b - r.t) == (w.screen().availableGeometry().width(),
                                       w.screen().availableGeometry().height()), "最大化后没铺满工作区"
    assert hit(hwnd, cx, r.t + 20) == 2, "最大化后标题栏不可拖动（下拉无法还原）"
    print(f"最大化: {r.r - r.l}x{r.b - r.t} 铺满工作区，标题栏仍可拖动")
    w._quitting = True          # 绕过关闭询问托盘（否则 closeEvent 会 ignore 掉）
    w.close()
    app.quit()


QTimer.singleShot(800, probe)
app.exec()
