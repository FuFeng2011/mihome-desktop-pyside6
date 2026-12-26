"""色温(K) → 灯光颜色；彩色灯的 #RRGGBB 直接可用"""


def kelvin_to_rgb(kelvin: float) -> str:
    """普朗克黑体近似，返回 '#RRGGBB'。2700K 暖橙，6500K 冷白。"""
    t = max(1000.0, min(40000.0, float(kelvin))) / 100.0
    # 红
    if t <= 66:
        r = 255.0
    else:
        r = 329.698727446 * ((t - 60) ** -0.1332047592)
    # 绿
    if t <= 66:
        g = 99.4708025861 * _log(t) - 161.1195681661
    else:
        g = 288.1221695283 * ((t - 60) ** -0.0755148492)
    # 蓝
    if t >= 66:
        b = 255.0
    elif t <= 19:
        b = 0.0
    else:
        b = 138.5177312231 * _log(t - 10) - 305.0447927307

    return "#%02X%02X%02X" % (
        int(max(0, min(255, r))),
        int(max(0, min(255, g))),
        int(max(0, min(255, b))),
    )


def _log(x: float) -> float:
    import math
    return math.log(max(1e-6, x))


def light_color(color_value, color_temp=None) -> str:
    """灯光显示色。

    顺序很重要：彩灯带 #RRGGBB 的 color 才是真色值，用它；而白光灯的 color
    字段经常直接存着色温数字（2700/6500），这时候必须按 color_temp 换算，
    否则 6500K 冷白光会被画成 2700K 的暖橙。
    """
    text = str(color_value or "").strip()
    if text.startswith("#") and len(text) == 7:
        return text.upper()
    try:
        kelvin = float(color_temp)
    except (TypeError, ValueError):
        kelvin = 0.0
    if kelvin > 0:
        return kelvin_to_rgb(kelvin)
    try:
        return kelvin_to_rgb(float(text))
    except (TypeError, ValueError):
        return "#FFE7C2"


def deepen(color, amount: float) -> str:
    """压深但保住色相。

    近白的冷光（6500K 的 #FFFEFA）在 HSV 里色相是噪声，直接压会变成土黄，
    所以近灰时改走中性偏冷；有颜色的灯才在 HSV 里降明度并拉满饱和度，
    暗部才会是深橙而不是半灰的橙。amount=0 原色，1 全黑。
    """
    from PySide6.QtGui import QColor
    c = color if isinstance(color, QColor) else QColor(color)
    h, s, v, _a = c.getHsvF()
    h = 0.0 if h < 0 else h
    if s < 0.18:
        # 白光/彩灯接近中性：压深后往冷蓝偏一点，别发土黄
        grey = max(0.0, min(1.0, v * (1.0 - amount)))
        return QColor.fromHsvF(0.60, 0.10 * min(1.0, amount * 2), grey).name()
    return QColor.fromHsvF(
        h,
        max(0.0, min(1.0, s + (1.0 - s) * min(1.0, amount * 1.6))),
        max(0.0, v * (1.0 - amount)),
    ).name()


def lighten(color, amount: float) -> str:
    """提亮同时保住色相，避免直接混白把颜色洗淡成灰。

    近白的冷光已经亮无可亮，再提就是死白（白字会消失），所以明度接近 1 时
    只往冷/暖的色相方向轻推一下。
    """
    from PySide6.QtGui import QColor
    c = color if isinstance(color, QColor) else QColor(color)
    h, s, v, _a = c.getHsvF()
    h = 0.0 if h < 0 else h
    new_v = v + (1.0 - v) * amount
    if v > 0.92:
        # 保留一点底色，别变成纯白
        new_v = min(0.985, v)
    return QColor.fromHsvF(
        h,
        max(0.0, min(1.0, s * (1.0 - 0.20 * amount))),
        max(0.0, min(1.0, new_v)),
    ).name()
