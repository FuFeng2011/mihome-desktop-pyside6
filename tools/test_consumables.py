# -*- coding: utf-8 -*-
"""设备耗材自检：耗材必须从规格里扫出来，不能只认净化器的滤芯。

跑法：python -X utf8 tools/test_consumables.py
"""
import inspect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])


def main():
    from app.cloud.bridge import CONSUMABLE_SLUGS, CloudBridge
    from app.core.models import Device, DeviceKind
    from app.core.store import store

    # 1) 扫的是 spec 的 property slug，各品类都要在
    for slug in ("filter-life-level", "brush-life-level", "roller-life-level",
                 "dust-bag-life-level", "detergent-left-level",
                 "set-filter-level"):
        assert slug in CONSUMABLE_SLUGS, f"耗材 slug 漏了 {slug}"

    # 2) 同步会把耗材写进 props，键前缀必须是 consumable:
    src = inspect.getsource(CloudBridge._pull_props)
    assert "consumable:" in src, "同步没把耗材写进 props"
    assert "_consumable_coords" in src, "同步没走规格扫描"

    # 3) 用真实规格验一次：扫地机器人要能扫出 5 项（滤芯/主刷/滚刷/尘袋/清洁液）
    b = CloudBridge()
    coords = b._consumable_coords("xiaomi.vacuum.pv21cn")
    assert len(coords) >= 4, f"扫地机耗材只扫到 {list(coords)}"
    # 加湿器也有滤芯（旧代码只认净化器，这里必须命中）
    hum = b._consumable_coords("xiaomi.humidifier.4lite")
    assert "滤芯" in hum, f"加湿器滤芯没扫到：{hum}"

    # 3b) 电量：PROP_MAP 漏掉的品类必须能按规格扫出来（香氛机就是漏的）
    assert "_battery_coord" in src, "同步没按规格兜底扫电量"
    assert b._battery_coord("xiaomi.diffuser.03wh") == (5, 1), \
        b._battery_coord("xiaomi.diffuser.03wh")
    # 插电设备（无 battery 服务）必须返回 None，不能瞎编
    assert b._battery_coord("xiaomi.humidifier.4lite") is None

    # 4) 「我的」页读的是 consumable: 前缀，不再按品类硬编码
    from app.pages.profile import ProfilePage
    psrc = inspect.getsource(ProfilePage._consumables)
    assert "consumable:" in psrc, "我的页没读 consumable: 前缀"
    assert "filter-life-level" not in psrc, "我的页还在按品类硬编码"
    assert "battery" in psrc, "我的页没显示电量"

    # 5) 真数据路径：造两台设备，一台扫地机一台加湿器，面板要列出两台
    st = store()
    st.devices.clear()
    for i, (name, props) in enumerate([
            ("扫地机", {"consumable:滤芯": 75, "consumable:尘袋": 34,
                        "battery": 100}),
            ("加湿器", {"consumable:滤芯": 18})]):
        d = Device(id=f"t{i}", name=name, room="客厅", kind=DeviceKind.VACUUM)
        d.props.update(props)
        st.devices[d.id] = d

    import main as app_main
    win = app_main.MainWindow()
    win.show()
    page = win.profile_page
    page._refresh_profile()
    assert page._row_values["设备耗材"].text() == "不足 (1)", \
        page._row_values["设备耗材"].text()

    # 5b) 低电量也要算进「不足 (N)」，且面板里显示成「电池 N%」
    st.devices["t1"].props["battery"] = 9
    page._refresh_profile()
    assert page._row_values["设备耗材"].text() == "不足 (2)", \
        page._row_values["设备耗材"].text()

    # 6) 「中枢与网关」已按用户要求删除：入口、面板、判定全都不许留
    from app.pages import profile as prof_mod
    assert "中枢与网关" not in page._row_values, "我的页还留着中枢与网关入口"
    assert not hasattr(ProfilePage, "_gateways"), "面板方法没删干净"
    assert not hasattr(prof_mod, "_is_gateway"), "网关判定函数没删干净"
    bsrc = inspect.getsource(CloudBridge._merge_devices)
    assert "is_gateway" not in bsrc, "同步还在算 is_gateway"

    print("test_consumables: 6 项通过")


if __name__ == "__main__":
    main()
