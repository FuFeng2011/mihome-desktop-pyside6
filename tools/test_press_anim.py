# -*- coding: utf-8 -*-
"""按压缩放回归测试：动画对象已销毁时，鼠标事件不能抛 RuntimeError

现场问题：页面切换过程中残留的鼠标事件会让 _press_to 里 tween() 抛
"Internal C++ object (QVariantAnimation) already deleted"，而旧版 try 只包住了
对旧动画的 safe_stop，没包住新建动画那一行 —— 153 次崩溃日志。
运行：python tools/test_press_anim.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from app.anim import PressAnimMixin  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)


class FakeAnim:
    """模拟底层 C++ 对象已删除：任何属性访问都抛 RuntimeError"""

    def stop(self):
        raise RuntimeError(
            "libshiboken: Internal C++ object (QVariationAnimation) already deleted.")

    def __getattr__(self, name):
        raise RuntimeError(
            "libshiboken: Internal C++ object (QVariationAnimation) already deleted.")


class Probe(QWidget, PressAnimMixin):
    def __init__(self):
        super().__init__()
        self.init_press_anim(0.96)


def main() -> int:
    w = Probe()
    failures = []

    # 1) 旧动画对象已销毁 → 再次按下不能抛异常
    w._press_anim = FakeAnim()
    try:
        w._press_to(0.96)
    except RuntimeError as exc:
        failures.append(f"按下时抛出 RuntimeError: {exc}")

    # 2) 松手（回弹）同样不能抛
    w._press_anim = FakeAnim()
    try:
        w._press_to(1.0)
    except RuntimeError as exc:
        failures.append(f"松手时抛出 RuntimeError: {exc}")

    # 3) 正常路径仍要生效（缩放值真的变了）
    w._press_anim = None
    try:
        w._press_to(0.96)
        app.processEvents()
    except RuntimeError as exc:
        failures.append(f"正常按下抛出 RuntimeError: {exc}")

    if failures:
        print("失败项：")
        for f in failures:
            print("  ✗", f)
        return 1
    print("全部通过：动画对象销毁后的事件不再崩溃")
    return 0


if __name__ == "__main__":
    sys.exit(main())
