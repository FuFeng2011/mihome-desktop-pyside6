# -*- coding: utf-8 -*-
"""设备页路由回归：云端真实设备一律走规格驱动页，功能与手机米家同源。

背景：早期按品类手绘的页把功能写死（灯固定 8 色块/5 场景/4 定时），
语义属性在 CloudBridge.send_control 里找不到 PROP_MAP 映射会被静默丢弃，
表现为「功能和手机版对不上」。本测试锁住路由与动作中文词表两道关。
"""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

from app.core.models import Device, DeviceKind
from app.pages.device_base import device_page_class
from app.pages.spec_device import (
    SpecDevicePage, ACTION_CN, ui_action, action_label,
)
from app.pages import device_pages as dp

failures = []


def check(name, ok, detail=""):
    print(f"{'OK ' if ok else 'FAIL'} {name}{(' — ' + detail) if detail else ''}")
    if not ok:
        failures.append(name)


def dev(kind, props):
    return Device(id="t1", name="测试设备", room="客厅", kind=kind, props=props)


# 1) 12 类主力设备：有云端 model → 规格驱动页
_HAND = {
    DeviceKind.LIGHT: dp.LightPage,
    DeviceKind.AC: dp.ACPage,
    DeviceKind.VACUUM: dp.VacuumPage,
    DeviceKind.PURIFIER: dp.PurifierPage,
    DeviceKind.HUMIDIFIER: dp.HumidifierPage,
    DeviceKind.FAN: dp.FanPage,
    DeviceKind.CURTAIN: dp.CurtainPage,
    DeviceKind.SENSOR: dp.SensorPage,
    DeviceKind.LOCK: dp.LockPage,
    DeviceKind.SPEAKER: dp.SpeakerPage,
    DeviceKind.KETTLE: dp.KettlePage,
    DeviceKind.CAM: dp.CamPage,
}
for kind, hand in _HAND.items():
    d = dev(kind, {"model": "fake.cloud.model"})
    got = device_page_class(kind, d)
    check(f"云端设备走规格页 {kind.value}", got is SpecDevicePage,
          f"实际 {got.__name__}")

# 2) 无 model（本地/测试设备）→ 手绘页兜底，截图脚本与离屏自检不受影响
for kind, hand in _HAND.items():
    got1 = device_page_class(kind)                       # 不传 device
    got2 = device_page_class(kind, dev(kind, {}))        # 传了 device 但无 model
    check(f"无 model 兜底 {kind.value}", got1 is hand and got2 is hand,
          f"实际 {got1.__name__}/{got2.__name__}")

# 3) 无手绘页的品类（插座/开关/网关/体脂秤）无论有无 model 都走规格页
for kind in (DeviceKind.PLUG,):
    a = device_page_class(kind)
    b = device_page_class(kind, dev(kind, {"model": "fake.cloud.model"}))
    check(f"插座始终规格页", a is SpecDevicePage and b is SpecDevicePage)

# 4) 新增的可见控制动作：能显示、label 是中文
_VISIBLE = [
    ("Start Sweep Mop", "扫拖一体"),
    ("brightness-down", "调暗"),
    ("toggle-light-mode", "切换灯光模式"),
    ("loop-gear", "循环档位"),
    ("stop-and-gocharge", "停止并回充"),
    ("save-map", "保存地图"),
    ("start-self-clean", "开始自清洁"),
    ("stop-self-clean", "停止自清洁"),
    ("all-open", "全部开启"),
    ("seek", "跳转进度"),
]
for desc, want in _VISIBLE:
    act = {"desc": desc, "aiid": 1}
    shown = ui_action(act)
    label = action_label(act) if shown else ""
    check(f"动作可显示 {desc}", shown and label == want and not label.isascii(),
          f"shown={shown} label={label!r} want={want!r}")

# 5) 与开关重复的 toggle、内部 RPC / 私有数据块仍被过滤（别把调试按钮放出来）
for desc in ("toggle", "get-room-configs", "set-map", "verify-video-password",
             "update-properties-data", "control-lidar"):
    check(f"内部动作仍过滤 {desc}", not ui_action({"desc": desc, "aiid": 1}))

# 6) ACTION_CN 显式空值项（toggle）保持过滤约定
check("ACTION_CN toggle 为空", ACTION_CN.get("toggle") == "")

print()
if failures:
    print(f"失败 {len(failures)} 项：{', '.join(failures)}")
    sys.exit(1)
print("全部通过：云端设备走规格驱动页；无 model 走手绘兜底；动作中文与过滤边界正确")
sys.exit(0)
