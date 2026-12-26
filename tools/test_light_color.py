"""灯光配色自检：颜色解析优先色温、压深保色相、白光不发黄。

跑法：python -X utf8 tools/test_light_color.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication([])

from app.core.light_color import deepen, kelvin_to_rgb, light_color, lighten  # noqa: E402


def lum(hex_color: str) -> float:
    c = QColor(hex_color)
    return 0.299 * c.redF() + 0.587 * c.greenF() + 0.114 * c.blueF()


def main():
    # 1) 白光灯的 color 字段存的是色温数字，必须让 color_temp 说了算，
    #    否则 6500K 会被画成 2700K 的暖橙
    assert light_color("2700", 6500).upper() == kelvin_to_rgb(6500).upper()
    assert light_color("6500", 6500).upper() == kelvin_to_rgb(6500).upper()

    # 2) 彩灯带的真色值优先，不能被 color_temp 覆盖
    assert light_color("#7C83FF", 4000) == "#7C83FF"

    # 3) 只有色温数字、没有 color_temp 时也能换算
    assert light_color("2700").upper() == kelvin_to_rgb(2700).upper()

    # 4) 压深必须变暗
    warm = kelvin_to_rgb(2700)
    assert lum(deepen(warm, 0.55)) < lum(warm) * 0.6

    # 5) 压深保住色相：暖光压深后仍是偏红橙（R > G > B），不是灰
    dark = QColor(deepen(warm, 0.55))
    assert dark.red() > dark.green() > dark.blue(), dark.name()

    # 6) 白光压深不能发土黄（旧 bug：#FFFEFA -> #9e8b3d）
    dark_cool = QColor(deepen(kelvin_to_rgb(6500), 0.55))
    assert not (dark_cool.red() > dark_cool.blue() + 20), dark_cool.name()

    # 7) 提亮到不了纯白，且保持色相
    top = QColor(lighten(warm, 0.30))
    assert top.valueF() <= 0.99
    assert top.red() > top.blue()

    # 8) 明暗两段对比要够，白字才压得住
    assert lum(deepen(warm, 0.80)) < lum(lighten(warm, 0.30)) - 0.35

    print("test_light_color: 8 项通过")


if __name__ == "__main__":
    main()
