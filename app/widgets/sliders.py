# -*- coding: utf-8 -*-
"""滑杆 / 圆形旋钮 / 色温条 / 竖向档位条"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient,
                           QPainter, QPainterPath, QPen, QRadialGradient)
from PySide6.QtWidgets import QWidget

from .. import theme
from ..theme import C, bold, color, font, mix, with_alpha
from ..anim import SpringValue, tween, safe_stop
from .basic import paint_soft_shadow


class GlowSlider(QWidget):
    """发光滑杆（亮度 / 色温 / 开度），支持拖拽与平滑过渡"""
    valueChanged = Signal(float)
    valueCommit = Signal(float)

    def __init__(self, minimum: float = 0, maximum: float = 100, value: float = 50,
                 *, height: float = 44, groove: float = 12,
                 fill_colors: tuple[str, str] = (C.ACCENT, C.ACCENT),
                 glow_color: str | None = None, track: str = "#E7EAF0",
                 show_handle: bool = True, parent=None):
        super().__init__(parent)
        self._min = minimum
        self._max = maximum
        self._value = value
        self._shown = value
        self._groove = groove
        self._fills = fill_colors
        self._glow = glow_color or fill_colors[0]
        self._track = track
        self._handle = show_handle
        self._drag = False
        self._anim = None
        self.setMinimumHeight(height)
        self.setCursor(Qt.PointingHandCursor)

    # ---- API ----
    @property
    def value(self) -> float:
        return self._value

    def set_range(self, minimum: float, maximum: float):
        self._min, self._max = minimum, maximum
        self.set_value(self._value, animate=False)

    def set_value(self, value: float, animate: bool = True, notify: bool = True):
        """notify=False 用于把云端状态同步到控件：只改显示，不当作一次用户操作。"""
        value = max(self._min, min(self._max, value))
        old = self._value
        self._value = value
        if animate:
            self._anim = safe_stop(self._anim)
            self._anim = tween(self._shown, value, 320, on_update=self._set_shown, parent=self)
        else:
            self._set_shown(value)
        if notify and old != value:
            self.valueChanged.emit(value)

    def set_colors(self, fill_colors: tuple[str, str], glow_color: str | None = None):
        self._fills = fill_colors
        self._glow = glow_color or fill_colors[0]
        self.update()

    def _set_shown(self, v):
        self._shown = float(v)
        self.update()

    def _ratio(self) -> float:
        if self._max == self._min:
            return 0.0
        return (self._shown - self._min) / (self._max - self._min)

    # ---- paint ----
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cy = self.height() / 2
        x0 = 2.0
        x1 = self.width() - 2.0
        r = self._groove / 2
        ratio = max(0.0, min(1.0, self._ratio()))
        fx = x0 + (x1 - x0) * ratio

        # 光晕
        if ratio > 0.01:
            g = QRadialGradient(QPointF(fx, cy), self._groove * 3.2)
            c1 = QColor(self._glow)
            c1.setAlphaF(0.30)
            c2 = QColor(self._glow)
            c2.setAlphaF(0.0)
            g.setColorAt(0, c1)
            g.setColorAt(1, c2)
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(fx, cy), self._groove * 3.2, self._groove * 3.2)

        # 轨道
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self._track))
        p.drawRoundedRect(QRectF(x0, cy - r, x1 - x0, self._groove), r, r)

        # 填充
        if ratio > 0.005:
            grad = QLinearGradient(x0, 0, x1, 0)
            grad.setColorAt(0.0, QColor(self._fills[0]))
            grad.setColorAt(1.0, QColor(self._fills[1]))
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(x0, cy - r, max(self._groove, fx - x0), self._groove), r, r)

        # 手柄
        if self._handle:
            hr = 13.0
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(45, 55, 80, 40))
            p.drawEllipse(QPointF(fx, cy + 1.5), hr + 2.5, hr + 2.5)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(fx, cy), hr, hr)
            p.setBrush(QColor(self._fills[0]))
            p.drawEllipse(QPointF(fx, cy), hr - 6.5, hr - 6.5)

    # ---- interaction ----
    def _value_from_x(self, x: float) -> float:
        x0 = 2.0
        x1 = self.width() - 2.0
        ratio = (x - x0) / max(1.0, x1 - x0)
        ratio = max(0.0, min(1.0, ratio))
        return self._min + (self._max - self._min) * ratio

    def mousePressEvent(self, event):
        self._drag = True
        v = self._value_from_x(event.position().x())
        self.set_value(v, animate=False)
        self.valueCommit.emit(self._value)

    def mouseMoveEvent(self, event):
        if self._drag:
            v = self._value_from_x(event.position().x())
            self.set_value(v, animate=False)
            self.valueCommit.emit(self._value)

    def mouseReleaseEvent(self, event):
        self._drag = False

    def wheelEvent(self, event):
        step = (self._max - self._min) / 40.0
        delta = step if event.angleDelta().y() > 0 else -step
        self.set_value(self._value + delta, animate=False)
        self.valueCommit.emit(self._value)


class ColorTempSlider(GlowSlider):
    """色温条：2700K(暖) → 6500K(冷) 渐变"""
    def __init__(self, value: float = 4000, parent=None):
        super().__init__(2700, 6500, value, height=46, groove=16,
                         fill_colors=("#FFB35C", "#7FB4FF"), glow_color="#FFC98C",
                         track="#EDEFF3", parent=parent)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cy = self.height() / 2
        x0, x1 = 2.0, self.width() - 2.0
        r = self._groove / 2
        ratio = (self._shown - self._min) / (self._max - self._min)
        fx = x0 + (x1 - x0) * ratio

        grad = QLinearGradient(x0, 0, x1, 0)
        for pos, col in ((0.0, "#FF9B3F"), (0.35, "#FFD9A0"), (0.62, "#F2F4F8"),
                         (0.82, "#BBD5FF"), (1.0, "#6FA8FF")):
            grad.setColorAt(pos, QColor(col))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(x0, cy - r, x1 - x0, self._groove), r, r)

        # 手柄光晕
        g = QRadialGradient(QPointF(fx, cy), self._groove * 2.6)
        c = QColor("#FFFFFF")
        c.setAlphaF(0.65)
        g.setColorAt(0, c)
        c2 = QColor("#FFFFFF")
        c2.setAlphaF(0.0)
        g.setColorAt(1, c2)
        p.setBrush(g)
        p.drawEllipse(QPointF(fx, cy), self._groove * 2.6, self._groove * 2.6)

        hr = 13.0
        p.setBrush(QColor(45, 55, 80, 45))
        p.drawEllipse(QPointF(fx, cy + 1.5), hr + 2.5, hr + 2.5)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(fx, cy), hr, hr)
        # 手柄内芯显示当前色温
        p.setBrush(QColor(self.color_at(self._shown)))
        p.drawEllipse(QPointF(fx, cy), hr - 6.5, hr - 6.5)

    @staticmethod
    def color_at(kelvin: float) -> str:
        t = (kelvin - 2700) / (6500 - 2700)
        return mix("#FFC48A", "#8FBBFF", t).name()


class CircularDial(QWidget):
    """圆形旋钮（空调温度 / 湿度目标等），可拖拽、滚轮调节"""
    valueChanged = Signal(float)

    def __init__(self, minimum: float = 16, maximum: float = 30, value: float = 26,
                 *, size: float = 250, unit: str = "°", label: str = "",
                 arc_colors: tuple[str, str] = ("#4C8DFF", "#7FD0FF"),
                 show_ticks: bool = True, decimals: int = 0, parent=None):
        super().__init__(parent)
        self._min = minimum
        self._max = maximum
        self._value = value
        self._shown = SpringValue(value, speed=0.62, parent=self)
        self._shown.changed.connect(self._on_spring)
        self._unit = unit
        self._label = label
        self._arc = arc_colors
        self._ticks = show_ticks
        self._decimals = decimals
        self._drag = False
        self._press_anim = 0.0
        self.setFixedSize(size, size)

    # ---- API ----
    @property
    def value(self) -> float:
        return self._value

    def set_value(self, value: float, animate: bool = True, notify: bool = True):
        """notify=False 用于把云端状态同步到控件：只改显示，不当作一次用户操作。"""
        value = max(self._min, min(self._max, value))
        old = self._value
        self._value = value
        if animate:
            self._shown.set_target(value)
        else:
            self._shown.set_value(value)
        if notify and old != value:
            self.valueChanged.emit(value)

    def set_arc_colors(self, colors: tuple[str, str]):
        self._arc = colors
        self.update()

    def _on_spring(self, v):
        self.update()

    def _ratio(self) -> float:
        return (self._shown.value - self._min) / (self._max - self._min)

    def _angle_span(self) -> float:
        return 280.0  # 度

    def _start_angle(self) -> float:
        return 140.0   # Qt 角度：从 x 轴正向逆时针；起点为左下

    # ---- paint ----
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(14, 14, self.width() - 28, self.height() - 28)
        center = rect.center()
        radius = rect.width() / 2

        # 外发光
        g = QRadialGradient(center, radius * 1.28)
        c = QColor(self._arc[1])
        c.setAlphaF(0.16 + 0.1 * self._ratio())
        g.setColorAt(0.4, c)
        c2 = QColor(self._arc[1])
        c2.setAlphaF(0.0)
        g.setColorAt(1.0, c2)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(center, radius * 1.28, radius * 1.28)

        # 底盘
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(center, radius, radius)

        # 刻度
        if self._ticks:
            p.save()
            p.translate(center)
            for i in range(0, 29):
                t = i / 28.0
                ang = math.radians(self._start_angle() - self._angle_span() * t)
                r1 = radius - 12
                r2 = radius - 4 if i % 7 == 0 else radius - 7
                p.setPen(QPen(QColor(200, 208, 218), 1.6 if i % 7 == 0 else 1.0))
                p.drawLine(QPointF(math.cos(ang) * r1, -math.sin(ang) * r1),
                           QPointF(math.cos(ang) * r2, -math.sin(ang) * r2))
            p.restore()

        # 背景弧
        pen = QPen(QColor("#EDF0F5"), 11, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawArc(rect, int(self._start_angle() * 16), int(-self._angle_span() * 16))

        # 数值弧
        ratio = max(0.0, min(1.0, self._ratio()))
        if ratio > 0.004:
            span = self._angle_span() * ratio
            grad = QConicalGradient(center, self._start_angle())
            grad.setColorAt(0.0, QColor(self._arc[0]))
            grad.setColorAt(0.7, QColor(self._arc[1]))
            grad.setColorAt(1.0, QColor(self._arc[1]))
            pen = QPen(QBrush(grad), 11, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            p.drawArc(rect, int(self._start_angle() * 16), int(-span * 16))

            # 弧端点光点
            ang = math.radians(self._start_angle() - span)
            px = center.x() + math.cos(ang) * (radius - 0.5)
            py = center.y() - math.sin(ang) * (radius - 0.5)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self._arc[1]))
            p.drawEllipse(QPointF(px, py), 7.5, 7.5)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(px, py), 3.6, 3.6)

        # 中心文字
        txt = f"{self._shown.value:.{self._decimals}f}"
        p.setPen(QColor(C.TEXT))
        p.setFont(QFont(theme.FONT_FAMILY, weight=QFont.DemiBold))
        f = p.font()
        f.setPixelSize(int(self.width() * 0.24))
        p.setFont(f)
        metrics = p.fontMetrics()
        tw = metrics.horizontalAdvance(txt) + metrics.horizontalAdvance(self._unit) * 0.62
        start = QPointF(center.x() - tw / 2, center.y() + metrics.ascent() * 0.34)
        p.drawText(start, txt)
        ux = start.x() + metrics.horizontalAdvance(txt) + 2
        f.setPixelSize(int(self.width() * 0.085))
        p.setFont(f)
        p.drawText(QPointF(ux, center.y() - self.width() * 0.02), self._unit)

        if self._label:
            f.setPixelSize(13)
            p.setFont(f)
            p.setPen(QColor(C.TEXT_2))
            metrics = p.fontMetrics()
            lw = metrics.horizontalAdvance(self._label)
            p.drawText(QPointF(center.x() - lw / 2, center.y() + self.height() * 0.20),
                       self._label)

    # ---- interaction ----
    def _value_from_pos(self, pos) -> float:
        center = QPointF(self.width() / 2, self.height() / 2)
        dx = pos.x() - center.x()
        dy = center.y() - pos.y()
        ang = math.degrees(math.atan2(dy, dx))       # -180..180
        start = self._start_angle()
        span = self._angle_span()
        rel = start - ang                            # 距起点的角度
        while rel < -180:
            rel += 360
        while rel > 180:
            rel -= 360
        rel = max(0.0, min(span, rel))
        t = rel / span
        return self._min + (self._max - self._min) * t

    def mousePressEvent(self, event):
        self._drag = True
        self.set_value(self._value_from_pos(event.position()))

    def mouseMoveEvent(self, event):
        if self._drag:
            self.set_value(self._value_from_pos(event.position()))

    def mouseReleaseEvent(self, event):
        self._drag = False

    def wheelEvent(self, event):
        step = (self._max - self._min) / 40.0
        self.set_value(self._value + (step if event.angleDelta().y() > 0 else -step))


class LevelBar(QWidget):
    """竖向档位条（风扇/雾量），逐档点亮"""
    valueChanged = Signal(int)

    def __init__(self, levels: int = 5, value: int = 2, *, width: float = 34,
                 parent=None):
        super().__init__(parent)
        self._levels = levels
        self._value = value
        self._shown = value
        self.setFixedWidth(width)
        self.setCursor(Qt.PointingHandCursor)

    def set_value(self, v: int, animate: bool = True, notify: bool = True):
        """notify=False 用于把云端状态同步到控件：只改显示，不当作一次用户操作。"""
        v = max(1, min(self._levels, int(v)))
        old = self._value
        self._value = v
        if animate:
            tween(self._shown, v, 280, on_update=self._set_shown, parent=self)
        else:
            self._set_shown(v)
        if notify and old != v:
            self.valueChanged.emit(v)

    def _set_shown(self, v):
        self._shown = float(v)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = self._levels
        gap = 6.0
        h = (self.height() - gap * (n - 1)) / n
        for i in range(n):
            y = self.height() - (i + 1) * h - i * gap
            fill = min(1.0, max(0.0, self._shown - i))
            rect = QRectF(0, y, self.width(), h)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#EDEFF3"))
            p.drawRoundedRect(rect, h / 2, h / 2)
            if fill > 0.02:
                g = QLinearGradient(0, rect.bottom(), 0, rect.top())
                g.setColorAt(0, QColor(C.ACCENT))
                g.setColorAt(1, QColor("#7FD0FF"))
                p.setBrush(g)
                p.drawRoundedRect(QRectF(0, y + h * (1 - fill), self.width(), h * fill),
                                  h / 2, h / 2)

    def mousePressEvent(self, event):
        n = self._levels
        idx = int((self.height() - event.position().y()) / (self.height() / n)) + 1
        self.set_value(max(1, min(n, idx)))
