# -*- coding: utf-8 -*-
"""后台同步不得抢用户当前 Tab

复现路径：停在「智能」或「我的」→ 云端 15 秒轮询发 sync_done →
以前 _land_on_home 只判 stack 为空，直接把页面拽回首页。
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

import main as app_main  # noqa: E402


class FakeSignal:
    def connect(self, *_a, **_k):
        pass

    def emit(self, *_a, **_k):
        pass


class FakeClient:
    user_id = ""
    service_token = ""
    ssecurity = ""


class FakeBridge:
    logged_in = True
    home_info = {}
    room_names = []
    sync_done = FakeSignal()
    logged_out = FakeSignal()
    sync_failed = FakeSignal()
    login_done = FakeSignal()
    retrying = FakeSignal()
    client = FakeClient()

    def start(self):
        pass

    def stop(self):
        pass

    def restore(self):
        return True


win = app_main.MainWindow()
win.bridge = FakeBridge()
win.cloud_ok = True
win.show()
app.processEvents()

idx_auto = win._root_index(1)
idx_profile = win._root_index(2)

for name, idx in (("智能", idx_auto), ("我的", idx_profile)):
    win.switch_tab(1 if name == "智能" else 2)
    app.processEvents()
    before = win.stack.current_root
    assert before == idx, f"{name} Tab 没切过去：{before} != {idx}"

    # 模拟 15 秒轮询回来的 sync_done
    for _ in range(3):
        win._on_sync_done(42)
        app.processEvents()
    after = win.stack.current_root
    assert after == idx, f"在「{name}」时后台同步把页面拽走了：{before} → {after}"
    print(f"ok 停在「{name}」时 sync_done 不抢 Tab")

# 但停在登录引导页时必须还能落到首页
win.cloud_ok = False
win.switch_tab(0)
app.processEvents()
assert win.stack.root_pages[win.stack.current_root] is win.login_page
win.cloud_ok = True
win._on_sync_done(42)
app.processEvents()
assert win.stack.root_pages[win.stack.current_root] is win.home_page, \
    "登录引导页没能落到首页"
print("ok 登录引导页仍会自动落到首页")

# 设备详情页里也不许被抢
win.switch_tab(0)
app.processEvents()
from app.pages.device_base import DevicePageBase  # noqa: E402,F401
dev = next(iter(win.store.devices.values()), None)
if dev is not None:
    win.home_page._open_device(dev.id)
    app.processEvents()
    if win.stack.stack:
        depth = len(win.stack.stack)
        win._on_sync_done(42)
        app.processEvents()
        assert len(win.stack.stack) == depth, "设备详情页被后台同步弹掉了"
        print("ok 设备详情页里 sync_done 不弹页")

print("\ntest_sync_no_hijack: 全部通过")
