"""图标渲染自检：全部图标必须由 icons_native 手绘，不能退化成实心圆点

跑法：python -X utf8 tools/test_icons.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
for _f in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/msyh.ttc"):
    if os.path.exists(_f):
        QFontDatabase.addApplicationFont(_f)

from app import icons, icons_native  # noqa: E402

# 曾经靠 qtawesome 渲染的几个，去掉依赖后必须由手绘接手
NAMES = ["tray", "exit", "bulb", "refresh", "cog", "check", "power", "bell",
         "auto_mode", "battery", "drop", "snow", "sun_heat", "wind"]


def ink_ratio(pm) -> float:
    img = pm.toImage()
    total = img.width() * img.height()
    if total == 0:
        return 0.0
    filled = 0
    for y in range(img.height()):
        for x in range(img.width()):
            if img.pixelColor(x, y).alpha() > 20:
                filled += 1
    return filled / total


def main():
    for name in NAMES:
        pm = icons.pixmap(name, "#17191E", 24)
        assert not pm.isNull(), f"{name} 空图"
        assert name in icons_native._ICONS, f"{name} 没有手绘实现，会退化成圆点"
        ratio = ink_ratio(pm)
        # 实心圆点兜底几乎占满整个像素（椭圆面积 ≈ 0.785）
        assert ratio < 0.70, f"{name} 疑似退化成实心圆点（填充率 {ratio:.2f}）"
        assert ratio > 0.02, f"{name} 渲染成空白（填充率 {ratio:.2f}）"
        print(f"  {name} 填充率 {ratio:.2f}")

    # 全部语义名都要有手绘实现，否则运行时才会发现是圆点
    missing = sorted(set(icons._ICON_MAP) - set(icons_native._ICONS))
    assert not missing, f"缺少手绘实现: {missing}"

    # 彻底不依赖 qtawesome
    assert "qtawesome" not in sys.modules, "图标层不应再导入 qtawesome"
    print(f"test_icons: {len(NAMES)} + 覆盖 {len(icons._ICON_MAP)} 项通过")


if __name__ == "__main__":
    main()
