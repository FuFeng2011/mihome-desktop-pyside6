# -*- coding: utf-8 -*-
"""record_env 回归测试：缺失指标不能被当成 0 值参与房间均值

现场问题：门窗传感器（shuse.magnet.ssmc）只有开门状态没有温湿度，
旧实现用 float(h or 0) 把缺失当成 0%，房间湿度被拉低、曲线被拉偏。
运行：python tools/test_record_env.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# 用临时数据文件，绝不碰真实 ~/.mihome_desktop/state.json
import app.core.store as S  # noqa: E402
from app.core.models import Device, DeviceKind  # noqa: E402

S.DATA_FILE = ROOT / "tools" / "_tmp_state.json"


def build() -> S.Store:
    S._store = None
    st = S.Store()
    st.devices.clear()
    st.env_history.clear()
    st.device_history.clear()
    st._sim.stop()

    def add(i, name, room, **props):
        st.devices[i] = Device(id=i, name=name, room=room,
                               kind=DeviceKind.SENSOR, props=props)

    # 卧室：温湿度计 + 只有开门状态的窗户传感器 + 人体存在传感器
    add("s1", "温湿度计", "卧室", temperature=24.0, humidity=60.0)
    add("s2", "窗户", "卧室", windir=0)
    add("s3", "人体存在", "卧室", occupancy=1)
    # 客厅：只有温度、没有湿度
    add("s4", "温度计", "客厅", temperature=26.0)
    # 书房：只有湿度
    add("s5", "湿度计", "书房", humidity=45.0)
    return st


def main() -> int:
    failures = []

    st = build()
    st.record_env()
    bedroom = st.env_history["卧室"][-1]
    _, t, h = bedroom
    if h != 60:
        failures.append(f"卧室湿度应为 60（只由真湿度计决定），实际 {h}")
    if t != 24.0:
        failures.append(f"卧室温度应为 24.0，实际 {t}")

    # 客厅只有温度：湿度必须是 None，而不是 0
    _, _, h_客厅 = st.env_history["客厅"][-1]
    if h_客厅 is not None:
        failures.append(f"客厅无湿度传感器，湿度应为 None，实际 {h_客厅}")

    # 书房只有湿度：温度必须是 None
    _, t_书房, _ = st.env_history["书房"][-1]
    if t_书房 is not None:
        failures.append(f"书房无温度传感器，温度应为 None，实际 {t_书房}")

    # 曲线不能把 None 画成数据点
    temp_series = st.env_series("temperature")
    hum_series = st.env_series("humidity")
    if "客厅" not in temp_series:
        failures.append("客厅有温度数据，应出现在温度曲线里")
    if "书房" in temp_series:
        failures.append("书房只有湿度，不应出现在温度曲线里")
    if "卧室" not in hum_series or hum_series["卧室"] != [60]:
        failures.append(f"卧室湿度曲线应只有 60，实际 {hum_series.get('卧室')}")

    print("卧室样本:", bedroom)
    print("温度曲线:", {k: v for k, v in temp_series.items()})
    print("湿度曲线:", {k: v for k, v in hum_series.items()})

    if failures:
        print("\n失败项：")
        for f in failures:
            print("  ✗", f)
        return 1
    print("\n全部通过")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        (ROOT / "tools" / "_tmp_state.json").unlink(missing_ok=True)
