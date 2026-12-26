"""空调/风扇/净化器自带的环境温湿度要能读到；彩灯的色温不能被当成环境温度。

自检：python tools\test_climate_props.py
"""
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.cloud.bridge import CloudBridge  # noqa: E402

CACHE = os.path.expanduser("~/.mihome_desktop/spec_cache.json")


class FakeClient:
    """只实现 _climate_coords 用到的 spec_for_model，数据取本机真实 spec 缓存"""

    def __init__(self, specs):
        self.specs = specs

    def spec_for_model(self, model):
        return self.specs.get(model)


def coords(model, specs):
    b = CloudBridge.__new__(CloudBridge)
    b.client = FakeClient(specs)
    b._climate_cache = {}
    return b._climate_coords(model)


def main():
    specs = json.load(io.open(CACHE, encoding="utf-8"))

    fan = coords("dmaker.fan.p28", specs)
    assert "temperature" in fan and "humidity" in fan, fan

    ac = coords("yutai.acpartner.ym02", specs)          # 空调伴侣：环境温湿度
    assert "temperature" in ac and "humidity" in ac, ac

    ac2 = coords("xiaomi.airc.f55h00", specs)           # 只报环境温度，没有环境湿度
    assert "temperature" in ac2, ac2

    bare = coords("lumi.acpartner.mcn02", specs)        # 只有 Target Temperature
    assert bare == {}, bare

    pur = coords("zhimi.airpurifier.v6", specs)         # Indoor Temperature + 相对湿度
    assert "temperature" in pur and "humidity" in pur, pur

    ht = coords("xiaomi.sensor_ht.mini", specs)         # 温湿度计本身
    assert "temperature" in ht and "humidity" in ht, ht

    lamp = coords("yeelink.light.bslamp2", specs)       # 色温不是环境温度
    assert lamp == {}, lamp

    # 加湿器的环境湿度在单独的 environment 服务里（siid 3），不在 humidifier 主服务
    hum = coords("xiaomi.humidifier.4lite", specs)
    assert hum.get("humidity", (0, 0))[0] > 1, hum

    # 坐标必须是整数 siid/piid，且不落在 siid=1（设备信息）
    for d in (fan, ac, ac2, pur, ht):
        for prop, (siid, piid) in d.items():
            assert isinstance(siid, int) and siid > 1, (prop, siid, piid)
            assert isinstance(piid, int) and piid > 0, (prop, siid, piid)

    print("环境读数坐标 8 项断言全部通过")


if __name__ == "__main__":
    main()
