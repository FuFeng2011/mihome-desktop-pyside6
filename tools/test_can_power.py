"""电源键能力：只读设备（温湿度传感器）不该有开关；离线设备也不可控。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.models import Device, DeviceKind


def mk(kind, online=True):
    return Device(id="x", name="温湿度传感器", room="客厅", kind=kind, online=online)


def run():
    # 传感器只上报读数，没有开/关
    assert not mk(DeviceKind.SENSOR).can_power
    # 门锁是开锁/上锁，不是电源
    assert not mk(DeviceKind.LOCK).can_power
    # 离线设备点了也没用
    assert not mk(DeviceKind.LIGHT, online=False).can_power
    # 真正能开关的
    for kind in (DeviceKind.LIGHT, DeviceKind.PLUG, DeviceKind.AC,
                 DeviceKind.FAN, DeviceKind.CURTAIN, DeviceKind.VACUUM):
        assert mk(kind).can_power, kind
    print("电源键能力 9 项断言全部通过")


if __name__ == "__main__":
    run()
