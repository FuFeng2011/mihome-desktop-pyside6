# -*- coding: utf-8 -*-
"""房间标签拖动排序自检

场景 / 全屋 两个标签固定，后面的房间标签能按住拖到别处，松手后写进 store.room_order。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

app = QApplication([])

from app.core.store import store                     # noqa: E402
from app.pages.home import TAB_ALL, TAB_SCENE, RoomTabStrip  # noqa: E402


def press(w, x):
    e = QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(x, 20),
                    Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    w.mousePressEvent(e)


def move(w, x):
    e = QMouseEvent(QMouseEvent.MouseMove, QPointF(x, 20),
                    Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
    w.mouseMoveEvent(e)


def release(w, x):
    e = QMouseEvent(QMouseEvent.MouseButtonRelease, QPointF(x, 20),
                    Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    w.mouseReleaseEvent(e)


def center(w, i):
    return w._slot_rects()[i].center().x()


def check_store():
    st = store()
    st.devices.clear()
    st.room_order = {}
    # 造 3 个房间，顺序由插入顺序决定：客厅 → 主卧 → 北卧
    from app.core.models import Device, DeviceKind
    for i, room in enumerate(["客厅", "主卧", "北卧"]):
        st.devices[f"x{i}"] = Device(id=f"x{i}", name=f"设备{i}", room=room,
                                     kind=DeviceKind.LIGHT)
    assert st.rooms_with_devices() == ["客厅", "主卧", "北卧"], st.rooms_with_devices()

    # 把「北卧」拖到最前
    st.move_room("北卧", "客厅")
    assert st.rooms_with_devices() == ["北卧", "客厅", "主卧"], st.rooms_with_devices()

    # 拖到末尾
    st.move_room("北卧", None)
    assert st.rooms_with_devices() == ["客厅", "主卧", "北卧"], st.rooms_with_devices()

    # 落盘后能读回来
    st.save()
    st.room_order = {}
    st._load()
    assert st.rooms_with_devices() == ["客厅", "主卧", "北卧"], st.rooms_with_devices()
    print("  1) store 房间排序 + 持久化 OK")
    return st


def check_strip(st):
    w = RoomTabStrip([TAB_SCENE, TAB_ALL] + st.rooms_with_devices())
    w.resize(800, 48)
    w.show()
    app.processEvents()
    assert w._items[0] == TAB_SCENE and w._items[1] == TAB_ALL

    got = []
    w.reordered.connect(lambda rooms: got.append(list(rooms)))

    # 把第 4 个标签（北卧）拖到第 3 个槽位（客厅前面）
    x_from = center(w, 4)
    x_to = center(w, 2) - 5
    press(w, x_from)
    move(w, x_from + 20)        # 先超过阈值
    move(w, x_to)
    release(w, x_to)
    assert got, "拖动后没有发出 reordered 信号"
    assert got[-1] == ["北卧", "客厅", "主卧"], got[-1]
    assert w._items == [TAB_SCENE, TAB_ALL, "北卧", "客厅", "主卧"], w._items
    print("  2) 拖动换位 + reordered 信号 OK")

    # 前两个固定标签拖不动
    press(w, center(w, 0))
    move(w, center(w, 3))
    release(w, center(w, 3))
    assert w._items[:2] == [TAB_SCENE, TAB_ALL], w._items
    assert len(got) == 1, "固定标签不该发出 reordered"
    print("  3) 场景/全屋 不可拖动 OK")

    # 没超过阈值的移动仍算点击
    w2 = RoomTabStrip([TAB_SCENE, TAB_ALL, "客厅", "主卧"])
    w2.resize(800, 48)
    w2.show()
    app.processEvents()
    picked = []
    w2.roomChanged.connect(picked.append)
    press(w2, center(w2, 3))
    move(w2, center(w2, 3) + 2)      # 2px < DRAG_SLOP
    release(w2, center(w2, 3) + 2)
    assert picked == ["主卧"], picked
    assert w2._items[2:] == ["客厅", "主卧"], w2._items
    print("  4) 小位移仍按点击处理 OK")

    # 刷新时内容没变不该重置（否则拖动中途被打断）
    w3 = RoomTabStrip([TAB_SCENE, TAB_ALL, "客厅"])
    w3._index = 2
    w3.set_items([TAB_SCENE, TAB_ALL, "客厅"])
    assert w3._index == 2
    print("  5) set_items 内容相同不重置 OK")


def check_home(st):
    """首页接上信号后，拖动真的写进 store"""
    from app.pages.home import HomePage

    class FakeWin:
        bridge = None

        def __init__(self):
            self.store = st

        def pop_page(self, *a):
            pass

        def push_page(self, *a):
            pass

        def toast(self, *a):
            pass

    page = HomePage(FakeWin())
    page.resize(1180, 800)
    page.show()
    app.processEvents()
    page.refresh()
    app.processEvents()

    st.room_order = {}
    page.tabs.reordered.emit(["主卧", "北卧", "客厅"])
    assert st.rooms_with_devices() == ["主卧", "北卧", "客厅"], st.rooms_with_devices()
    print("  6) 首页 reordered → store 落盘 OK")


def main():
    st = check_store()
    check_strip(st)
    check_home(st)
    print("全部通过")


if __name__ == "__main__":
    main()
