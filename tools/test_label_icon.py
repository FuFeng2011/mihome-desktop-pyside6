# -*- coding: utf-8 -*-
"""副标题不能写「插座」，图标和文字也不能互相矛盾。

米家把洗衣机、电饭煲、路由器、功放一律标成 plug/outlet/switch。图标早就改成
按型号认品类了，但 `Device.kind_label`（卡片副标题、导航副标题都用它）仍然
照抄 URN_LABEL，于是图标是洗衣机、文字写「插座」。

另外验证 `_readable_coords` 把「可写枚举」排在最前面：电饭煲的 cooking-mode
原来排在二十几个之后，被 limit 截掉，界面上只能显示「--」，也读不到当前档位。
"""
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app.cloud.bridge import GENERIC_URNS, URN_LABEL, CloudBridge  # noqa: E402
from app.core.models import Device, DeviceKind  # noqa: E402
from app.icons_native import device_label  # noqa: E402

ok = 0


def check(name, cond, detail=""):
    global ok
    if not cond:
        raise AssertionError(f"{name} {detail}")
    ok += 1
    print(f"  ✓ {name}")


def dev(name, kind, model="", urn=""):
    return Device(id="x", name=name, room="客厅", kind=DeviceKind(kind),
                  props={"model": model, "urn_type": urn})


print("笼统 urn 不再写成「插座」")
cases = [
    ("米家洗衣机 洗烘12kg", "plug", "mijia.washer.12kg", "plug", "洗衣机"),
    ("米家智能电饭煲 4L", "plug", "chunmi.cooker.normal4", "cooker", "电饭煲"),
    ("老家1F", "plug", "xiaomi.router.ra80", "plug", "路由器"),
    ("客厅放大器", "plug", "xiaomi.amplifier.1", "plug", "功放"),
    ("洗碗机", "plug", "xiaomi.dishwasher.1", "plug", "洗碗机"),
    ("冰箱", "plug", "xiaomi.fridge.1", "outlet", "冰箱"),
    ("净水器", "plug", "xiaomi.waterpurifier.1", "switch", "净水器"),
    ("油烟机", "plug", "xiaomi.rangehood.1", "plug", "油烟机"),
    ("微波炉", "plug", "xiaomi.microwave.1", "plug", "微波炉"),
    ("取暖器", "plug", "xiaomi.heater.1", "plug", "取暖器"),
]
for name, kind, model, urn, want in cases:
    d = dev(name, kind, model, urn)
    check(f"{name} → {want}", d.kind_label == want, d.kind_label)

print("图标和文字必须一致")
for name, kind, model, urn, want in cases:
    d = dev(name, kind, model, urn)
    check(f"{name} 文字={d.kind_label} 图标={d.icon_name}",
          device_label(name, kind, model) == d.kind_label,
          f"{device_label(name, kind, model)} vs {d.kind_label}")

print("具体类型仍照官方类型走（不被型号覆盖）")
check("空调 urn=air-conditioner",
      dev("某空调", "ac", "xiaomi.airc.f55h00", "air-conditioner").kind_label == "空调")
check("灯 urn=light",
      dev("廊灯", "light", "lemesh.light.wy0d02", "light").kind_label == "照明")
check("净化器 urn=air-purifier",
      dev("净化器", "purifier", "zhimi.airpurifier.v6", "air-purifier").kind_label == "空气净化器")

print("真插座仍是插座 / 认不出退回官方类型")
check("真插座型号", dev("主供电", "plug", "giot.plug.v8icm", "plug").kind_label == "插座")
check("墙壁开关型号", dev("某开关", "plug", "giot.switch.v64ksm", "switch").kind_label == "开关")
check("无型号无关键词 → 通用「设备」而非「插座」",
      dev("某某", "plug", "", "plug").kind_label == "设备")

print("GENERIC_URNS 内容自检")
for urn in ("plug", "outlet", "switch", "sensor", "button"):
    check(f"{urn} 属于笼统类型", urn in GENERIC_URNS)
for urn in ("washer", "cooker", "router", "air-conditioner", "light"):
    check(f"{urn} 不是笼统类型", urn not in GENERIC_URNS)
check("URN_LABEL 覆盖 washer", URN_LABEL.get("washer") == "洗衣机")
check("URN_LABEL 覆盖 cooker", URN_LABEL.get("cooker") == "电饭煲")

print("_readable_coords 把可写枚举排在前面")
b = CloudBridge.__new__(CloudBridge)
b._readable_cache = {}


class _FakeClient:
    def __init__(self, spec):
        self._spec = spec

    def spec_for_model(self, model):
        return self._spec


def prop(siid, piid, ptype, fmt, access):
    return {"iid": piid, "type": f"urn:miot-spec-v2:property:{ptype}:1:device:x:1",
            "format": fmt, "access": access}


spec = {"services": [
    {"iid": 2, "type": "urn:miot-spec-v2:service:device-info:1:d:x:1",
     "properties": [prop(1, 1, "manufacturer", "string", ["read"])]},
    # 只读读数排在前面（模拟电饭煲：温度、剩余时间之类）
    {"iid": 3, "type": "urn:miot-spec-v2:service:cooker:1:d:x:1",
     "properties": [prop(3, 1, "temperature", "float", ["read"]),
                    prop(3, 2, "left-time", "uint16", ["read"]),
                    prop(3, 3, "keep-warm-time", "uint16", ["read"])]},
    # 可写枚举排在后面，原来会被截掉
    {"iid": 4, "type": "urn:miot-spec-v2:service:cooker-mode:1:d:x:1",
     "properties": [{"iid": 1, "type": "urn:miot-spec-v2:property:cooking-mode:1:d:x:1",
                     "format": "uint8", "access": ["read", "write"],
                     "value-list": [{"value": 0, "description": "煮饭"},
                                    {"value": 1, "description": "快煮"}]}]},
]}
b.client = _FakeClient(spec)
d = Device(id="x", name="电饭煲", room="r", kind=DeviceKind.PLUG,
           props={"model": "test.cooker", "did": "d1"})
coords = b._readable_coords(d, limit=4)
check("可写枚举 4.1 排第一", coords[0] == (4, 1), coords)
check("只读读数排在后面", coords[1:] == [(3, 1), (3, 2), (3, 3)], coords)
check("limit 生效", len(coords) == 4, len(coords))

print(f"\n全部 {ok} 项通过：笼统 urn 按型号认品类；图标与副标题一致；可写枚举优先读取")
