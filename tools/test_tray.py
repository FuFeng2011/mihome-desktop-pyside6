"""托盘/关闭行为自检（离屏）"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QSettings, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)

from app import tray as tray_mod  # noqa: E402


def spin(ms=120):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def main():
    s = QSettings(tray_mod.ORG, tray_mod.APP)
    s.clear()
    s.sync()

    # 1) 默认动作是任务栏，不是托盘（托盘会被 Win11 折叠）
    assert tray_mod.remembered_action() == "tray", tray_mod.remembered_action()
    print("1 默认后台运行 ok")

    # 2) 询问面板两个选项齐全，不再有「最小化到任务栏」
    sheet = tray_mod.CloseChoiceSheet()
    from app.widgets.basic import PressButton
    btns = [b for b in sheet.findChildren(PressButton)]
    labels = [b._text for b in btns]
    for need in ("后台运行", "退出"):
        assert need in labels, f"缺少「{need}」，实际 {labels}"
    assert "最小化到任务栏" not in labels, "任务栏最小化是系统 − 按钮的事，不该出现在这里"
    print("2 两个选项 ok")

    # 3) 选「后台运行」写进设置并发信号
    got = []
    sheet.choice_made.connect(got.append)
    tray_b = next(b for b in btns if b._text == "后台运行")
    tray_b.clicked.emit()
    spin(60)
    assert got == ["tray"], got
    assert s.value(tray_mod.CLOSE_ACTION) == "tray"
    print("3 选后台运行 ok")

    # 4) 选过就记住（不再需要额外勾「以后不再询问」）
    sheet2 = tray_mod.CloseChoiceSheet()
    quit_b = next(b for b in sheet2.findChildren(PressButton) if b._text == "退出")
    quit_b.clicked.emit()
    spin(60)
    assert not tray_mod.should_ask(), "选过之后应不再询问"
    assert s.value(tray_mod.CLOSE_ACTION) == "quit"
    print("4 记住选择 ok")

    # 5) apply_action 只剩隐藏与退出两个分支
    class W:
        def __init__(self):
            self.hidden = False

        def hide(self):
            self.hidden = True

        def showMinimized(self):
            raise AssertionError("不该再有任务栏最小化分支")

    w = W()
    tray_mod.apply_action(w, "tray")
    assert w.hidden
    print("5 分派 ok")

    # 6) 托盘菜单齐全：显示主界面 | 房间… | 立即同步 | 设置 | 退出
    class W2:
        def windowIcon(self):
            from PySide6.QtGui import QIcon
            return QIcon()

    ti = tray_mod.TrayIcon(W2())
    items = [a.text() for a in ti.contextMenu().actions() if a.text()]
    for need in ("显示主界面", "立即同步", "设置", "退出"):
        assert need in items, f"菜单缺少「{need}」，实际 {items}"
    for gone in ("开机自启", "提示和技巧", "房间"):
        assert gone not in items, f"「{gone}」应已移除，实际 {items}"
    print("6 托盘菜单 ok")

    # 7) 房间直接平铺（不是子菜单）：有 store 时逐房间列出并回传名字
    ti._fill(ti.contextMenu())
    empty = [a for a in ti.contextMenu().actions() if a.text()]
    assert "暂无设备" in [a.text() for a in empty], \
        f"无设备时应是禁用的占位项，实际 {[a.text() for a in empty]}"

    class Store:
        def rooms_with_devices(self):
            return ["客厅", "主卧"]

        def devices_by_room(self, room):
            return []

    class W3:
        store = Store()

        def windowIcon(self):
            from PySide6.QtGui import QIcon
            return QIcon()

    ti3 = tray_mod.TrayIcon(W3())
    menu3 = ti3.contextMenu()
    ti3._fill(menu3)
    labels = [a.text() or "---" for a in menu3.actions()]
    assert labels == ["显示主界面", "---", "客厅", "主卧", "---",
                      "立即同步", "---", "设置", "---", "退出"], labels
    got_room = []
    ti3.room_requested.connect(got_room.append)
    sub3 = next(a.menu() for a in menu3.actions() if a.text() == "主卧")
    next(a for a in sub3.actions() if a.text() == "查看主卧").trigger()
    spin(40)
    assert got_room == ["主卧"], got_room
    print("7 房间平铺 ok")

    # 8) 每个房间下挂二级菜单，里面是可控设备，开/关勾选态不同
    from app.core.models import Device, DeviceKind

    class Store4:
        _devs = [
            Device(id="a", name="主灯", room="主卧", kind=DeviceKind.LIGHT,
                   props={"power": True}),
            Device(id="b", name="风扇", room="主卧", kind=DeviceKind.FAN,
                   props={"power": False}),
            Device(id="c", name="温湿度", room="主卧", kind=DeviceKind.SENSOR,
                   props={"temperature": 24}),
            Device(id="d", name="门锁", room="主卧", kind=DeviceKind.LOCK,
                   online=False),
        ]

        def rooms_with_devices(self):
            return ["主卧", "客厅"]

        def devices_by_room(self, room):
            return list(self._devs) if room == "主卧" else []

        def sort_key(self, ds):
            return list(ds)

        def device(self, did):
            return next((d for d in self._devs if d.id == did), None)

        def toggle_power(self, did):
            d = self.device(did)
            d.props["power"] = not d.props.get("power")
            return d.props["power"]

    class W4:
        store = Store4()

        def windowIcon(self):
            from PySide6.QtGui import QIcon
            return QIcon()

    ti4 = tray_mod.TrayIcon(W4())
    menu4 = ti4.contextMenu()
    ti4._fill(menu4)
    rooms = [a.menu() for a in menu4.actions() if a.menu()]
    assert len(rooms) == 2, "每个房间都应有子菜单"
    sub = next(a.menu() for a in menu4.actions() if a.text() == "主卧")
    acts = [a.text() for a in sub.actions() if a.text()]
    assert acts == ["查看主卧", "主灯", "风扇"], \
        f"只列可控设备，实际 {acts}"
    on_act = next(a for a in sub.actions() if a.text() == "主灯")
    off_act = next(a for a in sub.actions() if a.text() == "风扇")
    assert on_act.isChecked() and not off_act.isChecked(), "开/关勾选态应不同"
    assert on_act.isCheckable() and off_act.isCheckable()
    off_act.trigger()
    spin(40)
    assert W4.store.device("b").props["power"] is True, "点击应开启设备"
    print("8 房间二级菜单 ok")

    # 9) 会话过期：本地缓存里还有设备，但没 token 能下发 → 菜单明说未登录，
    #    不许拿缓存冒充在线设备（主窗这时显示的是登录引导页）
    class Bridge:
        logged_in = False

    class W5:
        store = Store4()
        bridge = Bridge()

        def windowIcon(self):
            from PySide6.QtGui import QIcon
            return QIcon()

    ti5 = tray_mod.TrayIcon(W5())
    menu5 = ti5.contextMenu()
    ti5._fill(menu5)
    texts = [a.text() for a in menu5.actions() if a.text()]
    assert "未登录" in texts, texts
    assert "主卧" not in texts and "客厅" not in texts, f"未登录时不该列房间：{texts}"
    assert "暂无设备" not in texts, "未登录与「暂无设备」是两种状态，别混"
    print("9 未登录不列缓存房间 ok")

    s.clear()
    s.sync()
    print("test_tray: 9 项通过")


if __name__ == "__main__":
    main()
