# -*- coding: utf-8 -*-
"""设备图标不能一律画成插座。

米家云端把洗衣机、路由器、电饭煲、功放全归类成 plug（能开关、能进规格页），
只按 kind 兜底就会全部画成插座图标。型号里的品类段是可靠的，名称是用户随手
起的（「老家1F」其实是路由器），所以先看型号，再看名称，最后才看类型。
"""
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import icons  # noqa: E402
from app.core.models import Device, DeviceKind  # noqa: E402
from app.icons_native import available, device_key  # noqa: E402
from app.theme import C  # noqa: E402

ok = 0


def check(name, cond, detail=""):
    global ok
    if not cond:
        raise AssertionError(f"{name} {detail}")
    ok += 1
    print(f"  ✓ {name}")


print("型号认品类（这几类在云端都是 plug）")
cases = [
    ("xiaomi.router.ra80", "dev_router"),
    ("miwifi.00000000-01", "dev_router"),
    ("xiaomi.router.rd08", "dev_router"),
    ("xiaomi.washer.v5", "dev_washer"),
    ("mijia.washer.1a", "dev_washer"),
    ("chunmi.cooker.normal2", "dev_cooker"),
    ("xiaomi.ricecooker.1", "dev_cooker"),
    ("xiaomi.amplifier.1", "dev_amp"),
    ("giot.plug.v8icm", "dev_plug"),
]
for model, want in cases:
    got = device_key("随便起个名字", "plug", model)
    check(f"{model} → {want}", got == want, got)

print("型号优先于名称")
check("路由器叫「台灯」也还是路由器",
      device_key("台灯", "plug", "xiaomi.router.ra80") == "dev_router")
check("路由器叫「老家1F」不再画成别的家",
      device_key("老家1F", "plug", "xiaomi.router.ra80") == "dev_router")

print("名称仍能兜底（型号没写品类时）")
check("名字带洗衣机", device_key("洗衣机", "plug", "giot.plug.v8icm") == "dev_washer")
check("名字带电饭煲", device_key("电饭煲", "plug", "") == "dev_cooker")
check("名字带功放", device_key("客厅放大器", "plug", "") == "dev_amp")
check("名字带路由器", device_key("主路由", "plug", "") == "dev_router")
check("名字带台灯", device_key("床头灯", "light", "yeelink.light.bslamp2") == "dev_lamp")

print("认不出来才退回通用设备（不是插座）")
check("无型号无关键词 → 通用设备", device_key("某某", "plug", "") == "dev_device")
check("空名字也安全", device_key("", "plug", "") == "dev_device")
check("真插座型号仍是插座", device_key("某某", "plug", "giot.plug.v8icm") == "dev_plug")
check("墙壁开关型号是开关", device_key("某某", "plug", "giot.switch.v64ksm") == "dev_switch")
check("灯类仍走类型兜底", device_key("某某", "light", "") == "dev_lamp")

print("新铺的品类都能认出来")
more = [
    ("mijia.dryer.1", "dev_dryer"), ("xiaomi.dishwasher.1", "dev_dishwasher"),
    ("xiaomi.fridge.1", "dev_fridge"), ("xiaomi.waterpurifier.1", "dev_waterpurifier"),
    ("xiaomi.waterheater.1", "dev_waterheater"), ("xiaomi.rangehood.1", "dev_hood"),
    ("xiaomi.microwave.1", "dev_microwave"), ("xiaomi.oven.1", "dev_oven"),
    ("xiaomi.airfryer.1", "dev_airfryer"), ("xiaomi.induction.1", "dev_induction"),
    ("xiaomi.juicer.1", "dev_juicer"), ("xiaomi.dehumidifier.1", "dev_dehumidifier"),
    ("xiaomi.heater.1", "dev_heater"), ("xiaomi.freshair.1", "dev_freshair"),
    ("xiaomi.projector.1", "dev_projector"), ("xiaomi.doorbell.1", "dev_doorbell"),
    ("xiaomi.smoke.1", "dev_smoke"), ("xiaomi.gassensor.1", "dev_gas"),
    ("xiaomi.petfeeder.1", "dev_petfeeder"), ("xiaomi.litter.1", "dev_litter"),
]
for model, want in more:
    got = device_key("随便", "plug", model)
    check(f"{model} → {want}", got == want, got)

print("新图标真的画得出来")
new_keys = ("dev_washer", "dev_router", "dev_cooker", "dev_amp", "dev_device",
            "dev_dryer", "dev_dishwasher", "dev_fridge", "dev_waterpurifier",
            "dev_waterheater", "dev_hood", "dev_microwave", "dev_oven",
            "dev_airfryer", "dev_induction", "dev_juicer", "dev_dehumidifier",
            "dev_heater", "dev_freshair", "dev_projector", "dev_doorbell",
            "dev_smoke", "dev_gas", "dev_petfeeder", "dev_litter")
for key in new_keys:
    check(f"{key} 已注册", key in available())
    pm = icons.pixmap(key, C.TEXT, 48)
    img = pm.toImage()
    opaque = sum(1 for y in range(img.height()) for x in range(img.width())
                 if img.pixelColor(x, y).alpha() > 20)
    check(f"{key} 有可见像素（{opaque}）", opaque > 100)

print("Device.icon_name 带上了型号")
d = Device(id="d1", name="老家1F", kind=DeviceKind.PLUG, room="客厅",
           props={"model": "xiaomi.router.ra80", "did": "miwifi.1"})
check("设备卡图标是路由器", d.icon_name == "dev_router", d.icon_name)
d2 = Device(id="d2", name="洗衣机", kind=DeviceKind.PLUG, room="阳台",
            props={"model": "xiaomi.washer.v5"})
check("洗衣机设备卡图标是洗衣机", d2.icon_name == "dev_washer", d2.icon_name)

print(f"\n全部 {ok} 项通过：型号优先认品类；名称兜底；新图标可渲染")
