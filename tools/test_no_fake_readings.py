# -*- coding: utf-8 -*-
"""不许替设备编读数：没有传感能力就不能显示数值。

跑法：python -X utf8 tools/test_no_fake_readings.py

背景：`_simulate()` 曾给所有通电插座造 40W、给净化器造 PM2.5 30、给加湿器
造湿度 45；`status_text()` 又以 `.get(key, 默认值)` 无条件拼出读数。用户在
m26025 看到的是「没有功率计量的插座显示 40W」。规格（miot-spec）才是设备
能力的唯一依据，没有对应属性就不该有数字。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.models import Device, DeviceKind              # noqa: E402

failures = []


def check(name, ok, detail=""):
    if ok:
        print(f"  ok  {name}")
    else:
        print(f" FAIL {name}  {detail}")
        failures.append(name)


def dev(kind, props, online=True):
    # online 是 dataclass 字段，不在 props 里；写进 props 不算离线
    return Device(id="t", name="t", room="r", kind=kind,
                  online=online, props=dict(props))


def main():
    # 1) 净化器：没有 pm25 就不许出现任何数字读数
    d = dev(DeviceKind.PURIFIER, {"online": True, "power": True, "mode": "auto"})
    check("净化器无 PM2.5 时显示已开启", d.status_text() == "已开启", d.status_text())
    check("净化器无 PM2.5 时不含 0", "PM2.5" not in d.status_text(), d.status_text())
    d2 = dev(DeviceKind.PURIFIER, {"online": True, "power": True, "pm25": 42})
    check("净化器有 PM2.5 时照常显示", d2.status_text() == "PM2.5 42", d2.status_text())

    # 2) 加湿器：没有湿度不编
    h = dev(DeviceKind.HUMIDIFIER, {"online": True, "power": True})
    check("加湿器无湿度时显示已开启", h.status_text() == "已开启", h.status_text())
    h2 = dev(DeviceKind.HUMIDIFIER, {"online": True, "power": True, "humidity": 55})
    check("加湿器有湿度时照常显示", h2.status_text() == "湿度 55%", h2.status_text())

    # 3) 风扇：没有档位不编
    f = dev(DeviceKind.FAN, {"online": True, "power": True})
    check("风扇无档位时显示已开启", f.status_text() == "已开启", f.status_text())
    f2 = dev(DeviceKind.FAN, {"online": True, "power": True, "level": 4})
    check("风扇有档位时照常显示", f2.status_text() == "风速 4 档", f2.status_text())

    # 4) 插座：没有 watts 不显示 0W
    p = dev(DeviceKind.PLUG, {"online": True, "power": True})
    check("插座无功率时显示已开启", p.status_text() == "已开启", p.status_text())
    check("插座无功率时不含 W", "W" not in p.status_text(), p.status_text())
    p2 = dev(DeviceKind.PLUG, {"online": True, "power": True, "watts": 37})
    check("插座有功率时照常显示", p2.status_text() == "37W", p2.status_text())

    # 5) 关机状态优先级不变
    offline = dev(DeviceKind.PURIFIER, {"power": True}, online=False)
    check("离线优先于读数", offline.status_text() == "离线", offline.status_text())
    off = dev(DeviceKind.PURIFIER, {"online": True, "power": False, "pm25": 10})
    check("关闭优先于读数", off.status_text() == "已关闭", off.status_text())

    # 6) _simulate 不给无能力的设备造数
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication.instance() or QCoreApplication([])
    from app.core.store import Store

    st = Store()
    st.devices.clear()
    plug = st.add_device("哑插座", "客厅", DeviceKind.PLUG, {"online": True, "power": True})
    pur = st.add_device("哑净化器", "客厅", DeviceKind.PURIFIER, {"online": True, "power": True})
    hum = st.add_device("哑加湿器", "客厅", DeviceKind.HUMIDIFIER, {"online": True, "power": True})
    for _ in range(20):
        st._simulate()
    check("模拟不给插座造 watts", "watts" not in plug.props, plug.props.get("watts"))
    check("模拟不给净化器造 pm25", "pm25" not in pur.props, pur.props.get("pm25"))
    check("模拟不给加湿器造 humidity", "humidity" not in hum.props, hum.props.get("humidity"))

    # 7) 真有读数的设备照常漂移
    real = st.add_device("真插座", "客厅", DeviceKind.PLUG,
                         {"online": True, "power": True, "watts": 40})
    for _ in range(10):
        st._simulate()
    check("有读数的插座照常漂移", "watts" in real.props and real.props["watts"] >= 5,
          real.props.get("watts"))

    # 8) 源码不得再出现「无传感也补默认值」的写法
    src = Path("app/core/models.py").read_text(encoding="utf-8")
    for bad in ("p.get('pm25', 0)", "p.get('humidity', 0)", "p.get('level', 1)"):
        check(f"status_text 不再补默认值 {bad}", bad not in src)
    ssrc = Path("app/core/store.py").read_text(encoding="utf-8")
    check("_simulate 不造 pm25 默认值", 'get("pm25", 30)' not in ssrc)
    check("_simulate 不造湿度默认值", 'get("humidity", 45)' not in ssrc)

    print()
    if failures:
        print(f"失败 {len(failures)} 项：{failures}")
        return 1
    print(f"test_no_fake_readings: 21 项通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
