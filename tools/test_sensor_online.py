# -*- coding: utf-8 -*-
"""在线验证：bridge + 规格 + 云端历史 → 人在传感器页 / 真实温湿度计页"""
import os, sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtCore import QEventLoop, QTimer

app = QApplication(sys.argv)

from app.core.store import store
from app.pages.device_pages import SensorPage
from app.cloud.bridge import CloudBridge

st = store()

pres = None
temp = None
for d in st.devices.values():
    if d.props.get("model") == "linp.sensor_occupy.es2":
        pres = d
    if d.props.get("model") == "lumi.sensor_ht.v1":
        temp = d
print("pres:", pres.name if pres else None, "| temp:", temp.name if temp else None)

br = CloudBridge()
print("restore session:", br.restore())

class FakeWin:
    def __init__(self):
        self.store = st
        self.bridge = br
    def push_page(self, p): pass
    def pop_page(self): pass

win = FakeWin()
pages = []
if pres:
    pages.append(("presence", SensorPage(win, pres.id)))
if temp:
    pages.append(("temp", SensorPage(win, temp.id)))

for name, p in pages:
    p.resize(430, 900)
    p.show()
app.processEvents()

# 等待云端历史/属性回传（最长 30s）
loop = QEventLoop()
QTimer.singleShot(30000, loop.quit)
loop.exec()

def dump(p):
    labels = [l.text().strip() for l in p.findChildren(QLabel) if l.text().strip()]
    print("  labels:", labels)
    for k, (tr, card, chart, kind) in p._sections.items():
        cloud = p._cloud_hist.get(k)
        n = len(cloud[1]) if cloud else 0
        print(f"  section {k!r} kind={kind} visible={card.isVisible()} cloud_pts={n}"
              f" sample={cloud[1][:3] if cloud else None}")

for name, p in pages:
    print(f"== {name} ==")
    print("  props:", {k: v for k, v in p.device.props.items()
                      if k in ("temperature", "humidity", "battery", "2.1078", "2.1005", "4.1003")})
    dump(p)
print("DONE")
