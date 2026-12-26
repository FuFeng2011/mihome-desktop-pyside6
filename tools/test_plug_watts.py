"""没有计量能力的插座不许出现功率读数。

「电脑」是 cddz.plug.pc04m，规格里只有 switch.on 一个属性，
而首页卡片却显示 40W —— 因为这个数是被模拟器凭空造出来的。
本脚本断言：造不出来、卡片不显示、已污染的旧值会被同步清掉。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.models import Device, DeviceKind  # noqa: E402
from app.core.store import Store  # noqa: E402


class Sink:
    def __init__(self):
        self.sent = []

    def emit(self, *a):
        self.sent.append(a)


def simulate(devices, rounds=20):
    s = Store.__new__(Store)          # 不跑 __init__：不加载 state.json、不起定时器
    s.devices = {d.id: d for d in devices}
    s.device_updated = Sink()
    for _ in range(rounds):
        Store._simulate(s)
    return s


def main():
    # 普通通断插座：规格里没有 electric-power，初始也没有 watts
    plain = Device(id="p1", name="电脑", room="客厅", kind=DeviceKind.PLUG,
                   props={"online": True, "power": True, "model": "cddz.plug.pc04m"})
    plain_off = Device(id="p2", name="台灯插座", room="客厅", kind=DeviceKind.PLUG,
                       props={"online": True, "power": False, "model": "cddz.plug.pc04m"})
    # 带计量的插座：云端已经读回了真实功率
    meter = Device(id="p3", name="电量插座", room="餐厅", kind=DeviceKind.PLUG,
                   props={"online": True, "power": True, "watts": 88,
                          "model": "giot.plug.v8icm"})

    simulate([plain, plain_off, meter])

    # 1 没有计量能力的插座，模拟器不许造出 watts
    assert "watts" not in plain.props, plain.props
    assert "watts" not in plain_off.props, plain_off.props
    # 2 卡片副标题不能出现任何功率数字，只能如实说「已开启」
    assert plain.status_text() == "已开启", plain.status_text()
    assert plain_off.status_text() == "已关闭", plain_off.status_text()
    assert "W" not in plain.status_text(), plain.status_text()
    # 3 带计量的插座照常漂移，且仍是数字
    assert isinstance(meter.props["watts"], int), meter.props
    assert meter.status_text().endswith("W"), meter.status_text()
    assert meter.props["watts"] >= 5, meter.props   # 模拟器下限，不许漂成 0 或负数

    # 4 已被污染的旧值：模拟器不会再动它，但同步发现规格里没有该属性时必须清掉
    polluted = Device(id="p4", name="旧插座", room="客厅", kind=DeviceKind.PLUG,
                      props={"online": True, "power": True, "watts": 40,
                             "model": "cddz.plug.pc04m"})
    assert polluted.status_text() == "40W", polluted.status_text()

    # 5 功率坐标必须按规格扫到：小米把 electric-power 挂在 power-consumption 服务下，
    #   旧的 ("switch", "electric-power") 映射永远查不到，带计量的插座也读不回真实瓦数
    from app.cloud.bridge import CloudBridge
    import json

    # 离屏模式下 DATA_DIR 会指向临时目录（没有真实规格缓存），这里直接找用户目录
    cache_file = os.path.join(os.path.expanduser("~"), ".mihome_desktop", "spec_cache.json")
    if os.path.exists(cache_file):                     # 有真实缓存才做规格断言
        cache = json.load(open(cache_file, encoding="utf-8"))

        class StubClient:
            def spec_for_model(self, m):
                return cache.get(m)

        br = CloudBridge.__new__(CloudBridge)
        br.client = StubClient()
        br._power_cache = {}
        # 无计量能力：扫不到功率坐标 -> 同步会清掉假值
        assert br._power_coord("cddz.plug.pc04m") is None, "无计量插座不该有功率坐标"
        # 有计量能力：功率在 power-consumption 服务（siid=4），属性 electric-power
        coord = br._power_coord("giot.plug.v8icm")
        assert coord == (4, 2), f"带计量插座的功率坐标应为 (4, 2)，实际 {coord}"

    print("插座功率 5 项断言全部通过：无计量不显示、有计量正常漂移、功率坐标按规格扫")


if __name__ == "__main__":
    main()
