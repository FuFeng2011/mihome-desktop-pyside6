# -*- coding: utf-8 -*-
"""打开设备页不许向云端下发任何控制指令。

2026-11-01 事故：冒烟测试里逐个打开 54 个设备页，结果云端日志出现
`control 顶灯[2.6]=2 -> ok`、`control 餐厅三位开关[30.2]=1 -> ok` ——
页面把云端读数同步回控件时，控件照常 emit 信号，被「用户操作 → 下发」的
处理函数接住，等于「看一眼设备页就把家里的灯重新下发一遍」。

两道防线，这个脚本各测一遍：
1. Store.set_prop / set_props 值没变就 return（挡住任何来源的同值回写）。
2. 控件的 set_value / set_index / set_checked 支持 notify=False（挡住同步本身）。
"""
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

import main  # noqa: E402
from app.core.models import Device, DeviceKind  # noqa: E402
from app.widgets.misc import SegmentedControl  # noqa: E402
from app.widgets.sliders import CircularDial, GlowSlider, LevelBar  # noqa: E402

ok = 0


def check(name, cond):
    global ok
    if not cond:
        raise AssertionError(name)
    ok += 1
    print(f"  ✓ {name}")


# ---------------------------------------------------------------- 1. Store 层
store = main.MainWindow.__new__(main.MainWindow)  # 只借类名，不构造窗口
from app.core.store import Store  # noqa: E402

s = Store()
sent = []
s.control_hook = lambda d, prop, value: sent.append((prop, value))

d = Device(id="t1", name="测试灯", room="客厅", kind=DeviceKind.LIGHT)
d.props.update(power=True, brightness=80, mode="a")
s.devices[d.id] = d

# 同值回写：一次都不许发
s.set_prop(d.id, "power", True)
s.set_prop(d.id, "brightness", 80)
s.set_props(d.id, power=True, brightness=80)
check("同值 set_prop / set_props 不下发", sent == [])

# 云端与控件类型不同但值相等（True vs 1、80 vs 80.0、"1" vs 1）
s.set_prop(d.id, "power", 1)
s.set_prop(d.id, "brightness", 80.0)
check("True vs 1、80 vs 80.0 也算没变", sent == [])

# 真改了才发，且只发改动的那几项
s.set_prop(d.id, "brightness", 40)
check("真改才下发", sent == [("brightness", 40)])

sent.clear()
s.set_props(d.id, power=True, brightness=41, mode="a")
check("set_props 只下发变化的键", sent == [("brightness", 41)])

# ---------------------------------------------------------------- 2. 控件层
seg = SegmentedControl(["一", "二", "三"], index=0)
hits = []
seg.valueChanged.connect(hits.append)
seg.set_index(2, animate=False, notify=False)
check("SegmentedControl notify=False 不发信号", hits == [] and seg._index == 2)
seg.set_index(1, animate=False)
check("SegmentedControl 默认仍会发信号", hits == [1])

sl = GlowSlider(0, 100, 10)
hits = []
sl.valueChanged.connect(hits.append)
sl.set_value(60, animate=False, notify=False)
check("GlowSlider notify=False 不发信号", hits == [])
sl.set_value(70, animate=False)
check("GlowSlider 默认仍会发信号", hits == [70.0])

dial = CircularDial(40, 100, 45)
hits = []
dial.valueChanged.connect(hits.append)
dial.set_value(80, animate=False, notify=False)
check("CircularDial notify=False 不发信号", hits == [])
dial.set_value(90, animate=False)
check("CircularDial 默认仍会发信号", hits == [90.0])

lv = LevelBar(levels=5, value=2)
hits = []
lv.valueChanged.connect(hits.append)
lv.set_value(4, animate=False, notify=False)
check("LevelBar notify=False 不发信号", hits == [])
lv.set_value(3, animate=False)
check("LevelBar 默认仍会发信号", hits == [3])

# ---------------------------------------------------------------- 3. 端到端
# 用真 Store + 真窗口，但 control_hook 换成假的，绝不碰云端
win = main.MainWindow()
win.store.control_hook = lambda d, prop, value: sent.append((d.id, prop, value))
win.store.devices.clear()
win.store.devices[d.id] = d
sent.clear()

win.home_page._open_device(d.id)
for _ in range(30):
    app.processEvents()
    time.sleep(0.01)
check("打开设备页不下发控制指令", sent == [])

win.stack.pop()
for _ in range(20):
    app.processEvents()
    time.sleep(0.01)

print(f"\nALL PASS ({ok} checks)")
