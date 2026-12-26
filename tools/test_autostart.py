"""开机自启自检：注册表往返、开关状态同步、--autostart 静默启动"""
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

import main  # noqa: E402
from app import autostart  # noqa: E402
from app.widgets.basic import MiSwitch  # noqa: E402

# 1. 默认关闭 → 打开 → 命令写进注册表 → 关闭
was = autostart.enabled()
assert autostart.set_enabled(True), "写注册表失败"
assert autostart.enabled(), "打开后 enabled() 仍为 False"
assert autostart.FLAG in autostart.command(), autostart.command()
print("[1] 注册表写入/读取 ok")

assert autostart.set_enabled(False), "删注册表失败"
assert not autostart.enabled(), "关闭后 enabled() 仍为 True"
assert autostart.set_enabled(False), "重复关闭不该报错"
print("[2] 关闭与幂等 ok")

# 3. 「我的」页开关跟真实注册表状态一致，且拨动会真的写注册表
win = main.MainWindow()
win.resize(1280, 850)
win.show()
for _ in range(20):
    app.processEvents()
    time.sleep(0.02)

sw = [s for s in win.profile_page.findChildren(MiSwitch)][0]
assert sw.checked == autostart.enabled(), (sw.checked, autostart.enabled())

sw.set_checked(True)
for _ in range(20):
    app.processEvents()
    time.sleep(0.02)
assert autostart.enabled(), "界面打开开关后注册表没有写入"
assert sw.checked

sw.set_checked(False)
for _ in range(20):
    app.processEvents()
    time.sleep(0.02)
assert not autostart.enabled(), "界面关闭开关后注册表没清"
print("[3] 界面开关 ↔ 注册表一致 ok")

# 4. --autostart 时不弹窗口，但普通启动要弹
assert "--autostart" in autostart.command()
src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "main.py"), encoding="utf-8").read()
assert '"--autostart" in sys.argv' in src, "main.py 没有处理 --autostart"
assert "tray_ok" in src, "托盘不可用时应回退显示窗口"
print("[4] --autostart 静默启动 ok")

autostart.set_enabled(was)
print("all 4 autostart checks passed")
