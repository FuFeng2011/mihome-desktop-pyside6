"""列数一致性：同一窗口宽度下切换房间标签，列数必须一样

跑法：python -X utf8 tools/test_columns.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app.core.models import Device, DeviceKind  # noqa: E402
from app.pages.home import HomePage  # noqa: E402


class FakeWin:
    bridge = None
    cloud_ok = True

    def push_device(self, did):
        pass

    def push_page(self, page):
        pass


def spin(ms=250):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def main():
    page = HomePage(FakeWin())
    page.resize(1280, 850)
    page.show()
    spin()

    # 自己造设备，不依赖本机 state.json（离屏跑时 store 走临时目录，本来就是空的）
    st = page.store
    for room, n in (("主卧", 14), ("客厅", 5), ("餐厅", 4)):
        for i in range(n):
            did = f"c_{room}_{i}"
            st.devices[did] = Device(id=did, name=f"{room}设备{i}",
                                     room=room, kind=DeviceKind.PLUG)
    st.devices_changed.emit()
    spin(200)

    rooms = ["全部"] + page.store.rooms_with_devices()
    seen = {}
    for room in rooms:
        page._on_room(room)
        spin(200)
        cols = page._columns()
        seen[room] = cols
        n = len(page.grid.cards())
        if n:
            # 每张卡都不能比最小宽度窄（否则会被挤变形）
            wide = min(c.geometry().width() for c in page.grid.cards())
            assert wide >= page.grid.min_card_width, (room, cols, wide)
            # 卡片行宽不能超出网格，否则出横向滚动条
            right = max(c.geometry().right() for c in page.grid.cards())
            assert right <= page.grid.width_for_cards() + 1, (room, right)

    print("列数", seen)
    # 同一窗口宽度：4 台的房间和 14 台的房间列数必须相同
    assert len(set(seen.values())) == 1, f"列数不一致 {seen}"
    assert seen["全部"] == 4, f"1280 宽应为 4 列，实际 {seen['全部']}"

    # 缩放窗口后卡片不能消失（set_cards 曾把正在用的卡片 deleteLater 掉）
    page._on_room("餐厅")
    spin(200)
    before = len(page.grid.cards())
    for w, h in ((2400, 1300), (1040, 760), (1600, 900)):
        page.resize(w, h)
        spin(220)
        cards = page.grid.cards()
        assert len(cards) == before, f"{w}x{h} 后卡片数 {len(cards)} != {before}"
        # 触一下几何，被删掉的控件在这里会抛 RuntimeError
        assert cards[0].geometry().width() >= page.grid.min_card_width or page._columns() >= 6
    print("test_columns: 5 项通过")


if __name__ == "__main__":
    main()
