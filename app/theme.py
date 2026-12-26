# -*- coding: utf-8 -*-
"""米家桌面版 · 主题（配色 / 字体 / 圆角）"""

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QFont, QLinearGradient

FONT_FAMILY = "Microsoft YaHei UI"


# ---------------------------------------------------------------- colors
class C:
    BG = "#F1F3F6"                 # 页面背景
    BG_SOFT = "#F7F8FA"            # 次级背景
    CARD = "#FFFFFF"
    CARD_2 = "#F5F6F8"

    TEXT = "#17191E"
    TEXT_2 = "#79808A"
    TEXT_3 = "#B4BAC3"
    TEXT_INV = "#FFFFFF"

    ACCENT = "#3478F6"             # 米家蓝
    ACCENT_DARK = "#2456C8"
    ACCENT_SOFT = "#EAF1FF"

    ORANGE = "#FF8A1F"
    ORANGE_SOFT = "#FFF1E2"
    GREEN = "#2FC25B"
    GREEN_SOFT = "#E7F8ED"
    RED = "#F5484A"
    RED_SOFT = "#FDEBEB"
    PURPLE = "#8E72FF"
    PURPLE_SOFT = "#F0ECFF"
    CYAN = "#1FBFD3"
    CYAN_SOFT = "#E4F8FB"
    YELLOW = "#FFC53D"
    DARK = "#20242B"

    DIVIDER = "#EDF0F3"
    SHADOW = (28, 10, 0.08)        # blur, y-offset, alpha


def color(value: str | QColor, alpha: float | None = None) -> QColor:
    c = value if isinstance(value, QColor) else QColor(value)
    if alpha is not None:
        c = QColor(c)
        c.setAlphaF(alpha)
    return c


# ---------------------------------------------------------------- fonts
def font(size: float = 13, weight: int = QFont.Normal, family: str = FONT_FAMILY) -> QFont:
    f = QFont(family)
    f.setPixelSize(int(size))
    f.setWeight(weight)
    return f


def bold(size: float = 13) -> QFont:
    return font(size, QFont.DemiBold)


def medium(size: float = 13) -> QFont:
    return font(size, QFont.Medium)


# ---------------------------------------------------------------- metrics
PAGE_MARGIN = 30           # 页面左右留白
CARD_RADIUS = 22
TILE_RADIUS = 20
SMALL_RADIUS = 14
# 按钮圆角：跟卡片同族（14）。满圆角（999）在宽按钮上会拉成一颗扁椭圆，
# 两端收出尖角，所以不再用胶囊
PILL_RADIUS = 14
CONTENT_MAX = 1480         # 内容最大宽度，居中（宽屏下贴近手机端铺满观感）

# 米家首页天空渐变（对齐手机端观感，0=顶 1=底）
HOME_GRAD_STOPS = (
    (0.00, "#7CA3D3"),
    (0.30, "#95B9DF"),
    (0.62, "#BACFE9"),
    (1.00, "#D6E1F0"),
)
GLASS_ALPHA = 212          # 半透明白卡不透明度（0-255）


def home_gradient(rect: QRectF) -> QLinearGradient:
    """贯穿窗口的天空渐变"""
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for stop, color_hex in HOME_GRAD_STOPS:
        g.setColorAt(stop, QColor(color_hex))
    return g


def glass(alpha: int = GLASS_ALPHA) -> QColor:
    return QColor(255, 255, 255, alpha)


def with_alpha(hex_color: str, alpha: float) -> QColor:
    c = QColor(hex_color)
    c.setAlphaF(alpha)
    return c


def mix(c1: str | QColor, c2: str | QColor, t: float) -> QColor:
    """两种颜色线性插值，t=0 -> c1"""
    a = c1 if isinstance(c1, QColor) else QColor(c1)
    b = c2 if isinstance(c2, QColor) else QColor(c2)
    t = max(0.0, min(1.0, t))
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t),
                  int(a.alpha() + (b.alpha() - a.alpha()) * t))
