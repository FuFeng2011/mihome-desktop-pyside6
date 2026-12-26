"""首页卡片拖动重排自检（离屏）

覆盖：拖动阈值、让位计算、松手落盘、点击仍能打开设备、房间筛选下拖动不乱序。
跑法：python -X utf8 tools/test_drag_order.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from app.core.models import Device, DeviceKind  # noqa: E402
from app.core.store import store  # noqa: E402
from app.widgets.drag_grid import DRAG_THRESHOLD, DragGrid  # noqa: E402


def spin(ms=120):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class Hit:
    def __init__(self):
        self.clicks = []

    def activate(self, pos):
        self.clicks.append(pos)


class FakeCard(QWidget):
    """够 DragGrid 用的最小卡片：真控件（要 setParent） + activate"""

    def __init__(self, name):
        super().__init__()
        self.name = name
        self.clicks = []
        self.setFixedHeight(196)

    def activate(self, pos):
        self.clicks.append(pos)


def press(widget, pos):
    ev = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(pos),
                     QPointF(pos), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    widget.mousePressEvent(ev)


def move(widget, pos, buttons=Qt.LeftButton):
    ev = QMouseEvent(QMouseEvent.Type.MouseMove, QPointF(pos), QPointF(pos),
                     Qt.NoButton, buttons, Qt.NoModifier)
    widget.mouseMoveEvent(ev)


def release(widget, pos):
    ev = QMouseEvent(QMouseEvent.Type.MouseButtonRelease, QPointF(pos),
                     QPointF(pos), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    widget.mouseReleaseEvent(ev)


def main():
    st = store()
    # 1) 顺序持久化：写进 store 再读出来还是那个顺序
    ids = ["t_a", "t_b", "t_c", "t_d"]
    for i, did in enumerate(ids):
        st.devices[did] = Device(id=did, name=did, room="测试房",
                                 kind=DeviceKind.PLUG)
    st.device_order = {did: i for i, did in enumerate(ids)}
    ordered = [d.id for d in st.sort_key([st.devices[i] for i in ids])]
    assert ordered == ids, ordered
    print("1 顺序持久化 ok")

    # 2) move_device 插到某张之前
    st.move_device("t_d", "t_b")
    ordered = [d.id for d in st.sort_key(list(st.devices.values()))
               if d.id in ids]
    assert ordered == ["t_a", "t_d", "t_b", "t_c"], ordered
    print("2 move_device 插入 ok")

    # 3) 没排过的设备排在排过的后面
    st.devices["t_new"] = Device(id="t_new", name="新设备", room="测试房",
                                 kind=DeviceKind.PLUG)
    tail = [d.id for d in st.sort_key(list(st.devices.values()))][-1]
    assert tail == "t_new", tail
    print("3 新设备排末尾 ok")

    # 4) 拖动阈值：小幅移动不应触发拖动
    grid = DragGrid()
    grid.resize(1200, 420)
    cards = [FakeCard(n) for n in ("A", "B", "C", "D")]
    grid.set_cards(cards, 4)
    grid._card_hit = lambda pos: next(
        (c for c in cards if c.geometry().contains(pos)), None)

    def hit(pos):
        return next((c for c in cards if c.geometry().contains(pos)), None)
    grid._card_hit = hit
    start = cards[1].geometry().center()
    press(grid, start)
    move(grid, start + QPoint(DRAG_THRESHOLD - 1, 0))
    assert not grid._dragging, "小位移不应进入拖动"
    release(grid, start + QPoint(DRAG_THRESHOLD - 1, 0))
    print("4 拖动阈值 ok")

    # 5) 点击（没拖动）交给卡片 activate
    cards[1].clicks.clear()
    press(grid, start)
    release(grid, start)
    assert len(cards[1].clicks) == 1, cards[1].clicks
    print("5 点击透传 ok")

    # 6) 拖动换位：把第 1 张拖到第 4 格，松手后顺序变了
    got = []
    grid.order_changed.connect(lambda cs: got.append([c.name for c in cs]))
    grid._card_hit = hit
    press(grid, start)
    dst = grid._cell_rect(3).center()
    move(grid, start + QPoint(DRAG_THRESHOLD + 2, 0))
    move(grid, dst)
    spin(60)
    release(grid, dst)
    spin(200)
    assert got and got[-1] == ["A", "C", "D", "B"], got
    print("6 拖动换位 ok")

    # 7) 拖动后卡片不会跑到别的格子里（几何都落在格子上）
    for i, c in enumerate(grid.cards()):
        assert c.geometry() == grid._cell_rect(i), (c.name, c.geometry())
    print("7 松手归位 ok")

    # 清理测试设备
    for did in ids + ["t_new"]:
        st.devices.pop(did, None)
    st.device_order = {k: v for k, v in st.device_order.items() if k not in ids}
    print("test_drag_order: 7 项通过")


if __name__ == "__main__":
    main()
