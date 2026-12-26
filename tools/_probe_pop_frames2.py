# -*- coding: utf-8 -*-
"""探针 v2：带真实规格缓存复现「返回时弹出的小东西」。

与 v1 的差别：
  1. MIHOME_DATA_DIR 指向真实数据目录（54 台真设备 + spec_cache.json）。
  2. MainWindow._init_cloud 打补丁：只建 CloudBridge、不 restore/start，
     绝不连网。SpecDevicePage._load_spec 走 spec_controls() →
     client.spec_for_model() → 命中本地 spec_cache.json → _build 真跑。
  3. pop 期间打印窗口左上区（x<640, y<340）所有可见控件 + 全窗口
     PowerCircle/Card 实例几何，不只 ROI。
  4. 每帧 grab 存 PNG，供 PIL 找圆形白浮层。
只用于定位，不参与打包。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["MIHOME_DATA_DIR"] = os.path.join(
    os.environ["USERPROFILE"], ".mihome_desktop")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer                        # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget        # noqa: E402

import main as M                                          # noqa: E402
from app.pages.device_base import open_device_page        # noqa: E402


def _fake_init_cloud(self):
    try:
        from app.cloud.bridge import CloudBridge
        self.bridge = CloudBridge(self)
        self.store.control_hook = None   # 绝不连真实设备
        # 关键：真实环境 restore 成功 → cloud_ok=True → 下层是 HomePage，
        # 不是 LoginRequiredPage。首页才有 appear 淡入/天气圆卡/chips。
        self.cloud_ok = True
        print(f"[probe] bridge ok / cloud_ok=True: {type(self.bridge).__name__}",
              flush=True)
    except Exception as exc:                              # noqa: BLE001
        print(f"[probe] bridge fail: {exc!r}", flush=True)
        self.bridge = None


M.MainWindow._init_cloud = _fake_init_cloud

OUT = os.path.join(os.environ.get("TEMP", "/tmp"), "mihome_pop3")
os.makedirs(OUT, exist_ok=True)

app = QApplication.instance() or QApplication(sys.argv)
win = M.MainWindow()
win.resize(1280, 850)
win.show()
print(f"[probe] devices={len(win.store.devices)} bridge={type(getattr(win, 'bridge', None)).__name__}",
      flush=True)

_frame = [0]


def dump_widgets(tag):
    n_all = 0
    effs = []
    for w in win.findChildren(QWidget):
        try:
            if w is win or not w.isVisible() or w.width() < 2 or w.height() < 2:
                continue
            n_all += 1
            pos = w.mapTo(win, w.rect().topLeft())
            x, y = pos.x(), pos.y()
            eff = w.graphicsEffect()
            if eff is not None:
                effs.append((type(w).__name__, x, y, w.width(), w.height(),
                             type(eff).__name__,
                             getattr(eff, "opacity", None)))
            if x >= 640 or y >= 340:
                continue
            print(f"  [{tag}] {type(w).__name__:<24} "
                  f"({x},{y} {w.width()}x{w.height()}) "
                  f"eff={'Y' if eff else '-'}", flush=True)
        except RuntimeError:
            continue
    print(f"[{tag}] visible={n_all} effects={len(effs)} "
          f"opaque_eff={effs[:12]}", flush=True)


def grab(tag):
    _frame[0] += 1
    path = os.path.join(OUT, f"f{_frame[0]:03d}_{tag}.png")
    win.grab().save(path)
    print(f"[grab] {path}", flush=True)


def tick():
    grab("t")
    dump_widgets("tick")


def step_open():
    print("== open device page d170 ==", flush=True)
    d = win.store.device("d170")
    print(f"[probe] d170 model={d.props.get('model')!r} name={d.name!r}",
          flush=True)
    open_device_page(win, "d170")
    QTimer.singleShot(1200, dump_open)


def dump_open():
    # 打开 1.2s：规格应已 _build 完，确认页内有哪些控件
    print("== after open (spec built?) ==", flush=True)
    dump_widgets("opened")
    page = win.stack.stack[-1] if win.stack.stack else None
    print(f"[probe] top page: {type(page).__name__}", flush=True)
    QTimer.singleShot(1000, step_back)


def step_back():
    print("== go_back ==", flush=True)
    dump_widgets("before_pop")
    win.go_back()
    for i in range(15):
        QTimer.singleShot(40 * (i + 1), tick)
    QTimer.singleShot(700, finish)


def finish():
    dump_widgets("after")
    grab("final")
    print("DONE", flush=True)
    app.quit()


QTimer.singleShot(800, step_open)
app.exec()
