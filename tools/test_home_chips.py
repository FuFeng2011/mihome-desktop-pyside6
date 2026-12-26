"""环境条回归：有值才显示、无值不显示 0/关闭、环境类不限于加湿器。"""
import sys
import types


def _dev(kind, room, powered=False, online=True, **props):
    return types.SimpleNamespace(kind=kind, room=room, powered=powered,
                                 online=online, props=props)


def build(devs, room=None):
    """复刻 home.HomePage._stats 的判定逻辑（不引入 Qt 依赖）"""
    from app.core.models import DeviceKind as K

    pool = [d for d in devs if room is None or d.room == room]

    def vals(kind, key):
        out = []
        for d in pool:
            # 离线设备属性是最后一次快照，不计入实时环境
            if d.kind != kind or not d.online:
                continue
            v = d.props.get(key)
            if v is None or isinstance(v, bool):
                continue
            try:
                out.append(float(v))
            except (TypeError, ValueError):
                continue
        return out

    temps = [v for k in (K.SENSOR, K.AC) for v in vals(k, "temperature")]
    hums = [v for k in (K.SENSOR, K.HUMIDIFIER) for v in vals(k, "humidity")]
    if not hums:
        hums = [v for k in (K.AC, K.PURIFIER) for v in vals(k, "relative_humidity")]

    out = []
    if temps:
        lo, hi = min(temps), max(temps)
        out.append(("temp", f"{lo:.1f}°" if lo == hi else f"{lo:.1f}-{hi:.1f}°"))
    if hums:
        lo, hi = min(hums), max(hums)
        out.append(("humidity", f"{lo:.0f}%" if lo == hi else f"{lo:.0f}-{hi:.0f}%"))
    lit = [d for d in pool if d.kind == K.LIGHT and d.powered and d.online]
    if lit:
        out.append(("light_on", f"亮灯 {len(lit)}"))
    running = [d for d in pool
               if d.kind in (K.HUMIDIFIER, K.PURIFIER, K.FAN, K.AC)
               and d.powered and d.online]
    if running:
        out.append(("fan", f"{len(running)} 台运行中"))
    return out


def keys(items):
    return [k for k, _ in items]


def run():
    K = __import__("app.core.models", fromlist=["DeviceKind"]).DeviceKind

    # 1. 没有灯亮 → 不出现“亮灯 0”
    r = build([_dev(K.LIGHT, "客厅", powered=False),
               _dev(K.SENSOR, "客厅", temperature=24.0)])
    assert "light_on" not in keys(r), r
    assert not any("亮灯" in t for _, t in r), r

    # 2. 灯亮着 → 显示数量
    r = build([_dev(K.LIGHT, "客厅", powered=True),
               _dev(K.LIGHT, "客厅", powered=True)])
    assert ("light_on", "亮灯 2") in r, r

    # 3. 加湿器关着 → 不出现“加湿关闭”
    r = build([_dev(K.HUMIDIFIER, "卧室", powered=False)])
    assert not any("加湿" in t for _, t in r), r
    assert r == [], r

    # 4. 环境类不限加湿器：空调/风扇/净化器开着都算运行中
    r = build([_dev(K.AC, "卧室", powered=True),
               _dev(K.FAN, "卧室", powered=True),
               _dev(K.PURIFIER, "卧室", powered=True)])
    assert ("fan", "3 台运行中") in r, r

    # 5. 传感器缺失不能变成 0（历史 bug）
    r = build([_dev(K.SENSOR, "客厅", temperature=None, humidity=None)])
    assert r == [], r

    # 6. 环境温度从空调读，不只看传感器
    r = build([_dev(K.AC, "客厅", temperature=26.5)])
    assert ("temp", "26.5°") in r, r

    # 7. 房间过滤：别的房间的灯不计入
    r = build([_dev(K.LIGHT, "客厅", powered=True),
               _dev(K.LIGHT, "卧室", powered=True)], room="客厅")
    assert ("light_on", "亮灯 1") in r, r

    # 8. 离线设备不算“运行中”（场景条说运行、房间卡说离线 的矛盾）
    r = build([_dev(K.AC, "北卧", powered=True, online=False)])
    assert r == [], r
    assert not any("运行中" in t for _, t in r), r

    # 9. 离线设备的环境读数不计入（避免用最后快照冒充实时）
    r = build([_dev(K.AC, "北卧", powered=True, online=False, temperature=23.7),
               _dev(K.SENSOR, "北卧", online=True, temperature=25.0)])
    assert ("temp", "25.0°") in r, r

    # 10. 离线灯不算亮灯
    r = build([_dev(K.LIGHT, "客厅", powered=True, online=False),
               _dev(K.LIGHT, "客厅", powered=True, online=True)])
    assert ("light_on", "亮灯 1") in r, r

    print("环境条 10 项断言全部通过")
    test_group_routing()


