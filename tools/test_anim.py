# -*- coding: utf-8 -*-
"""动效底座回归：全局速度系数 + 弹簧插值

弹簧从 lerp 改成按 dt 积分的真弹簧（有过冲、与帧率无关），
这里锁住三件事：能收敛、有过冲、dt 大小不影响最终位置。
运行：python tools/test_anim.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.anim import SPEED, SpringValue, tween  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

failures = []


def check(name, ok, detail=""):
    if not ok:
        failures.append(f"{name} {detail}")


# 1) 全局速度系数真的缩短了时长
a = tween(0.0, 1.0, 1000)
check("速度系数", abs(a.duration() - int(1000 * SPEED)) <= 1,
      f"duration={a.duration()} 期望 {int(1000 * SPEED)}")
a.stop()

# 2) 弹簧收敛到目标
s = SpringValue(0.0)
s.set_target(100.0)
for _ in range(400):
    s._step(1 / 60)
check("收敛", abs(s.value - 100.0) < 0.05, f"value={s.value}")

# 3) 真的过冲（不是纯指数逼近）
s2 = SpringValue(0.0)
s2.set_target(100.0)
peak = 0.0
for _ in range(400):
    s2._step(1 / 60)
    peak = max(peak, s2.value)
check("过冲", peak > 100.5, f"峰值 {peak:.2f} 没过冲")

# 4) dt 大小不改变终点（帧率无关）
s3 = SpringValue(0.0)
s3.set_target(50.0)
for _ in range(60):
    s3._step(1 / 20)          # 20fps
check("帧率无关", abs(s3.value - 50.0) < 0.2, f"value={s3.value}")

# 5) 换目标不抖：中途改目标后仍收敛到新目标
s4 = SpringValue(0.0)
s4.set_target(100.0)
for _ in range(5):
    s4._step(1 / 60)
s4.set_target(20.0)
for _ in range(400):
    s4._step(1 / 60)
check("换目标", abs(s4.value - 20.0) < 0.05, f"value={s4.value}")

if failures:
    print("失败项：")
    for f in failures:
        print("  ✗", f)
    sys.exit(1)
print("全部通过：速度系数生效，弹簧收敛/过冲/帧率无关")
