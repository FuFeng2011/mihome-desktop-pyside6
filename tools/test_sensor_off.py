# -*- coding: utf-8 -*-
"""离屏验证传感器页：人在传感器不显示温湿度，只显示真实云端指标"""
import os, sys, json, time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtCore import QTimer

app = QApplication(sys.argv)

from app.core.store import store
from app.pages.device_base import open_device_page, device_page_class
from app.pages.device_pages import SensorPage
from app.cloud.bridge import CloudBridge

st = store()

# 1) 找到人在传感器与真实温湿度计
pres = temp = None
for d in st.devices.values():
    if d.props.get("model") == "linp.sensor_occupy.es2":
        pres = d
    if d.kind.value == "sensor" and "temperature" in d.props and d.props.get("model") != "linp.sensor_occupy.es2":
        temp = d

print("== devices ==")
for d in st.devices.values():
    if d.kind.value == "sensor":
        print(f"  {d.name!r} model={d.props.get('model')!r} "
              f"temp={d.props.get('temperature')} hum={d.props.get('humidity')} "
              f"batt={d.props.get('battery')} occ={d.props.get('2.1078')} lux={d.props.get('2.1005')}")

if pres is None:
    print("!! 人在传感器未找到（可能不在当前状态缓存）")
else:
    print(f"PRES: {pres.name} id={pres.id}")

# 2) _prune_sensor_env 裁剪验证
if pres is not None:
    br = CloudBridge()
    br._prune_sensor_env(pres)
    print("after prune:", {k: v for k, v in pres.props.items() if k in ("temperature", "humidity", "battery")})

# 3) 页面渲染（fake win：有 store、bridge=None 先看离线能力）
class FakeWin:
    def __init__(self):
        self.store = st
        self.bridge = None
        self._pages = []
    def push_page(self, p):
        self._pages.append(p)
    def pop_page(self):
        pass

def dump_labels(page):
    out = []
    for lbl in page.findChildren(QLabel):
        t = lbl.text().strip()
        if t:
            out.append(t)
    return out

def vis_titles(page):
    res = []
    for k, (tr, card, chart, kind) in getattr(page, "_sections", {}).items():
        res.append((k, kind, tr.isVisible() and card.isVisible(), card.isVisible()))
    return res

win = FakeWin()

if pres is not None:
    pg = SensorPage(win, pres.id)
    pg.resize(430, 900)
    pg.show()
    app.processEvents()
    print("== 人在传感器页(离线,无规格) ==")
    for t in dump_labels(pg):
        print("   ", t)

# 真实温湿度计页
if temp is not None:
    pg2 = SensorPage(win, temp.id)
    pg2.resize(430, 900)
    pg2.show()
    app.processEvents()
    print("== 温湿度计页(离线) ==")
    for t in dump_labels(pg2):
        print("   ", t)
else:
    print("!! 未找到真实温湿度计")

print("DONE")
