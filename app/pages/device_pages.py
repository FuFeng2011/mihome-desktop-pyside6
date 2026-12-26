# -*- coding: utf-8 -*-
"""各类设备控制页"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QLinearGradient, QPainter, QPainterPath,
                           QPen, QRadialGradient)
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout,
                               QWidget)

from .. import icons
from .. import theme
from ..core.models import DeviceKind
from ..core.light_color import deepen, kelvin_to_rgb, light_color, lighten
from ..theme import C, bold, font, medium, mix, with_alpha
from ..anim import FrameTimer, PressAnimMixin, tween, safe_stop
from ..widgets.basic import (Card, IconButton, PressButton, toast)
from ..widgets.misc import BarChart, Chip, FanBlades, RingGauge, Sparkline, WaveTank
from ..widgets.home_widgets import TrendChart
from ..widgets.sliders import (CircularDial, ColorTempSlider, GlowSlider, LevelBar)
from .device_base import DevicePageBase


# ================================================================ 通用视觉件

class ColorSwatch(QWidget, PressAnimMixin):
    clicked = Signal(str)

    def __init__(self, color_: str, selected: bool = False, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.9)
        self._color = color_
        self._t = 1.0 if selected else 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(42, 42)

    def set_selected(self, selected: bool):
        tween(self._t, 1.0 if selected else 0.0, 220, on_update=self._set_t, parent=self)

    def _set_t(self, v):
        self._t = float(v)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        c = QPointF(self.width() / 2, self.height() / 2)
        if self._t > 0.02:
            p.setPen(Qt.NoPen)
            p.setBrush(with_alpha(self._color, 0.18 * self._t))
            p.drawEllipse(c, 21, 21)
        p.setPen(QPen(QColor("#FFFFFF"), 2))
        p.setBrush(QColor(self._color))
        p.drawEllipse(c, 15, 15)
        self.end_press_paint(p, active)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self._color)

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


class VacuumMap(QWidget):
    """扫地机地图：房间色块 + 移动机器人 + 清扫轨迹"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._progress = 0.0
        self._cleaning = False
        self._t = 0.0
        self.setMinimumHeight(260)
        FrameTimer.instance().subscribe(self._on_frame)

    def set_cleaning(self, on: bool, progress: float = 0.0):
        self._cleaning = on
        self._progress = progress / 100.0
        self.update()

    def _on_frame(self, dt: float):
        if not self.isVisible():
            return
        self._t += dt
        self.update()

    def showEvent(self, event):
        # hideEvent 里退订了，重新显示必须重新订阅，否则机器人不动
        FrameTimer.instance().subscribe(self._on_frame)

    def hideEvent(self, event):
        FrameTimer.instance().unsubscribe(self._on_frame)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#F3F6FA"))
        p.drawRoundedRect(r, 18, 18)

        rooms = [
            (QRectF(18, 18, r.width() * 0.55, r.height() * 0.52), "#E8F1FF", "客厅"),
            (QRectF(22 + r.width() * 0.55, 18, r.width() * 0.42 - 22, r.height() * 0.28),
             "#EAF7EE", "主卧"),
            (QRectF(22 + r.width() * 0.55, 26 + r.height() * 0.28,
                    r.width() * 0.42 - 22, r.height() * 0.24), "#FFF1E2", "书房"),
            (QRectF(18, 26 + r.height() * 0.52, r.width() * 0.34, r.height() * 0.42),
             "#F0ECFF", "次卧"),
            (QRectF(26 + r.width() * 0.34, 26 + r.height() * 0.52,
                    r.width() * 0.64 - 26, r.height() * 0.42), "#E4F8FB", "厨房"),
        ]
        for rect, col, name in rooms:
            p.setBrush(QColor(col))
            p.setPen(QPen(QColor("#FFFFFF"), 3))
            p.drawRoundedRect(rect, 12, 12)
            p.setPen(QColor(C.TEXT_2))
            p.setFont(font(11))
            p.drawText(rect.adjusted(10, 8, -8, -8), Qt.AlignLeft | Qt.AlignTop, name)

        # 清扫轨迹
        if self._cleaning:
            path = QPainterPath()
            w, h = r.width(), r.height()
            steps = 90
            first = True
            for i in range(steps + 1):
                t = i / steps
                x = 30 + (w - 60) * (0.5 + 0.5 * math.sin(t * math.pi * 3 + self._t * 0.25))
                y = 30 + (h - 60) * t
                if first:
                    path.moveTo(x, y)
                    first = False
                else:
                    path.lineTo(x, y)
            p.setPen(QPen(with_alpha(C.ACCENT, 0.35), 3, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)

            # 机器人
            t = (self._t * 0.12) % 1.0
            rx = 30 + (w - 60) * (0.5 + 0.5 * math.sin(t * math.pi * 3 + self._t * 0.25))
            ry = 30 + (h - 60) * t
            center = QPointF(rx, ry)
            g = QRadialGradient(center, 34)
            g.setColorAt(0, with_alpha(C.ACCENT, 0.32))
            g.setColorAt(1, with_alpha(C.ACCENT, 0.0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(center, 34, 34)
            p.setBrush(QColor(C.ACCENT))
            p.drawEllipse(center, 17, 17)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(center, 8, 8)
        else:
            # 待机位置
            center = QPointF(r.width() * 0.32, r.height() * 0.32)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#C7D2E0"))
            p.drawEllipse(center, 17, 17)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(center, 8, 8)


class CurtainView(QWidget):
    """窗帘开合动画"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._open = 0.5
        self._anim = None
        self.setMinimumHeight(210)

    def set_open(self, pct: float):
        pct = max(0.0, min(1.0, pct / 100.0))
        self._anim = safe_stop(self._anim)
        self._anim = tween(self._open, pct, 420, on_update=self._set_o, parent=self)

    def _set_o(self, v):
        self._open = float(v)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#F2F5F9"))
        p.drawRoundedRect(r, 18, 18)

        # 窗外光
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, with_alpha("#FFE9B8", 0.55))
        g.setColorAt(1, with_alpha("#CDE4FF", 0.35))
        p.setBrush(g)
        p.drawRoundedRect(r.adjusted(16, 16, -16, -16), 12, 12)

        panel_w = (r.width() - 32) / 2
        travel = (r.width() - 32) * 0.5 * self._open
        left = QRectF(16, 16, panel_w - travel, r.height() - 32)
        right = QRectF(16 + panel_w + travel, 16, panel_w - travel, r.height() - 32)
        for rect in (left, right):
            if rect.width() > 1:
                pg = QLinearGradient(rect.topLeft(), rect.topRight())
                pg.setColorAt(0, QColor("#8FA6C4"))
                pg.setColorAt(0.5, QColor("#B9C9DE"))
                pg.setColorAt(1, QColor("#8FA6C4"))
                p.setBrush(pg)
                p.drawRoundedRect(rect, 10, 10)
                # 皱褶
                folds = max(2, int(rect.width() / 22))
                p.setPen(QPen(with_alpha("#FFFFFF", 0.25), 2))
                for i in range(1, folds):
                    x = rect.x() + rect.width() * i / folds
                    p.drawLine(QPointF(x, rect.top() + 8), QPointF(x, rect.bottom() - 8))

        # 百分比
        p.setPen(QColor(C.TEXT))
        p.setFont(bold(22))
        p.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignCenter,
                   f"{int(self._open * 100)}%")


class PowerCircle(QWidget, PressAnimMixin):
    """大圆形电源按钮"""
    clicked = Signal()

    def __init__(self, on: bool = False, *, size: float = 128,
                 color_: str = C.ACCENT, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.94)
        self._on = on
        self._t = 1.0 if on else 0.0
        self._color = color_
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(size, size)

    def set_on(self, on: bool):
        on = bool(on)
        tween(self._t, 1.0 if on else 0.0, 300, on_update=self._set_t, parent=self)
        self._on = on

    def _set_t(self, v):
        self._t = float(v)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = min(self.width(), self.height()) / 2 - 6

        if self._t > 0.02:
            g = QRadialGradient(c, r * 1.5)
            g.setColorAt(0, with_alpha(self._color, 0.30 * self._t))
            g.setColorAt(1, with_alpha(self._color, 0.0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(c, r * 1.5, r * 1.5)

        bg = mix("#EEF1F5", self._color, self._t)
        p.setBrush(bg)
        p.drawEllipse(c, r, r)
        icon_color = mix(C.TEXT_2, "#FFFFFF", self._t)
        pm = icons.pixmap("power", icon_color.name(), int(r * 0.62))
        p.drawPixmap(int(c.x() - pm.width() / 2), int(c.y() - pm.height() / 2), pm)
        self.end_press_paint(p, active)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


def stat_card(icon_name: str, title: str, value: str, tint: str = C.ACCENT) -> Card:
    card = Card(radius=18, padding=16)
    lay = QHBoxLayout()
    lay.setSpacing(12)
    box = QLabel()
    box.setPixmap(icons.pixmap(icon_name, tint, 22))
    lay.addWidget(box)
    texts = QVBoxLayout()
    texts.setSpacing(2)
    t = QLabel(title)
    t.setFont(font(11))
    t.setStyleSheet(f"color:{C.TEXT_2}")
    v = QLabel(value)
    v.setFont(bold(17))
    v.setStyleSheet(f"color:{C.TEXT}")
    texts.addWidget(t)
    texts.addWidget(v)
    lay.addLayout(texts)
    card.body.addLayout(lay)
    return card


def _reading(value, unit: str, nd: str = "—") -> str:
    """没有真实读数就显示破折号。

    宁可留白，不要补一个看起来像真的数字：PM2.5 / 湿度 / 温度这些量
    只有设备规格里真有对应传感器才有意义，替它编一个值会让人以为设备
    在报数（用户 m26025 看到的假 40W 就是这么来的）。
    """
    if value is None or value == "":
        return nd
    return f"{value}{unit}"


# ================================================================ 灯
class LightHero(QWidget):
    """灯光主卡：整块卡片用当前灯色做渐变背景，亮度和色温用玻璃条叠在上面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = QColor("#FFF1D6")
        self._target = QColor("#FFF1D6")
        self._brightness = 1.0
        self._powered = False
        self._anim = None
        self.setMinimumHeight(288)
        self.setCursor(Qt.ArrowCursor)

    # ---- API
    def set_state(self, color_: str, brightness: int, powered: bool):
        target = QColor(color_)
        self._brightness = max(0.0, min(1.0, brightness / 100.0))
        self._powered = bool(powered)
        self._anim = safe_stop(self._anim)
        if self._color == target:
            self.update()
            return
        start = QColor(self._color)
        # 先把颜色落到目标值，动画只负责视觉过渡；否则没有事件循环时
        # 抓到的永远是初值 #fff1d6
        self._color = target
        self._anim = tween(0.0, 1.0, 420,
                           on_update=lambda t: self._blend(start, t), parent=self)
        self.update()

    def _blend(self, start: QColor, t: float):
        self._color = mix(start, self._target, t)
        self.update()

    # ---- 绘制
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        radius = 26
        hot = QColor(self._color)

        if self._powered:
            # 上段保留灯色亮度（深色字），下段同色系压深（白色大字），两段各有对比
            bright_top = lighten(hot, 0.30)
            bright_bot = lighten(hot, 0.04)
            dark_top = deepen(hot, 0.55)
            dark_bot = deepen(hot, 0.80)
            g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            g.setColorAt(0.0, QColor(bright_top))
            g.setColorAt(0.34, QColor(bright_bot))
            g.setColorAt(0.44, QColor(dark_top))
            g.setColorAt(1.0, QColor(dark_bot))
        else:
            g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            g.setColorAt(0.0, QColor("#4A505C"))
            g.setColorAt(1.0, QColor("#22262E"))

        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

        if self._powered:
            # 右上角灯泡光晕
            c = QPointF(rect.right() - rect.width() * 0.18,
                        rect.top() + rect.height() * 0.18)
            rg = QRadialGradient(c, rect.width() * 0.38)
            glare = QColor("#FFFFFF")
            glare.setAlphaF(0.30 * (0.30 + 0.70 * self._brightness))
            rg.setColorAt(0.0, glare)
            fade = QColor("#FFFFFF")
            fade.setAlphaF(0.0)
            rg.setColorAt(1.0, fade)
            p.setBrush(rg)
            p.drawRoundedRect(rect, radius, radius)


class LightPage(DevicePageBase):
    def __init__(self, win, device_id):
        super().__init__(win, device_id)

        # ---------------- 灯色主卡
        hero_wrap = QWidget()
        hero_wrap.setStyleSheet("background:transparent;")
        hv = QVBoxLayout(hero_wrap)
        hv.setContentsMargins(4, 2, 4, 6)
        hv.setSpacing(10)

        self.hero = LightHero()
        hl = QVBoxLayout(self.hero)
        hl.setContentsMargins(26, 22, 22, 20)
        hl.setSpacing(0)

        top = QHBoxLayout()
        top.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.hero_name = QLabel(self.device.name)
        self.hero_name.setFont(bold(16))
        titles.addWidget(self.hero_name)
        self.hero_room = QLabel(f"{self.device.room} · 灯光")
        self.hero_room.setFont(font(11.5))
        titles.addWidget(self.hero_room)
        top.addLayout(titles)
        top.addStretch()
        self.power_btn = IconButton("power", size=44, icon_size=23,
                                   bg="#FFFFFF", fg=C.TEXT)
        self.power_btn.clicked.connect(self._toggle_power)
        top.addWidget(self.power_btn, 0, Qt.AlignTop)
        hl.addLayout(top)

        hl.addStretch(2)
        self.hero_bright = QLabel("100%")
        self.hero_bright.setFont(bold(78))
        hl.addWidget(self.hero_bright)
        self.hero_hint = QLabel("当前亮度")
        self.hero_hint.setFont(font(11.5))
        hl.addWidget(self.hero_hint)
        hl.addSpacing(6)

        # 卡片底部不再放信息条：「已开启」跟上面的大号亮度重复，
        # 「6500K · 亮度 100%」跟下面的色温/亮度标题行重复，纯噪音。
        hv.addWidget(self.hero)
        self.scroll.body.addWidget(hero_wrap)

        # ---------------- 亮度
        self.bright_title = self.title_row("亮度", "100%")
        self.scroll.body.addWidget(self.bright_title)
        self.bright = GlowSlider(0, 100, float(self.device.get("brightness", 100)),
                                 height=46, fill_colors=("#FFC24B", "#FFE3A3"),
                                 glow_color="#FFC24B")
        self.bright.valueCommit.connect(lambda v: self._set("brightness", int(v)))
        self.scroll.body.addWidget(self.bright)

        # ---------------- 色温
        self.temp_title = self.title_row("色温", "4000K")
        self.scroll.body.addWidget(self.temp_title)
        self.temp = ColorTempSlider(float(self.device.get("color_temp", 4000)))
        self.temp.valueCommit.connect(lambda v: self._set("color_temp", int(v)))
        self.scroll.body.addWidget(self.temp)

        # ---------------- 色彩
        self.scroll.body.addWidget(self.title_row("色彩"))
        sw_card = Card(radius=18, padding=16)
        sw_row = QHBoxLayout()
        sw_row.setSpacing(10)
        self.swatches: list[ColorSwatch] = []
        for col in ("#FFF1D6", "#FFD9A8", "#FF9A5C", "#FF6B6B",
                    "#7C83FF", "#4FA8FF", "#3ED598", "#B98CFF"):
            sw = ColorSwatch(col, selected=(col.lower() ==
                                            str(self.device.get("color", "")).lower()))
            sw.clicked.connect(self._pick_color)
            sw_row.addWidget(sw)
            self.swatches.append(sw)
        sw_row.addStretch()
        sw_card.body.addLayout(sw_row)
        self.scroll.body.addWidget(sw_card)

        # ---------------- 场景模式
        self.scroll.body.addWidget(self.title_row("场景模式"))
        self.scroll.body.addWidget(self.chip_row(
            "选择灯光氛围", ["阅读", "夜灯", "彩虹", "月光", "温馨"],
            str(self.device.get("scene", "")), self._pick_scene))

        # ---------------- 定时
        self.scroll.body.addWidget(self.title_row("定时"))
        self.scroll.body.addWidget(self.chip_row(
            "延时关闭", ["15 分钟", "30 分钟", "1 小时", "2 小时"], "",
            lambda opt: (self.store.schedule_power_off(
                self.device_id, {"15 分钟": 900, "30 分钟": 1800,
                                 "1 小时": 3600, "2 小时": 7200}.get(opt, 900), opt),
                toast(self, f"已设置 {opt}后自动关灯（到点真实执行）"))))
        self.scroll.body.addStretch(1)

        self.on_props_changed()

    # ---------------------------------------------------------- 交互
    def _toggle_power(self):
        self.store.toggle_power(self.device_id)

    def _set(self, prop, value):
        self.store.set_prop(self.device_id, prop, value)

    def _pick_color(self, color_: str):
        self.store.set_props(self.device_id, color=color_, power=True, scene="")
        for sw in self.swatches:
            sw.set_selected(sw._color == color_)

    def _pick_scene(self, scene: str):
        presets = {
            "阅读": dict(brightness=85, color_temp=5200, color="#FFF6E8"),
            "夜灯": dict(brightness=8, color_temp=2700, color="#FF9A5C"),
            "彩虹": dict(brightness=70, color_temp=4500, color="#B98CFF"),
            "月光": dict(brightness=22, color_temp=6500, color="#A8C4FF"),
            "温馨": dict(brightness=58, color_temp=3000, color="#FFD9A8"),
        }
        kv = presets.get(scene, {})
        self.store.set_props(self.device_id, scene=scene, power=True, **kv)
        toast(self, f"已切换到『{scene}』灯光模式")

    # ---------------------------------------------------------- 刷新
    def on_props_changed(self):
        d = self.device
        on = d.powered
        # color 属性常常是色温数字而不是色值，交给 light_color 统一换算
        color = light_color(d.get("color"), d.get("color_temp", 4000))
        bright = int(d.get("brightness", 100))
        kelvin = int(d.get("color_temp", 4000))

        self.hero.set_state(color, bright if on else 0, on)
        self.hero_bright.setText(f"{bright}%" if on else "已关闭")
        self.hero_bright.setStyleSheet(
            f"color:{'#FFFFFF' if on else '#9AA1AC'}")
        # 上半段是亮灯色 → 深色字；下半段压深 → 白色字
        head_color = deepen(QColor(color), 0.68) if on else "#D7DBE2"
        head_soft = deepen(QColor(color), 0.40) if on else "#8B93A0"
        self.hero_name.setStyleSheet(f"color:{head_color}")
        self.hero_room.setStyleSheet(f"color:{head_soft}")
        self.hero_hint.setStyleSheet(
            f"color:{'rgba(255,255,255,0.70)' if on else '#7C8492'}")
        self.power_btn._bg = "#FFFFFF" if on else "#EFF2F6"
        self.power_btn.set_icon("power", C.TEXT if on else C.TEXT_2)

        self.bright.set_value(float(bright), animate=False)
        self.temp.set_value(float(kelvin), animate=False)
        self._set_section_value(self.bright_title, f"{bright}%")
        self._set_section_value(self.temp_title, f"{kelvin}K")
        self.update()

    def _set_section_value(self, row, text: str):
        labels = row.findChildren(QLabel)
        if labels:
            labels[-1].setText(text)

    # 页面背景随灯色晕染一层，别整屏死白
    def paintEvent(self, event):
        super().paintEvent(event)
        d = self.device
        if not d or not d.powered:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        base = light_color(d.get("color"), d.get("color_temp", 4000))
        color = QColor(base)
        color.setAlphaF(0.16)
        clear = QColor(base)
        clear.setAlphaF(0.0)
        g = QRadialGradient(QPointF(self.width() * 0.5, 0), self.width() * 0.75)
        g.setColorAt(0.0, color)
        g.setColorAt(1.0, clear)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRect(self.rect())
        p.end()


class ACPage(DevicePageBase):
    """空调页：一块状态大卡（大号目标温度 + 室内温湿度 + 电源）＋ 模式/风速/更多"""

    MODES = [
        # 文案, 内部值, 图标, (主色, 浅色)
        ("制冷", "cool", "snow", ("#4C8DFF", "#7FD0FF")),
        ("制热", "heat", "sun_heat", ("#FF8A3C", "#FFC06B")),
        ("除湿", "dry", "drop", ("#22C3D6", "#7FE3EE")),
        ("送风", "fan", "wind", ("#2FC25B", "#8BE3A6")),
        ("自动", "auto", "auto_mode", ("#8E72FF", "#BBA6FF")),
    ]

    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        mode_label = str(self.device.get("mode_label", "制冷"))
        self._mode = next((m for m in self.MODES if m[0] == mode_label), self.MODES[0])

        # ---------------- 状态大卡
        hero = Card(radius=28, padding=22)
        hv = QVBoxLayout(hero)
        hv.setSpacing(14)

        top = QHBoxLayout()
        top.setSpacing(12)
        self.mode_icon = QLabel()
        self.mode_icon.setPixmap(icons.pixmap(self._mode[2], self._mode[3][0], 24))
        top.addWidget(self.mode_icon)
        self.mode_label = QLabel(self._mode[0])
        self.mode_label.setFont(bold(14))
        self.mode_label.setStyleSheet(f"color:{C.TEXT}")
        top.addWidget(self.mode_label)
        top.addStretch()

        self.power_btn = IconButton("power", size=42, icon_size=22,
                                   bg="#EFF2F6", fg=C.TEXT_2)
        self.power_btn.clicked.connect(self._toggle_power)
        top.addWidget(self.power_btn)
        hv.addLayout(top)

        self.temp_value = QLabel()
        self.temp_value.setFont(bold(76))
        self.temp_value.setStyleSheet(f"color:{C.TEXT}")
        self.temp_value.setAlignment(Qt.AlignCenter)
        hv.addWidget(self.temp_value)

        steppers = QHBoxLayout()
        steppers.setSpacing(18)
        steppers.addStretch()
        self.minus_btn = IconButton("minus", size=46, icon_size=22,
                                    bg="#F2F5F9", fg=C.TEXT)
        self.minus_btn.clicked.connect(lambda: self._nudge(-1))
        self.plus_btn = IconButton("plus", size=46, icon_size=22,
                                   bg="#F2F5F9", fg=C.TEXT)
        self.plus_btn.clicked.connect(lambda: self._nudge(1))
        self.target_hint = QLabel("目标温度")
        self.target_hint.setFont(font(11.5))
        self.target_hint.setStyleSheet(f"color:{C.TEXT_2}")
        steppers.addWidget(self.minus_btn)
        steppers.addWidget(self.target_hint)
        steppers.addWidget(self.plus_btn)
        steppers.addStretch()
        hv.addLayout(steppers)

        hv.addWidget(self._divider())

        env = QHBoxLayout()
        env.setSpacing(0)
        self.room_temp = self._metric_block(env, "temp", "室内温度")
        self.room_hum = self._metric_block(env, "humidity", "室内湿度")
        hv.addLayout(env)
        self.scroll.body.addWidget(hero)

        # ---------------- 模式
        self.scroll.body.addWidget(self.title_row("运行模式"))
        self.mode_card = Card(radius=22, padding=12)
        modes = QHBoxLayout()
        modes.setSpacing(8)
        self.mode_buttons: list[tuple[str, QWidget]] = []
        for label, value, icon_name, colors in self.MODES:
            btn = self._mode_button(label, icon_name, colors)
            modes.addWidget(btn, 1)
            self.mode_buttons.append((label, btn))
        self.mode_card.body.addLayout(modes)
        self.scroll.body.addWidget(self.mode_card)

        # ---------------- 风速
        self.scroll.body.addWidget(self.title_row("风速"))
        self.fan_card = Card(radius=22, padding=14)
        fans = QHBoxLayout()
        fans.setSpacing(10)
        self.fan_buttons: list[tuple[str, QWidget]] = []
        for label in ("自动", "低", "中", "高"):
            btn = self._option_button(label)
            fans.addWidget(btn, 1)
            self.fan_buttons.append((label, btn))
        self.fan_card.body.addLayout(fans)
        self.scroll.body.addWidget(self.fan_card)

        # ---------------- 更多
        self.scroll.body.addWidget(self.title_row("更多"))
        self.swing_row = self.row_switch("上下摆风", "导风板自动摆动送风",
                                         bool(self.device.get("swing")),
                                         lambda v: self._set("swing", v), "fan")
        self.sleep_row = self.row_switch("睡眠模式", "静音运行 · 温度自动微调",
                                         bool(self.device.get("sleep")),
                                         lambda v: self._set("sleep", v), "moon",
                                         accent=C.PURPLE)
        self.eco_row = self.row_switch("节能模式", "限制功率，制冷更省电",
                                       bool(self.device.get("eco", False)),
                                       lambda v: self._set("eco", v), "leaf",
                                       accent=C.GREEN)
        for w in (self.swing_row, self.sleep_row, self.eco_row):
            self.scroll.body.addWidget(w)
        self.scroll.body.addStretch(1)

        self.on_props_changed()

    # ------------------------------------------------------------ 小组件
    def _divider(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(1)
        w.setStyleSheet(f"background:{C.DIVIDER};")
        return w

    def _metric_block(self, lay, icon_name: str, caption: str) -> QLabel:
        box = QVBoxLayout()
        box.setSpacing(2)
        head = QHBoxLayout()
        head.setSpacing(6)
        ico = QLabel()
        ico.setPixmap(icons.pixmap(icon_name, C.TEXT_3, 15))
        head.addWidget(ico)
        cap = QLabel(caption)
        cap.setFont(font(11))
        cap.setStyleSheet(f"color:{C.TEXT_3}")
        head.addWidget(cap)
        head.addStretch()
        box.addLayout(head)
        value = QLabel("--")
        value.setFont(bold(18))
        value.setStyleSheet(f"color:{C.TEXT}")
        value.setAlignment(Qt.AlignCenter)
        box.addWidget(value)
        lay.addLayout(box, 1)
        return value

    def _mode_button(self, label: str, icon_name: str, colors) -> QWidget:
        btn = QWidget()
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedHeight(66)
        btn._picked = False
        box = QVBoxLayout(btn)
        box.setContentsMargins(0, 8, 0, 8)
        box.setSpacing(4)
        ico = QLabel()
        ico.setPixmap(icons.pixmap(icon_name, C.TEXT_2, 22))
        ico.setAlignment(Qt.AlignCenter)
        box.addWidget(ico)
        text = QLabel(label)
        text.setFont(medium(11.5))
        text.setStyleSheet(f"color:{C.TEXT_2}")
        text.setAlignment(Qt.AlignCenter)
        box.addWidget(text)
        btn._icon, btn._text, btn._colors = ico, text, colors
        btn.paintEvent = lambda e, b=btn: self._paint_mode(b)
        btn.mousePressEvent = lambda e, lb=label: self._pick_mode(lb)
        return btn

    @staticmethod
    def _paint_mode(btn):
        p = QPainter(btn)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, btn.width(), btn.height())
        if btn._picked:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(btn._colors[1]).lighter(160))
            p.drawRoundedRect(r, 18, 18)
        p.end()

    def _option_button(self, label: str) -> QWidget:
        btn = QWidget()
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedHeight(42)
        btn._picked = False
        lab = QLabel(label)
        lab.setFont(medium(13))
        lab.setAlignment(Qt.AlignCenter)
        btn._lab = lab
        lay = QVBoxLayout(btn)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(lab)
        btn.paintEvent = lambda e, b=btn: self._paint_option(b)
        btn.mousePressEvent = lambda e, lb=label: self._pick_fan(lb)
        return btn

    @staticmethod
    def _paint_option(btn):
        p = QPainter(btn)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, btn.width(), btn.height())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#3478F6") if btn._picked else QColor("#F2F5F9"))
        p.drawRoundedRect(r, 14, 14)
        btn._lab.setStyleSheet(
            f"color:{'#FFFFFF' if btn._picked else C.TEXT}"
            if btn._picked else f"color:{C.TEXT}")
        p.end()

    # ------------------------------------------------------------ 交互
    def _set(self, prop, value):
        self.store.set_props(self.device_id, **{prop: value})

    def _nudge(self, delta: float):
        cur = float(self.device.get("target_temp", 26))
        target = max(16.0, min(30.0, cur + delta))
        if target != cur:
            self.store.set_props(self.device_id, target_temp=target, power=True)

    def _toggle_power(self):
        self.store.toggle_power(self.device_id)

    def _pick_mode(self, label: str):
        m = next((x for x in self.MODES if x[0] == label), self.MODES[0])
        self.store.set_props(self.device_id, mode=m[1], mode_label=m[0], power=True)

    def _pick_fan(self, label: str):
        mapping = {"自动": "auto", "低": "low", "中": "mid", "高": "high"}
        self.store.set_props(self.device_id, fan=mapping.get(label, "mid"), power=True)

    # ------------------------------------------------------------ 刷新
    def on_props_changed(self):
        d = self.device
        on = bool(d.powered)
        mode_label = str(d.get("mode_label", "制冷"))
        self._mode = next((m for m in self.MODES if m[0] == mode_label), self.MODES[0])
        self.mode_icon.setPixmap(
            icons.pixmap(self._mode[2], self._mode[3][0] if on else C.TEXT_3, 24))
        self.mode_label.setText(self._mode[0] if on else "已关闭")
        self.temp_value.setText(f"{float(d.get('target_temp', 26)):.0f}°")
        self.temp_value.setStyleSheet(f"color:{C.TEXT if on else C.TEXT_3}")
        self.power_btn.set_icon("power", C.ACCENT if on else C.TEXT_2)
        self.power_btn._bg = "#E8F0FF" if on else "#EFF2F6"
        self.power_btn.update()

        for label, btn in self.mode_buttons:
            btn._picked = on and label == self._mode[0]
            btn._icon.setPixmap(icons.pixmap(
                next(m[2] for m in self.MODES if m[0] == label),
                self._mode[3][0] if btn._picked else C.TEXT_2, 22))
            btn._text.setStyleSheet(
                f"color:{self._mode[3][0] if btn._picked else C.TEXT_2}")
            btn.update()

        fan_label = {"low": "低", "mid": "中", "high": "高", "auto": "自动"}.get(
            str(d.get("fan", "mid")), "中")
        for label, btn in self.fan_buttons:
            btn._picked = on and label == fan_label
            btn.update()

        # 室内环境：优先同房间传感器，其次空调自身读数
        temp = d.get("temperature")
        hum = d.get("humidity")
        for sd in self.store.devices.values():
            if sd.kind == DeviceKind.SENSOR and sd.room == d.room \
                    and sd.get("temperature") is not None:
                temp = sd.get("temperature")
                hum = sd.get("humidity") or hum
                break
        self.room_temp.setText(f"{float(temp):.1f}°" if temp is not None else "--")
        self.room_hum.setText(f"{float(hum):.0f}%" if hum is not None else "--")


# ================================================================ 扫地机
class VacuumPage(DevicePageBase):
    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        top = Card(radius=26, padding=18)
        row = QHBoxLayout()
        row.setSpacing(18)
        self.map = VacuumMap()
        self.map.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        row.addWidget(self.map, 1)

        side = QVBoxLayout()
        side.setSpacing(14)
        self.battery = RingGauge(int(self.device.get("battery", 80)), 100,
                                 size=118, colors=(C.GREEN, "#8BE3A6"),
                                 label="剩余电量", big_size=24)
        side.addWidget(self.battery, alignment=Qt.AlignCenter)
        self.status = QLabel("待机中")
        self.status.setFont(medium(13))
        self.status.setStyleSheet(f"color:{C.TEXT_2}")
        self.status.setAlignment(Qt.AlignCenter)
        side.addWidget(self.status)
        self.progress = QLabel("已清扫 0%")
        self.progress.setFont(font(11.5))
        self.progress.setStyleSheet(f"color:{C.TEXT_3}")
        self.progress.setAlignment(Qt.AlignCenter)
        side.addWidget(self.progress)
        side.addStretch()
        row.addLayout(side)
        top.body.addLayout(row)
        self.scroll.body.addWidget(top)

        # 控制按钮
        ctrl = QHBoxLayout()
        ctrl.setSpacing(12)
        self.main_btn = PressButton("开始清扫", bg=C.ACCENT, height=52)
        self.main_btn.clicked.connect(self._main_action)
        dock_btn = PressButton("回 充", bg="#EFF1F5", fg=C.TEXT, height=52)
        dock_btn.clicked.connect(lambda: self._set_state("charging", "回家充电中"))
        spot_btn = PressButton("局部清扫", bg="#EFF1F5", fg=C.TEXT, height=52)
        spot_btn.clicked.connect(lambda: (self._set_state("cleaning", "局部清扫中"),
                                          toast(self, "开始局部清扫")))
        ctrl.addWidget(self.main_btn, 2)
        ctrl.addWidget(dock_btn, 1)
        ctrl.addWidget(spot_btn, 1)
        self.scroll.body.addLayout(ctrl)

        # 模式
        self.scroll.body.addWidget(self.title_row("清扫模式"))
        self.scroll.body.addWidget(self.chip_row(
            "清洁方式", ["扫地", "拖地", "扫拖"],
            {"sweep": "扫地", "mop": "拖地", "sweep_mop": "扫拖"}.get(
                str(self.device.get("mode", "sweep_mop")), "扫拖"),
            self._pick_mode))
        self.scroll.body.addWidget(self.chip_row(
            "吸力", ["安静", "标准", "强力", "全速"],
            {"silent": "安静", "standard": "标准", "strong": "强力", "max": "全速"}.get(
                str(self.device.get("suction", "standard")), "标准"),
            self._pick_suction, accent=C.CYAN))

        # 状态
        self.scroll.body.addWidget(self.title_row("耗材状态"))
        self.scroll.body.addWidget(self.row_nav("尘盒", "剩余 68%", "vacuum",
                                                on_click=lambda: toast(self, "尘盒剩余容量 68%")))
        self.scroll.body.addWidget(self.row_nav("水箱", "剩余 55%", "water",
                                                on_click=lambda: toast(self, "水箱剩余水量 55%")))
        self.scroll.body.addWidget(self.row_nav("边刷 / 滤芯", "状态良好", "refresh",
                                                on_click=lambda: toast(self, "耗材状态良好")))

        self.on_props_changed()

    def _main_action(self):
        d = self.device
        state = d.get("state", "idle")
        if state == "cleaning":
            self._set_state("paused", "已暂停")
        else:
            self._set_state("cleaning", "全屋清扫中")
            self.store.add_message("扫地机器人", "开始全屋清扫", "vacuum", C.CYAN)

    def _set_state(self, state: str, label: str):
        kv = {"state": state}
        if state == "cleaning" and self.device.get("state") != "paused":
            kv["progress"] = 0
        self.store.set_props(self.device_id, **kv)
        self.status.setText(label)

    def _pick_mode(self, label: str):
        mapping = {"扫地": "sweep", "拖地": "mop", "扫拖": "sweep_mop"}
        self.store.set_props(self.device_id, mode=mapping.get(label, "sweep_mop"))

    def _pick_suction(self, label: str):
        mapping = {"安静": "silent", "标准": "standard", "强力": "strong", "全速": "max"}
        self.store.set_props(self.device_id, suction=mapping.get(label, "standard"))

    def on_props_changed(self):
        d = self.device
        state = d.get("state", "idle")
        prog = float(d.get("progress", 0))
        self.battery.set_value(float(d.get("battery", 80)))
        self.map.set_cleaning(state == "cleaning", prog)
        self.progress.setText(f"已清扫 {int(prog)}%")
        self.main_btn.set_text({"cleaning": "暂停清扫", "paused": "继续清扫",
                                "charging": "回充中"}.get(state, "开始清扫"))
        self.status.setText({"cleaning": "全屋清扫中", "paused": "已暂停",
                             "charging": "充电中", "docked": "待机"}.get(state, "待机"))


# ================================================================ 净化器
class PurifierPage(DevicePageBase):
    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        card = Card(radius=26, padding=22)
        v = QVBoxLayout(card)
        v.setSpacing(6)
        # 没有颗粒物传感器的型号不画假读数：起始值取真值，没有就 0 并说明
        has_pm = "pm25" in self.device.props
        self.gauge = RingGauge(int(self.device.get("pm25", 0)), 150, size=210,
                               thickness=16, colors=(C.GREEN, "#8BE3A6"),
                               unit="", label="PM2.5", big_size=42)
        v.addWidget(self.gauge, alignment=Qt.AlignCenter)
        self.aqi = QLabel("空气质量：优" if has_pm else "这台设备没有颗粒物传感器")
        self.aqi.setFont(bold(15))
        self.aqi.setStyleSheet(f"color:{C.GREEN if has_pm else C.TEXT_2}")
        self.aqi.setAlignment(Qt.AlignCenter)
        v.addWidget(self.aqi)
        self.scroll.body.addWidget(card)

        self.power_btn = PressButton("关闭净化器" if self.device.powered else "开启净化器",
                                     bg=C.GREEN, height=46)
        self.power_btn.clicked.connect(self._toggle_power)
        self.scroll.body.addWidget(self.power_btn)

        self.scroll.body.addWidget(self.title_row("运行模式"))
        self.scroll.body.addWidget(self.chip_row(
            "模式", ["自动", "睡眠", "最爱"],
            {"auto": "自动", "sleep": "睡眠", "favorite": "最爱"}.get(
                str(self.device.get("mode", "auto")), "自动"),
            self._pick_mode, accent=C.GREEN))

        self.level_title = self.title_row("风速档位")
        self.scroll.body.addWidget(self.level_title)
        self.level = GlowSlider(1, 3, float(self.device.get("level", 2)), height=44,
                                fill_colors=(C.GREEN, "#8BE3A6"), glow_color=C.GREEN)
        self.level.valueCommit.connect(lambda v: self.store.set_prop(
            self.device_id, "level", max(1, min(3, round(v)))))
        self.scroll.body.addWidget(self.level)

        self.scroll.body.addWidget(self.title_row("环境信息"))
        stats = QHBoxLayout()
        stats.setSpacing(14)
        self.s_temp = stat_card("temp", "温度", "25.6°", C.ORANGE)
        self.s_hum = stat_card("humidity", "湿度", "47%", C.ACCENT)
        self.s_filter = stat_card("leaf", "滤芯寿命", "78%", C.GREEN)
        for w in (self.s_temp, self.s_hum, self.s_filter):
            stats.addWidget(w)
        self.scroll.body.addLayout(stats)
        self.on_props_changed()

    def _toggle_power(self):
        on = self.store.toggle_power(self.device_id)
        self.power_btn.set_text("关闭净化器" if on else "开启净化器")

    def _pick_mode(self, label: str):
        mapping = {"自动": "auto", "睡眠": "sleep", "最爱": "favorite"}
        self.store.set_props(self.device_id, mode=mapping.get(label, "auto"), power=True)

    def on_props_changed(self):
        d = self.device
        if "pm25" not in d.props:
            # 没有颗粒物传感：表盘留空，读数不编
            self.gauge.set_value(0.0)
            self.aqi.setText("这台设备没有颗粒物传感器")
            self.aqi.setStyleSheet(f"color:{C.TEXT_2}")
        else:
            pm = int(d.props["pm25"])
            colors = (C.GREEN, "#8BE3A6") if pm < 35 else \
                     (C.ORANGE, "#FFC06B") if pm < 75 else (C.RED, "#FF8A8C")
            self.gauge.set_colors(colors)
            self.gauge.set_value(float(pm))
            self.aqi.setText("空气质量：优" if pm < 35 else
                             "空气质量：良" if pm < 75 else "空气质量：轻度污染")
            self.aqi.setStyleSheet(f"color:{colors[0]}")
        self.level.set_value(float(d.get("level", 2)), animate=False)
        self._set_value(self.level_title, {1: "一档", 2: "二档", 3: "三档"}.get(
            int(d.get("level", 2)), ""))
        self.s_temp.findChildren(QLabel)[-1].setText(_reading(d.get("temperature"), "°"))
        self.s_hum.findChildren(QLabel)[-1].setText(_reading(d.get("humidity"), "%"))
        self.s_filter.findChildren(QLabel)[-1].setText(_reading(d.get("filter_life"), "%"))

    def _set_value(self, row, text: str):
        labels = row.findChildren(QLabel)
        if labels:
            labels[-1].setText(text)


# ================================================================ 加湿器
class HumidifierPage(DevicePageBase):
    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        card = Card(radius=26, padding=20)
        row = QHBoxLayout()
        row.setSpacing(22)
        self.tank = WaveTank()
        row.addWidget(self.tank)
        side = QVBoxLayout()
        side.setSpacing(6)
        self.hum_value = QLabel(_reading(self.device.get("humidity"), "%"))
        self.hum_value.setFont(bold(44))
        self.hum_value.setStyleSheet(f"color:{C.TEXT}")
        side.addWidget(self.hum_value)
        cap = QLabel("当前湿度")
        cap.setFont(font(12))
        cap.setStyleSheet(f"color:{C.TEXT_2}")
        side.addWidget(cap)
        self.target_lab = QLabel(f"目标湿度 {int(self.device.get('target_humidity', 60))}%")
        self.target_lab.setFont(medium(13))
        self.target_lab.setStyleSheet(f"color:{C.ACCENT}")
        side.addWidget(self.target_lab)
        side.addStretch()
        row.addLayout(side)
        card.body.addLayout(row)
        self.scroll.body.addWidget(card)

        self.power_btn = PressButton("关闭加湿器" if self.device.powered else "开启加湿器",
                                     bg="#4FA8FF", height=46)
        self.power_btn.clicked.connect(self._toggle_power)
        self.scroll.body.addWidget(self.power_btn)

        self.scroll.body.addWidget(self.title_row("目标湿度"))
        self.target = GlowSlider(30, 80, float(self.device.get("target_humidity", 60)),
                                 height=46, fill_colors=("#4FA8FF", "#9FD3FF"),
                                 glow_color="#4FA8FF")
        self.target.valueCommit.connect(lambda v: self.store.set_props(
            self.device_id, target_humidity=int(v), power=True))
        self.scroll.body.addWidget(self.target)

        self.scroll.body.addWidget(self.title_row("雾量"))
        self.scroll.body.addWidget(self.chip_row(
            "雾量档位", ["一档", "二档", "三档"],
            {1: "一档", 2: "二档", 3: "三档"}.get(int(self.device.get("mist", 2)), "二档"),
            lambda opt: self.store.set_props(
                self.device_id, mist={"一档": 1, "二档": 2, "三档": 3}[opt], power=True)))

        self.scroll.body.addWidget(self.title_row("更多"))
        self.scroll.body.addWidget(self.row_switch("恒湿模式", "达到目标湿度自动待机",
                                                   bool(self.device.get("constant", True)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "constant", v),
                                                   "humidity", accent="#4FA8FF"))
        self.scroll.body.addWidget(self.row_switch("防菌模式", "银离子抗菌 · 定期风干",
                                                   bool(self.device.get("sterile", False)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "sterile", v),
                                                   "shield", accent=C.GREEN))
        self.scroll.body.addWidget(self.row_nav("水箱水位", _reading(self.device.get('water'), "%"),
                                                "water", on_click=lambda: toast(
                                                    self, f"水箱剩余 {_reading(self.device.get('water'), '%')}")))
        self.on_props_changed()

    def _toggle_power(self):
        on = self.store.toggle_power(self.device_id)
        self.power_btn.set_text("关闭加湿器" if on else "开启加湿器")

    def on_props_changed(self):
        d = self.device
        self.hum_value.setText(_reading(d.get("humidity"), "%"))
        self.target_lab.setText(f"目标湿度 {int(d.get('target_humidity', 60))}%")
        self.tank.set_level(float(d.get("water", 60)) / 100.0)
        self.target.set_value(float(d.get("target_humidity", 60)), animate=False)
        self.power_btn.set_text("关闭加湿器" if d.powered else "开启加湿器")


# ================================================================ 风扇
class FanPage(DevicePageBase):
    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        card = Card(radius=26, padding=22)
        v = QVBoxLayout(card)
        v.setSpacing(8)
        self.fan = FanBlades(size=226)
        v.addWidget(self.fan, alignment=Qt.AlignCenter)
        self.level_lab = QLabel(f"{int(self.device.get('level', 3))} 档风速")
        self.level_lab.setFont(bold(17))
        self.level_lab.setStyleSheet(f"color:{C.TEXT}")
        self.level_lab.setAlignment(Qt.AlignCenter)
        v.addWidget(self.level_lab)
        self.scroll.body.addWidget(card)

        self.power_btn = PressButton("关闭风扇" if self.device.powered else "开启风扇",
                                     bg=C.PURPLE, height=46)
        self.power_btn.clicked.connect(self._toggle_power)
        self.scroll.body.addWidget(self.power_btn)

        self.scroll.body.addWidget(self.title_row("风速"))
        self.level = GlowSlider(1, 10, float(self.device.get("level", 3)), height=46,
                                fill_colors=(C.PURPLE, "#BBA6FF"), glow_color=C.PURPLE)
        self.level.valueCommit.connect(lambda v: self.store.set_props(
            self.device_id, level=max(1, min(10, round(v))), power=True))
        self.scroll.body.addWidget(self.level)

        self.scroll.body.addWidget(self.title_row("风类"))
        self.scroll.body.addWidget(self.chip_row(
            "风类模式", ["正常风", "自然风", "睡眠风"],
            {"normal": "正常风", "natural": "自然风", "sleep": "睡眠风"}.get(
                str(self.device.get("mode", "normal")), "正常风"),
            self._pick_mode, accent=C.PURPLE))

        self.scroll.body.addWidget(self.title_row("更多"))
        self.swing_row = self.row_switch("左右摇头", "120° 广角送风",
                                         bool(self.device.get("swing")),
                                         lambda v: (self.store.set_props(
                                             self.device_id, swing=v, power=True),
                                             self.fan.set_swing(v)),
                                         "fan", accent=C.PURPLE)
        self.scroll.body.addWidget(self.swing_row)
        self.scroll.body.addWidget(self.chip_row(
            "定时关闭", ["1 小时", "2 小时", "4 小时", "8 小时"], "",
            lambda opt: (self.store.schedule_power_off(
                self.device_id, {"1 小时": 3600, "2 小时": 7200,
                                 "4 小时": 14400, "8 小时": 28800}.get(opt, 3600), opt),
                toast(self, f"风扇将在{opt}后自动关闭（到点真实执行）"))))
        self.on_props_changed()

    def _toggle_power(self):
        on = self.store.toggle_power(self.device_id)
        self.power_btn.set_text("关闭风扇" if on else "开启风扇")

    def _pick_mode(self, label: str):
        mapping = {"正常风": "normal", "自然风": "natural", "睡眠风": "sleep"}
        self.store.set_props(self.device_id, mode=mapping.get(label, "normal"), power=True)

    def on_props_changed(self):
        d = self.device
        level = int(d.get("level", 3))
        on = d.powered
        self.fan.set_speed(level if on else 0)
        self.fan.set_swing(bool(d.get("swing")) and on)
        self.level_lab.setText(f"{level} 档风速" if on else "已关闭")
        self.level.set_value(float(level), animate=False)
        self.power_btn.set_text("关闭风扇" if on else "开启风扇")


# ================================================================ 窗帘
class CurtainPage(DevicePageBase):
    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        card = Card(radius=26, padding=20)
        self.view = CurtainView()
        card.body.addWidget(self.view)
        self.scroll.body.addWidget(card)

        self.pct_title = self.title_row("开合比例")
        self.scroll.body.addWidget(self.pct_title)
        self.slider = GlowSlider(0, 100, float(self.device.get("open", 0)), height=48,
                                 fill_colors=("#FF8A1F", "#FFC06B"), glow_color="#FF8A1F")
        self.slider.valueCommit.connect(lambda v: self.store.set_prop(
            self.device_id, "open", int(v)))
        self.scroll.body.addWidget(self.slider)

        btns = QHBoxLayout()
        btns.setSpacing(12)
        for label, val in (("全部打开", 100), ("一半", 50), ("全部关闭", 0)):
            b = PressButton(label, bg="#EFF1F5", fg=C.TEXT, height=48)
            b.clicked.connect(lambda _=False, v=val: self._move(v))
            btns.addWidget(b)
        self.scroll.body.addLayout(btns)

        self.scroll.body.addWidget(self.title_row("智能联动"))
        self.scroll.body.addWidget(self.row_switch("光感自动开合", "日出打开 · 日落关闭",
                                                   bool(self.device.get("auto_light", True)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "auto_light", v),
                                                   "sun", accent=C.ORANGE))
        self.scroll.body.addWidget(self.row_switch("轻推启动", "手动轻拉窗帘自动完成开合",
                                                   bool(self.device.get("touch", True)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "touch", v),
                                                   "hand", accent=C.ACCENT))
        self.on_props_changed()

    def _move(self, value: int):
        self.store.set_prop(self.device_id, "open", value)

    def on_props_changed(self):
        d = self.device
        val = float(d.get("open", 0))
        self.view.set_open(val)
        self.slider.set_value(val, animate=False)
        self._set_title_value(f"{int(val)}%")

    def _set_title_value(self, text: str):
        labels = self.pct_title.findChildren(QLabel)
        if labels:
            labels[-1].setText(text)


# ================================================================ 插座
def _sensor_metric(p: dict):
    """规格属性 → 环境指标名；非环境属性返回 None"""
    desc = (p.get("desc") or "").lower()
    typ = (p.get("type") or "").lower()
    if typ == "temperature" or desc == "temperature":
        return "temperature"
    if "humidity" in desc or "humidity" in typ:
        return "humidity"
    if ("occupancy" in desc and "status" in desc) or "occupancy" in typ:
        return "occupancy"
    if typ == "illumination" or desc == "illumination":
        return "illumination"
    if ("battery" in desc and "level" in desc) or "battery-level" in typ:
        return "battery"
    return None


class SensorPage(DevicePageBase):
    """传感器页：完全按官方 miot-spec 能力渲染——
    温湿度计显示温度/湿度/电量 + 体感舒适度 + 温湿度曲线；
    人在传感器显示存在状态/光照/电量 + 存在状态与光照曲线。
    所有数据来自小米云端真实数据，规格里没有的指标一律不显示。"""

    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        self.bridge = getattr(self.win, "bridge", None)
        self._cloud_hist: dict[str, tuple] = {}       # metric_key → (times, values)
        self._sections: dict[str, tuple] = {}         # metric_key → (title_row, card, chart, kind)
        self._cards: dict[str, tuple] = {}            # metric → (icon_lab, value_lab)
        self._comfort_title = None

        # ---- 1. 规格能力：该设备真实存在的指标坐标 ----
        self._spec: dict[str, dict] = {}
        model = self.device.props.get("model", "")
        if self.bridge is not None and model:
            try:
                for svc in self.bridge.spec_controls(model):
                    for p in svc.get("props", []):
                        m = _sensor_metric(p)
                        if m and m not in self._spec:
                            self._spec[m] = {"siid": svc["siid"], "piid": p["piid"],
                                             "prop": p}
            except Exception:                          # noqa: BLE001
                pass

        def has_metric(m: str) -> bool:
            # 规格可用时以规格为准（人在传感器云端快照里的温湿度不算数）；
            # 规格不可用时退回本地 props 判断
            if self._spec:
                return m in self._spec
            return self._val(m) is not None

        has_temp, has_hum = has_metric("temperature"), has_metric("humidity")
        has_occ, has_lux = has_metric("occupancy"), has_metric("illumination")
        has_bat = has_metric("battery")

        # ---- 2. 顶部状态卡（只显示真实存在的指标）----
        top = QHBoxLayout()
        top.setSpacing(14)

        def add_card(metric, icon_name, title, fmt, tint):
            card, icon_lab, val_lab = self._make_card(
                icon_name, title, fmt(self._val(metric)), tint)
            top.addWidget(card)
            self._cards[metric] = (icon_lab, val_lab)

        if has_temp:
            add_card("temperature", "temp", "温度",
                     lambda v: f"{v}°" if v is not None else "--", C.ORANGE)
        if has_hum:
            add_card("humidity", "humidity", "湿度",
                     lambda v: f"{v}%" if v is not None else "--", C.ACCENT)
        if has_occ:
            add_card("occupancy", "people", "存在状态", self._occ_text, C.GREEN)
        if has_lux:
            add_card("illumination", "sun", "光照",
                     lambda v: f"{float(v):g} lx" if v is not None else "--", C.ORANGE)
        if has_bat:
            add_card("battery", "battery", "电量",
                     lambda v: f"{v}%" if v is not None else "--", C.GREEN)
        if self._cards:
            self.scroll.body.addLayout(top)

        # ---- 3. 体感舒适度（仅温湿度计）----
        if has_temp and has_hum:
            comfort = Card(radius=20, padding=18)
            row = QHBoxLayout()
            icon = QLabel()
            icon.setPixmap(icons.pixmap("leaf", C.GREEN, 26))
            row.addWidget(icon)
            self._comfort_title = QLabel("体感舒适度：舒适")
            self._comfort_title.setFont(bold(14))
            self._comfort_title.setStyleSheet(f"color:{C.TEXT}")
            self._comfort_sub = QLabel("温湿度适宜，适合居家休息")
            self._comfort_sub.setFont(font(11.5))
            self._comfort_sub.setStyleSheet(f"color:{C.TEXT_2}")
            texts = QVBoxLayout()
            texts.setSpacing(2)
            texts.addWidget(self._comfort_title)
            texts.addWidget(self._comfort_sub)
            row.addLayout(texts)
            comfort.body.addLayout(row)
            self.scroll.body.addWidget(comfort)

        # ---- 4. 趋势曲线（规格驱动 + 云端历史）----
        def add_section(metric_key, title, unit, color, kind):
            tr = self.title_row(title)
            self.scroll.body.addWidget(tr)
            card = Card(radius=20, padding=14)
            chart = TrendChart(unit, color)
            card.body.addWidget(chart)
            self.scroll.body.addWidget(card)
            self._sections[metric_key] = (tr, card, chart, kind)
            if kind in ("occ", "lux"):
                tr.setVisible(False)          # 拉到云端数据前不显示，避免空占位误导
                card.setVisible(False)

        if has_temp:
            add_section("temperature", "温度趋势", "°", C.ORANGE, "env")
        if has_hum:
            add_section("humidity", "湿度趋势", "%", C.ACCENT, "env")
        if has_occ:
            c = self._spec["occupancy"]
            add_section(f"{c['siid']}.{c['piid']}", "存在状态趋势", "", C.GREEN, "occ")
        if has_lux:
            c = self._spec["illumination"]
            add_section(f"{c['siid']}.{c['piid']}", "光照趋势", "lx", C.ORANGE, "lux")

        self.scroll.body.addWidget(self.title_row("设备信息"))
        self.scroll.body.addWidget(self.row_nav("数据来源", "小米云历史接口", "chart",
                                                on_click=lambda: toast(self, "曲线直接来自小米云历史数据（get_user_device_data），与米家 App 同源")))
        self.on_props_changed()
        self._sync_charts()
        self.store.env_changed.connect(self._sync_charts)

        # ---- 5. 云端实数据（历史 + 当前属性）----
        if self.bridge is not None and self.device.props.get("did"):
            self.bridge.metric_history_ready.connect(self._on_metric_history)
            self.bridge.metric_props_ready.connect(self._on_metric_props)
            if self._spec:
                for m in ("temperature", "humidity"):
                    if m in self._spec:
                        self.bridge.fetch_metric_history(self.device_id, m, hours=24)
            else:  # 规格不可用时的兜底：本地确认有温湿度才拉
                for m in ("temperature", "humidity"):
                    if self._val(m) is not None:
                        self.bridge.fetch_metric_history(self.device_id, m, hours=24)
            for m in ("occupancy", "illumination"):
                c = self._spec.get(m)
                if c:
                    self.bridge.fetch_metric_history(
                        self.device_id, f"{c['siid']}.{c['piid']}", hours=24)
            coords = [(c["siid"], c["piid"]) for c in self._spec.values()]
            if coords:
                self.bridge.fetch_metric_props(self.device_id, coords)

    # ---------------------------------------------------------- 辅助
    @staticmethod
    def _make_card(icon_name: str, title: str, value: str, tint: str) -> tuple:
        card = Card(radius=18, padding=16)
        lay = QHBoxLayout()
        lay.setSpacing(12)
        box = QLabel()
        box.setPixmap(icons.pixmap(icon_name, tint, 22))
        lay.addWidget(box)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        t = QLabel(title)
        t.setFont(font(11))
        t.setStyleSheet(f"color:{C.TEXT_2}")
        v = QLabel(value)
        v.setFont(bold(17))
        v.setStyleSheet(f"color:{C.TEXT}")
        texts.addWidget(t)
        texts.addWidget(v)
        lay.addLayout(texts)
        card.body.addLayout(lay)
        return card, box, v

    def _val(self, metric: str):
        """先语义键（temperature/humidity/battery），再规格坐标键（siid.piid）"""
        d = self.device
        v = d.props.get(metric)
        if v is None and metric in self._spec:
            c = self._spec[metric]
            v = d.props.get(f"{c['siid']}.{c['piid']}")
        return v

    def _occ_text(self, v) -> str:
        if v is None:
            return "--"
        prop = self._spec.get("occupancy", {}).get("prop") or {}
        for it in prop.get("list") or []:
            if str(it.get("value")) == str(v):
                return it.get("comment") or it.get("description") or str(v)
        try:
            return "有人" if float(v) > 0 else "无人"
        except (TypeError, ValueError):
            return str(v)

    # ---------------------------------------------------------- 数据
    def _on_metric_history(self, did: str, key: str, series):
        if did != self.device_id:
            return
        times, values = series
        if key in ("temperature", "humidity") and values:
            scaled = self.bridge._scale_series(self._val(key), list(zip(times, values)))
            times = [p[0] for p in scaled]
            values = [p[1] for p in scaled]
        section = self._sections.get(key)
        if section and section[3] == "occ":
            values = [1.0 if float(v) > 0 else 0.0 for v in values]
        self._cloud_hist[key] = (times, values)
        if section:
            tr, card, _chart, kind = section
            if kind in ("occ", "lux"):
                show = len(values) >= 2
                tr.setVisible(show)
                card.setVisible(show)
        self._sync_charts()

    def _on_metric_props(self, did: str, out: dict):
        if did != self.device_id or not out:
            return
        self.on_props_changed()

    def _sync_charts(self):
        for key, (_, _, chart, kind) in self._sections.items():
            cloud = self._cloud_hist.get(key)
            if cloud and len(cloud[1]) >= 2:
                chart.set_data(cloud[0], cloud[1])
            elif kind == "env":
                ts, tv = self.store.device_series(self.device_id, key)
                chart.set_data(ts, tv)

    def on_props_changed(self):
        if "temperature" in self._cards:
            v = self._val("temperature")
            self._cards["temperature"][1].setText(f"{v}°" if v is not None else "--")
        if "humidity" in self._cards:
            v = self._val("humidity")
            self._cards["humidity"][1].setText(f"{v}%" if v is not None else "--")
        if "battery" in self._cards:
            v = self._val("battery")
            self._cards["battery"][1].setText(f"{v}%" if v is not None else "--")
        if "occupancy" in self._cards:
            v = self._val("occupancy")
            self._cards["occupancy"][1].setText(self._occ_text(v))
            on = False
            try:
                on = float(v) > 0
            except (TypeError, ValueError):
                pass
            self._cards["occupancy"][0].setPixmap(
                icons.pixmap("people", C.GREEN if on else C.TEXT_3, 22))
        if "illumination" in self._cards:
            v = self._val("illumination")
            try:
                self._cards["illumination"][1].setText(f"{float(v):g} lx")
            except (TypeError, ValueError):
                self._cards["illumination"][1].setText("--")
        if self._comfort_title is not None:
            self._update_comfort()

    def _update_comfort(self):
        try:
            t = float(self._val("temperature"))
            h = float(self._val("humidity"))
            if 20 <= t <= 26 and 40 <= h <= 60:
                title, sub, col = "体感舒适度：舒适", "温湿度适宜，适合居家休息", C.GREEN
            elif t > 28:
                title, sub, col = "体感舒适度：偏热", "建议开启空调或风扇降温", C.ORANGE
            elif t < 18:
                title, sub, col = "体感舒适度：偏冷", "注意保暖或开启制热", C.ACCENT
            elif h > 65:
                title, sub, col = "体感舒适度：偏湿", "可开启除湿或加湿调节", C.ACCENT
            elif h < 35:
                title, sub, col = "体感舒适度：偏干", "建议开启加湿器", C.ORANGE
            else:
                title, sub, col = "体感舒适度：尚可", "温湿度接近舒适区间", C.TEXT_2
            self._comfort_title.setText(title)
            # col 一直在算却没人用 —— 舒适度标题本来就该按状态变色
            self._comfort_title.setStyleSheet(f"color:{col}")
            self._comfort_sub.setText(sub)
        except (TypeError, ValueError):
            pass


# ================================================================ 门锁
class LockPage(DevicePageBase):
    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        card = Card(radius=26, padding=26)
        v = QVBoxLayout(card)
        v.setSpacing(10)
        self.lock_icon = QLabel()
        self.lock_icon.setAlignment(Qt.AlignCenter)
        v.addWidget(self.lock_icon)
        self.lock_text = QLabel("已上锁")
        self.lock_text.setFont(bold(20))
        self.lock_text.setStyleSheet(f"color:{C.TEXT}")
        self.lock_text.setAlignment(Qt.AlignCenter)
        v.addWidget(self.lock_text)
        sub = QLabel("门锁状态正常 · 电量充足")
        sub.setFont(font(12))
        sub.setStyleSheet(f"color:{C.TEXT_2}")
        sub.setAlignment(Qt.AlignCenter)
        v.addWidget(sub)

        row = QHBoxLayout()
        row.addStretch()
        self.battery = RingGauge(int(self.device.get("battery", 82)), 100, size=86,
                                 thickness=8, colors=(C.GREEN, "#8BE3A6"),
                                 label="电量", big_size=17)
        row.addWidget(self.battery)
        row.addStretch()
        v.addLayout(row)
        self.scroll.body.addWidget(card)

        self.scroll.body.addWidget(self.title_row("最近开锁记录"))
        records = [
            ("lock_dev", "指纹开锁", "今天 08:21 · 男主人", C.GREEN),
            ("account", "密码开锁", "昨天 19:04 · 临时密码", C.ACCENT),
            ("lock_dev", "指纹开锁", "昨天 12:30 · 女主人", C.GREEN),
            ("alert", "多次密码错误", "前天 21:12 · 已锁定", C.RED),
        ]
        rec_card = Card(radius=20, padding=8)
        for i, (icon, title, sub_t, tint) in enumerate(records):
            row = QHBoxLayout()
            row.setContentsMargins(12, 12, 12, 12)
            row.setSpacing(14)
            ib = QLabel()
            ib.setPixmap(icons.pixmap(icon, tint, 22))
            row.addWidget(ib)
            texts = QVBoxLayout()
            texts.setSpacing(2)
            t = QLabel(title)
            t.setFont(bold(13.5))
            t.setStyleSheet(f"color:{C.TEXT}")
            s = QLabel(sub_t)
            s.setFont(font(11))
            s.setStyleSheet(f"color:{C.TEXT_2}")
            texts.addWidget(t)
            texts.addWidget(s)
            row.addLayout(texts)
            row.addStretch()
            rec_card.body.addLayout(row)
        self.scroll.body.addWidget(rec_card)

        self.scroll.body.addWidget(self.title_row("门锁设置"))
        self.scroll.body.addWidget(self.row_switch("自动上锁", "关门 5 秒后自动上锁",
                                                   bool(self.device.get("auto_lock", True)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "auto_lock", v),
                                                   "lock_dev", accent=C.GREEN))
        self.scroll.body.addWidget(self.row_switch("门铃提醒", "有人按门铃时手机推送",
                                                   bool(self.device.get("doorbell", True)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "doorbell", v),
                                                   "bell", accent=C.ACCENT))
        self.scroll.body.addWidget(self.row_nav("用户管理", "3 位成员", "people",
                                                on_click=lambda: toast(self, "家庭成员 3 人")))
        self.on_props_changed()

    def on_props_changed(self):
        d = self.device
        locked = bool(d.get("locked", True))
        self.lock_icon.setPixmap(icons.pixmap("lock" if locked else "lock_dev",
                                              C.GREEN if locked else C.ORANGE, 56))
        self.lock_text.setText("已上锁" if locked else "已开锁")
        self.battery.set_value(float(d.get("battery", 82)))


# ================================================================ 音箱
class SpeakerPage(DevicePageBase):
    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        card = Card(radius=26, padding=26)
        v = QVBoxLayout(card)
        v.setSpacing(12)
        orb = QLabel()
        orb.setPixmap(icons.pixmap("speaker", C.PURPLE, 84))
        orb.setAlignment(Qt.AlignCenter)
        v.addWidget(orb)
        self.playing = QLabel("正在播放：晚安电台")
        self.playing.setFont(bold(16))
        self.playing.setStyleSheet(f"color:{C.TEXT}")
        self.playing.setAlignment(Qt.AlignCenter)
        v.addWidget(self.playing)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(26)
        ctrl.addStretch()
        b = PowerCircle(self.device.powered, size=72, color_=C.PURPLE)
        b.clicked.connect(self._toggle_power)
        ctrl.addWidget(b)
        ctrl.addStretch()
        v.addLayout(ctrl)
        self.scroll.body.addWidget(card)

        self.scroll.body.addWidget(self.title_row("音量"))
        self.vol = GlowSlider(0, 100, float(self.device.get("volume", 45)), height=46,
                              fill_colors=(C.PURPLE, "#BBA6FF"), glow_color=C.PURPLE)
        self.vol.valueCommit.connect(lambda v: self.store.set_props(
            self.device_id, volume=int(v), power=True))
        self.scroll.body.addWidget(self.vol)

        self.scroll.body.addWidget(self.row_switch("麦克风", "可被语音唤醒",
                                                   bool(self.device.get("mic", True)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "mic", v),
                                                   "microphone", accent=C.PURPLE))
        self.on_props_changed()

    def _toggle_power(self):
        self.store.toggle_power(self.device_id)

    def on_props_changed(self):
        d = self.device
        self.vol.set_value(float(d.get("volume", 45)), animate=False)
        self.playing.setText("正在播放：晚安电台" if d.powered else "已暂停")


# ================================================================ 电水壶
class KettlePage(DevicePageBase):
    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        dial_card = Card(radius=26, padding=20)
        dv = QVBoxLayout(dial_card)
        self.dial = CircularDial(40, 100, float(self.device.get("temp", 45)), size=250,
                                 unit="°", label="水温",
                                 arc_colors=("#FF8A3C", "#FFC06B"))
        self.dial.valueChanged.connect(lambda v: self.store.set_prop(
            self.device_id, "temp", round(v)))
        dv.addWidget(self.dial, alignment=Qt.AlignCenter)
        self.scroll.body.addWidget(dial_card)

        self.power_btn = PressButton("停止加热" if self.device.powered else "开始加热",
                                     bg=C.ORANGE, height=46)
        self.power_btn.clicked.connect(self._toggle_power)
        self.scroll.body.addWidget(self.power_btn)

        self.scroll.body.addWidget(self.title_row("快捷温度"))
        self.scroll.body.addWidget(self.chip_row(
            "常用温度", ["40°", "55°", "80°", "100°"], "",
            lambda opt: self.store.set_props(self.device_id,
                                             temp=int(opt.replace("°", "")), power=True),
            accent=C.ORANGE))

        self.scroll.body.addWidget(self.title_row("更多"))
        self.scroll.body.addWidget(self.row_switch("保温", "烧开后自动保温至设定温度",
                                                   bool(self.device.get("keep_warm", True)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "keep_warm", v),
                                                   "kettle", accent=C.ORANGE))
        self.scroll.body.addWidget(self.row_switch("除氯", "沸腾除氯 3 分钟",
                                                   bool(self.device.get("dechlor", False)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "dechlor", v),
                                                   "water", accent=C.ACCENT))
        self.on_props_changed()

    def _toggle_power(self):
        on = self.store.toggle_power(self.device_id)
        self.power_btn.set_text("停止加热" if on else "开始加热")

    def on_props_changed(self):
        d = self.device
        # notify=False：这是把云端读数同步回旋钮，不是用户拧的，不能反手下发
        self.dial.set_value(float(d.get("temp", 45)), animate=True, notify=False)
        self.power_btn.set_text("停止加热" if d.powered else "开始加热")


# ================================================================ 摄像机
class CamPage(DevicePageBase):
    def __init__(self, win, device_id):
        super().__init__(win, device_id)
        card = Card(radius=26, padding=20)
        view = QLabel()
        view.setFixedHeight(260)
        view.setAlignment(Qt.AlignCenter)
        view.setStyleSheet("""
            QLabel{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,
                stop:0 #2A2F3A, stop:1 #14171E);border-radius:18px;color:#8A93A3;
                font-size:14px;}
        """)
        view.setText("🔒 隐私遮蔽已开启\n点击下方开关查看实时画面")
        card.body.addWidget(view)
        self.view = view
        self.scroll.body.addWidget(card)

        self.scroll.body.addWidget(self.row_switch("实时画面", "开启后显示摄像头画面",
                                                   bool(self.device.get("power")),
                                                   self._toggle_privacy, "cam"))
        self.scroll.body.addWidget(self.row_switch("移动侦测", "检测到移动推送提醒",
                                                   bool(self.device.get("motion", True)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "motion", v),
                                                   "alert", accent=C.ORANGE))
        self.scroll.body.addWidget(self.row_switch("云存储", "7 天循环录像",
                                                   bool(self.device.get("cloud", True)),
                                                   lambda v: self.store.set_prop(
                                                       self.device_id, "cloud", v),
                                                   "shield", accent=C.ACCENT))
        self.on_props_changed()

    def _toggle_privacy(self, v: bool):
        self.store.set_prop(self.device_id, "power", v)

    def on_props_changed(self):
        d = self.device
        if d.powered:
            self.view.setText("● 实时画面 · 客厅\n1080P · 夜视已开启")
        else:
            self.view.setText("🔒 隐私遮蔽已开启\n点击上方开关查看实时画面")
