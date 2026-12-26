"""只读传感器不许被编造温湿度：门窗/人体传感器只显示电量，温湿度计才显示读数。

自检：python tools\test_sensor_readings.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.models import Device, DeviceKind  # noqa: E402
from app.core.store import Store  # noqa: E402


class Sink:
    """顶替 Store 的信号，记录 emit 次数"""

    def __init__(self):
        self.sent = []

    def emit(self, *a):
        self.sent.append(a)


def simulate(devices):
    s = Store.__new__(Store)          # 不跑 __init__：不加载 state.json、不起定时器
    s.devices = {d.id: d for d in devices}
    s.device_updated = Sink()
    for _ in range(20):               # 连跑 20 轮，漂移足够明显
        Store._simulate(s)
    return s


def main():
    mag = Device(id="m1", name="窗户", room="主卧", kind=DeviceKind.SENSOR,
                 props={"battery": 80})
    occ = Device(id="o1", name="人体存在传感器", room="主卧", kind=DeviceKind.SENSOR,
                 props={"battery": 100})
    ht = Device(id="h1", name="温湿度计", room="客厅", kind=DeviceKind.SENSOR,
                props={"temperature": 23.5, "humidity": 57.0})
    sonly = Device(id="h2", name="只有温度", room="北卧", kind=DeviceKind.SENSOR,
                   props={"temperature": 24.0})

    simulate([mag, occ, ht, sonly])

    # 1~4 门窗/人体传感器：不能凭空长出温湿度
    assert "temperature" not in mag.props and "humidity" not in mag.props, mag.props
    assert "temperature" not in occ.props and "humidity" not in occ.props, occ.props
    # 5 状态文字回退到真实有的电量，而不是 0°/0%
    assert mag.status_text() == "电量 80%", mag.status_text()
    assert occ.status_text() == "电量 100%", occ.status_text()

    # 6 温湿度计照常漂移，且仍在合理范围
    assert 16.0 <= ht.props["temperature"] <= 32.0, ht.props
    assert 25.0 <= ht.props["humidity"] <= 80.0, ht.props
    assert ht.status_text() != "电量 100%", ht.status_text()
    # 7 只有温度的传感器，不许被补一个湿度出来
    assert "humidity" not in sonly.props, sonly.props
    assert sonly.status_text().endswith("°"), sonly.status_text()

    print("传感器读数 7 项断言全部通过")


if __name__ == "__main__":
    main()
