# -*- coding: utf-8 -*-
"""规格坐标解析回归测试（无需网络：读本机 spec_cache.json）

覆盖三个曾经真实出错的点：
1. 主开关属性叫 "Switch Status" 而非 "on" —— 只按 "on" 匹配会一台都找不到
2. 同名服务并存（indicator-light / alarm 也有 Switch Status）—— 必须落到主服务
3. 多路开关（dlx / giot）—— 取第一路 siid 最小的
运行：python tools/test_coord_resolution.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.cloud.bridge import PROP_MAP  # noqa: E402
from app.cloud.mi_cloud import MiCloudClient  # noqa: E402
from app.core.models import DeviceKind  # noqa: E402

# 本机真实账号里出现过的型号 → 它实际被归类成的 kind
REAL_MODELS = {
    "dlx.switch.md04k": DeviceKind.PLUG,
    "bull.switch.gts311": DeviceKind.PLUG,
    "bull.switch.gts111": DeviceKind.PLUG,
    "giot.plug.v8icm": DeviceKind.PLUG,
    "cddz.plug.pc04m": DeviceKind.PLUG,
    "zhimi.airpurifier.v6": DeviceKind.PURIFIER,
    "zhimi.airpurifier.mb3": DeviceKind.PURIFIER,
    "yeelink.light.bslamp2": DeviceKind.LIGHT,
    "yeelink.light.lamp1": DeviceKind.LIGHT,
    "xiaomi.airc.f55h00": DeviceKind.AC,
    "dmaker.fan.p28": DeviceKind.FAN,
    "xiaomi.humidifier.4lite": DeviceKind.HUMIDIFIER,
    "lumi.sensor_ht.v1": DeviceKind.SENSOR,
    "loock.lock.t3pul": DeviceKind.LOCK,
}

# 主服务 siid（已验证的期望值），防止"能解析但解析到旁路服务"
EXPECTED_POWER_SIID = {
    "dlx.switch.md04k": 2,        # First Switch Service
    "bull.switch.gts311": 2,      # Left Switch Service
    "zhimi.airpurifier.v6": 2,    # air-purifier，不是 5 (indicator-light)
    "yeelink.light.bslamp2": 2,   # light，不是 indicator 类服务
    "xiaomi.airc.f55h00": 2,      # air-conditioner
    "dmaker.fan.p28": 2,          # fan，不是 4 (indicator-light)
    "xiaomi.humidifier.4lite": 2,  # humidifier
}

CACHE = Path.home() / ".mihome_desktop" / "spec_cache.json"


def load_specs() -> dict:
    if not CACHE.exists():
        print(f"跳过：未找到规格缓存 {CACHE}（先运行一次应用）")
        sys.exit(0)
    return json.loads(CACHE.read_text(encoding="utf-8"))


def main() -> int:
    specs = load_specs()
    client = MiCloudClient()
    failures = []
    checked = 0

    for model, kind in REAL_MODELS.items():
        spec = specs.get(model)
        if not spec:
            continue
        mapping = PROP_MAP.get(kind, {})
        for prop, key in mapping.items():
            if prop in ("pm25", "watts", "temperature", "humidity",
                        "battery", "filter_life"):
                continue          # 只读属性不参与控制下发
            result = client.find_property(spec, key[0], key[1])
            if prop != "power":
                continue          # power 是所有设备的必修项，其余按型号可选
            checked += 1
            if result is None:
                failures.append(f"{model}（{kind.value}）: power 解析失败 {key}")
                continue
            siid, piid, access = result
            if "write" not in access:
                # 只读主开关（如 giot.switch.v64ksm 的 Switch Status）不算错
                continue
            want = EXPECTED_POWER_SIID.get(model)
            if want is not None and siid != want and piid == 1:
                failures.append(
                    f"{model}: power 落到 siid={siid}，期望主服务 siid={want}")

    print(f"检查了 {checked} 个 power 坐标")
    if failures:
        print("\n失败项：")
        for f in failures:
            print("  ✗", f)
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
