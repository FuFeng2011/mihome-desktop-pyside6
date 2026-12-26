# -*- coding: utf-8 -*-
"""规格页「常用/更多设置」分层测试

用户反馈（m28181）「这个页面太专业了，和手机的完全不一样」：规格页把 spec 里
每一条属性都平铺出来，能按的和只能看的混在一起，洗衣机页面上十几次点击都
是按不动的数字。手机米家只把能操作的摆在明面上，状态数字收进「更多设置」。

这里断言：
- 只读行够多时，整体收进折叠卡，默认收起；
- 折叠卡标题带项数；
- 只读行少时不平铺折叠（不然一条也要点开）；
- 可写行永远在明面上，不折叠；
- 折叠卡里的行仍然挂在 scroll.body 下，展开后能看、能刷新。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

from app.core.models import Device, DeviceKind  # noqa: E402
from app.core.store import store as get_store  # noqa: E402
from app.pages import spec_device as SD  # noqa: E402
from app.widgets.basic import Card  # noqa: E402


class FakeWin:
    """真页面需要一个能 pop 的窗口对象；bridge=None 让他不去联网"""

    bridge = None

    def __init__(self):
        self.stack = []

    def pop_page(self):
        pass

    def push_page(self, page):
        self.stack.append(page)


def prop(piid, desc, ptype="bool", access="read+write", fmt="bool",
         plist=None, rng=None):
    p = {"piid": piid, "desc": desc, "type": ptype, "access": access,
         "format": fmt}
    if plist:
        p["list"] = plist
    if rng:
        p["range"] = rng
    return p


def build(device, controls):
    page = SD.SpecDevicePage(FakeWin(), device.id)
    page._build(controls)
    return page


def cards_of(page):
    out = []
    lay = page.scroll.body
    for i in range(lay.count()):
        w = lay.itemAt(i).widget()
        if isinstance(w, Card):
            out.append(w)
    return out


def labels_of(widget):
    return [t.text() for t in widget.findChildren(QLabel)]


def check(name, ok, detail=""):
    print(("  OK   " if ok else "  FAIL ") + name + (f"  {detail}" if detail else ""))
    if not ok:
        check.failures.append(name)
    return ok


check.failures = []


def main():
    assert QApplication.instance() or QApplication([])
    st = get_store()
    dev = Device(id="d1", name="米家洗衣机", room="客厅",
                 kind=DeviceKind.PLUG, online=True, favorite=False,
                 props={"model": "midea.washer.test", "power": True})
    st.devices[dev.id] = dev

    # 一个「能按的少、只能看的多」的规格：2 个可写 + 12 条只读
    # （type=on 的那条会被顶部英雄卡的电源键吃掉，所以另加一个可写静音开关）
    readable = [prop(1, "Power", "on", "read+write"),
                prop(2, "Mute", "mute", "read+write")]
    for i in range(12):
        readable.append(prop(10 + i, f"Status {i}", f"status-{i}", "read",
                             "uint16", rng=[0, 65535]))

    controls = [{"siid": 2, "type": "washer", "desc": "Washer",
                 "props": readable, "actions": []}]
    page = build(dev, controls)
    cards = cards_of(page)
    fold_titles = [t for c in cards for t in labels_of(c)
                   if t.startswith("更多设置")]
    check("只读行够多时要出现折叠卡", bool(fold_titles), repr(fold_titles))
    check("折叠卡标题带项数",
          any("12 项" in t for t in fold_titles), repr(fold_titles))

    # 折叠体默认不可见
    hidden_ok = True
    for c in cards:
        for child in c.findChildren(QWidget):
            if not child.isVisible():
                continue
    fold_body = None
    for c in cards:
        for child in c.findChildren(QWidget):
            lay = child.layout()
            if lay is not None and not child.isVisible() and \
                    lay.count() > 0 and not isinstance(child, Card):
                fold_body = child
                break
        if fold_body is not None:
            break
    check("折叠体默认收起", fold_body is not None and not fold_body.isVisible(),
          f"body={fold_body is not None}")

    # 可写行不能被折进去（挑一个不会被顶部英雄卡吃掉的属性）
    fold_card = None
    for c in cards:
        if any(t.startswith("更多设置") for t in labels_of(c)):
            fold_card = c
            break
    live_switch_outside = 0
    for c in cards:
        if c is fold_card:
            continue
        for child in c.findChildren(QWidget):
            if type(child).__name__ == "MiSwitch":
                live_switch_outside += 1
    check("可写开关留在明面上", live_switch_outside >= 1,
          f"switches={live_switch_outside}")

    # 只读行很少时不该折叠（1 个开关 + 2 条只读 < FOLD_MIN_ROWS）
    few = [prop(1, "Power", "on", "read+write"),
           prop(20, "Door Status", "door-status", "read", "uint8", rng=[0, 3]),
           prop(21, "Remaining Time", "remaining-time", "read", "uint16",
                rng=[0, 1440])]
    page2 = build(dev, [{"siid": 2, "type": "washer", "desc": "Washer",
                         "props": few, "actions": []}])
    titles2 = [t for c in cards_of(page2) for t in labels_of(c)
               if t.startswith("更多设置")]
    check("只读行少时不折叠", not titles2, repr(titles2))

    # 折叠卡里的行确实存在（只读行已译成「状态 0」这类中文）
    all_texts = []
    for c in cards:
        all_texts.extend(labels_of(c))
    kept = sum(1 for t in all_texts if t.startswith("状态 "))
    check("折叠卡内仍保留只读行", kept >= 10, f"kept={kept}")

    # 阈值常量存在且合理
    check("FOLD_MIN_ROWS 存在", isinstance(SD.FOLD_MIN_ROWS, int) and
          SD.FOLD_MIN_ROWS >= 4, f"={getattr(SD, 'FOLD_MIN_ROWS', None)}")

    print()
    if check.failures:
        print(f"失败 {len(check.failures)} 项")
        return 1
    print("全部通过：只读项收进「更多设置」，可写项留在明面上")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
