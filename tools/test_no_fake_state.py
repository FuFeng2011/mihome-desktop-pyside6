# -*- coding: utf-8 -*-
"""别让界面显示"看起来对、其实没人采样"的状态。

今天查出来的三类：
  1. 云端设备的读数由同步每 15 秒覆盖，本地模拟引擎每 4 秒又在真值上加减一点
     —— 数字在跳，但不是任何一次采样。
  2. 自启键在、指向的 exe 已经被挪走 —— 设置页照样显示「已开启」。
  3. 「消息通知」写死「已开启」—— 桌面端并没有系统通知开关。
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
_TMP = Path(tempfile.mkdtemp(prefix="mihome_fake_state_"))
os.environ["MIHOME_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app.core.models import Device, DeviceKind  # noqa: E402
from app.core.store import Store  # noqa: E402
from app import autostart  # noqa: E402

ok = 0


def check(name, cond, detail=""):
    global ok
    if not cond:
        raise AssertionError(f"{name} {detail}")
    ok += 1
    print(f"  ✓ {name}")


print("模拟引擎不再给云端设备撒噪声")

st = Store()
cloud = Device(id="d901", name="温湿度计", kind=DeviceKind.SENSOR, room="客厅",
               props={"did": "123456", "temperature": 26.4, "humidity": 51})
local = Device(id="d902", name="本地设备", kind=DeviceKind.SENSOR, room="客厅",
               props={"temperature": 26.4, "humidity": 51})
st.devices = {"d901": cloud, "d902": local}
st._simulate()
check("云端设备的温度不动", cloud.props["temperature"] == 26.4, cloud.props["temperature"])
check("云端设备的湿度不动", cloud.props["humidity"] == 51, cloud.props["humidity"])
moved = False
for _ in range(60):
    before = (local.props["temperature"], local.props["humidity"])
    st._simulate()
    if (local.props["temperature"], local.props["humidity"]) != before:
        moved = True
        break
check("无 did 的本地设备仍会漂移（引擎没被整体关掉）", moved,
      f"{local.props['temperature']}/{local.props['humidity']}")

# 云端设备连续跑多轮也不许变
for _ in range(5):
    st._simulate()
check("跑多轮后云端设备仍不变", cloud.props["temperature"] == 26.4)

print("自启键指向的文件没了就不算开启")
_real_value = autostart.VALUE
autostart.VALUE = "米家桌面版__测试项"
try:
    autostart.set_enabled(False)
    check("清空后是关闭", autostart.enabled() is False)

    missing = _TMP / "不存在的目录" / "米家桌面版.exe"
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, autostart.RUN_KEY) as k:
        winreg.SetValueEx(k, autostart.VALUE, 0, winreg.REG_SZ,
                          f'"{missing}" --autostart')
    check("键在但目标不存在 → 视为未开启", autostart.enabled() is False)

    real = Path(__file__).resolve()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, autostart.RUN_KEY) as k:
        winreg.SetValueEx(k, autostart.VALUE, 0, winreg.REG_SZ,
                          f'"{real}" --autostart')
    check("键在且目标存在 → 开启", autostart.enabled() is True)

    autostart.set_enabled(False)
    check("关掉后键被删干净", autostart.enabled() is False)
finally:
    autostart.VALUE = _real_value
    autostart.set_enabled(False)

print("「消息通知」不再写死已开启")
src = Path(__file__).resolve().parents[1] / "app" / "pages" / "profile.py"
text = src.read_text(encoding="utf-8")
check('源码里没有 "消息通知", "已开启"', '"消息通知", "已开启"' not in text)
check("改成了读未读数", "_set_row_value(\"消息通知\"" in text
      and "unread_count()" in text)

print("门锁状态读不到就不许显示「已上锁」")
lock = Device(id="d903", name="门锁", kind=DeviceKind.LOCK, room="客厅", props={})
check("没有 locked 字段时副标题为空", lock.status_text() == "", repr(lock.status_text()))
lock.props["locked"] = False
check("读到未锁时显示已开锁", lock.status_text() == "已开锁", lock.status_text())
lock.props["locked"] = True
check("读到已锁时显示已上锁", lock.status_text() == "已上锁", lock.status_text())

print(f"\n全部 {ok} 项通过：云端设备读数不再被本地扰动；失效自启不再显示已开启；"
      f"消息行反映真实未读；门锁没读数不假装上锁")