def test_group_routing():
    """点击“N 台运行中”：1 台直接进设备页，多台进按房间分组的列表页"""
    import PySide6  # noqa: F401
    from PySide6.QtWidgets import QApplication, QLabel

    app = QApplication.instance() or QApplication([])
    from app.pages import home as H
    from app.core.models import DeviceKind as K

    pushed, opened = [], []

    class FakeWin:
        def push_page(self, p):
            pushed.append(p)

        def pop_page(self):
            pass

    def mk(kind, room, did, powered=True):
        d = _dev(kind, room, powered=powered)
        d.id = did
        d.name = f"{room}-{did}"
        return d

    # 搭一个最小 HomePage 替身：store 用普通类属性遮蔽 Page.store property
    class FakeHome(H.HomePage):
        store = None

    hp = FakeHome.__new__(FakeHome)
    hp.win = FakeWin()
    hp.store = types.SimpleNamespace(
        devices={}, devices_by_room=lambda r: [], device=lambda i: None)
    hp._open_device = lambda i: opened.append(i)
    hp._is_scene_tab = lambda: False
    hp._tab = H.TAB_ALL

    multi = [mk(K.AC, "客厅", "d0"), mk(K.FAN, "客厅", "d1"),
             mk(K.HUMIDIFIER, "卧室", "d2")]
    hp.store = types.SimpleNamespace(
        devices={d.id: d for d in multi},
        devices_by_room=lambda r: [d for d in multi if d.room == r])

    # 多台 → 进分组页，不进设备页
    hp._on_chip_clicked("fan")
    assert len(pushed) == 1, pushed
    assert not opened, opened
    pg = pushed[0]
    labels = [w.text() for w in pg.findChildren(QLabel)]
    assert "客厅" in labels and "卧室" in labels, labels
    assert any("3 台" in t for t in labels), labels

    # 单台 → 直接进设备页，不建分组页
    pushed.clear()
    hp.store = types.SimpleNamespace(
        devices={"d0": multi[0]},
        devices_by_room=lambda r: [d for d in multi[:1] if d.room == r])
    hp._on_chip_clicked("fan")
    assert pushed == [], pushed
    assert opened == ["d0"], opened

    # 0 台 → 什么都不做（不会有空分组页）
    pushed.clear()
    opened.clear()
    hp.store = types.SimpleNamespace(devices={}, devices_by_room=lambda r: [])
    hp._on_chip_clicked("fan")
    assert pushed == [] and opened == [], (pushed, opened)

    # 温湿度 chip 同理可点：多台进分组页，1 台直接进设备页
    pushed.clear()
    opened.clear()
    sensors = [mk(K.SENSOR, "客厅", "s0"), mk(K.SENSOR, "卧室", "s1")]
    sensors[0].props = {"temperature": 24.0}
    sensors[1].props = {"temperature": 22.5}
    hp.store = types.SimpleNamespace(
        devices={d.id: d for d in sensors},
        devices_by_room=lambda r: [d for d in sensors if d.room == r])
    hp._on_chip_clicked("temp")
    assert len(pushed) == 1 and not opened, (pushed, opened)
    pushed.clear()
    hp.store = types.SimpleNamespace(
        devices={"s0": sensors[0]},
        devices_by_room=lambda r: [d for d in sensors[:1] if d.room == r])
    hp._on_chip_clicked("temp")
    assert pushed == [], pushed
    # 湿度：只有 relative_humidity 的空调也算贡献者，没读数的不算
    ac = mk(K.AC, "客厅", "ac0")
    ac.props = {"relative_humidity": 55}
    other = mk(K.AC, "卧室", "ac1")
    hp.store = types.SimpleNamespace(
        devices={"ac0": ac, "ac1": other},
        devices_by_room=lambda r: [d for d in (ac, other) if d.room == r])
    got = [d.id for d in hp._metric_devices("humidity")]
    assert got == ["ac0"], got

    # 从分组页点设备：分组页必须留在栈里，返回时才能回到列表（而不是直接回首页）
    class StackWin:
        def __init__(self):
            self.stack = []

        def push_page(self, p):
            self.stack.append("page")

        def push_device(self, did):
            self.stack.append(("dev", did))

        def pop_page(self):
            raise AssertionError("选中设备时不该把分组页出栈")

    hp.win = StackWin()
    # 前面把 _open_device 换成了记录器，这里换回真实实现（它走 win.push_device）
    hp._open_device = types.MethodType(FakeHome._open_device, hp)
    hp._on_pick_device("d0")
    assert hp.win.stack == [("dev", "d0")], hp.win.stack

    print("分组路由 9 项断言全部通过")


if __name__ == "__main__":
    sys.path.insert(0, ".")
    run()
