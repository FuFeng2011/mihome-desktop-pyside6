"""退出登录二次确认自检：点取消不登出，点确认才登出"""
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

import main  # noqa: E402
from app.widgets.basic import BottomSheet, PressButton  # noqa: E402

win = main.MainWindow()
win.resize(1280, 850)
win.show()
for _ in range(20):
    app.processEvents()
    time.sleep(0.02)

# 伪造已登录态：只测 UI 分支，不动真实会话文件
win.bridge.client.service_token = "fake-token"
win.bridge.client.ssecurity = "fake-ssecurity"
calls = []
win.bridge.logout = lambda: calls.append("logout")


def sheets():
    return [s for s in win.findChildren(BottomSheet) if s.isVisible()]


def click(text):
    btns = list(sheets()[0].findChildren(PressButton))
    [b for b in btns if b._text == text][0].clicked.emit()
    for _ in range(30):
        app.processEvents()
        time.sleep(0.03)


# 1. 点「退出登录」先弹确认面板，不立即登出
win.profile_page._logout()
for _ in range(40):
    app.processEvents()
    time.sleep(0.03)
assert len(sheets()) == 1, "确认面板没有弹出"
assert calls == [], "点按钮就直接登出了，没有确认"
labels = [b._text for b in sheets()[0].findChildren(PressButton)]
assert labels == ["取消", "退出登录"], labels
print("[1] 确认面板弹出，未直接登出 ok")

# 2. 取消 → 面板关闭，仍然登录
click("取消")
assert calls == [], "取消后仍然登出了"
assert not sheets(), "取消后面板没关"
print("[2] 取消不登出 ok")

# 3. 确认 → 面板关闭并真的登出
win.profile_page._logout()
for _ in range(40):
    app.processEvents()
    time.sleep(0.03)
click("退出登录")
assert calls == ["logout"], calls
assert not sheets(), "确认后面板没关"
print("[3] 确认才登出 ok")

# 4. 未登录时不该弹确认面板
win.bridge.client.service_token = ""
win.bridge.client.ssecurity = ""
win.profile_page._logout()
for _ in range(30):
    app.processEvents()
    time.sleep(0.03)
assert not sheets(), "未登录时不该弹确认面板"
print("[4] 未登录不弹面板 ok")

print("all 4 logout-confirm checks passed")
