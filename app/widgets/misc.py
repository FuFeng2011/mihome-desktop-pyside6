# -*- coding: utf-8 -*-
"""杂项可视化控件：分段器 / 胶囊标签 / 圆环仪表 / 迷你图表 / 雷达 / 风扇 / 水波"""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPolygonF, QRadialGradient)
from PySide6.QtWidgets import (QGraphicsOpacityEffect, QHBoxLayout, QLabel,
                               QSizePolicy, QWidget)

from .. import icons
from .. import theme
from ..theme import C, bold, font, medium, mix, with_alpha
from ..anim import EASE_OUT, FrameTimer, PressAnimMixin, tween, safe_stop


# ------------------------------------------------------------------ 出场动画
def _clear_effect(widget: QWidget):
    """延后一帧移除透明度效果，避免渲染中途清理引发绘制告警"""
    try:
        widget.setGraphicsEffect(None)
    except RuntimeError:
        pass
def appear(widget: QWidget, delay: int = 0, duration: int = 420, dy: float = 16):
    """淡入 + 上移出场（结束后移除效果，零常驻开销）

    透明度立刻置 0 再排队补间 —— 否则 delay 期间控件是满不透明的，
    会先闪一帧完整内容再跳回透明重来（旧版就是这个毛病）。
    透明度与位移共用一条补间曲线，两者严格同步。
    """
    from PySide6.QtCore import QTimer

    try:
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(0.0)
        widget.setGraphicsEffect(effect)
    except RuntimeError:
        return
    base_y = widget.y()
    # 布局管理的控件 move() 会被 layout 立刻纠正，只有透明度能生效
    par = widget.parentWidget()
    free = par is None or par.layout() is None

    def start():
        try:
            if not widget.isVisible():
                _clear_effect(widget)
                return

            def frame(t):
                # t: 0 → 1，同一条曲线驱动淡入和位移
                effect.setOpacity(t)
                if free:
                    widget.move(widget.x(), int(base_y + dy * (1.0 - t)))

            def _done():
                if free:
                    widget.move(widget.x(), base_y)
                QTimer.singleShot(0, lambda: _clear_effect(widget))
            tween(0.0, 1.0, duration, EASE_OUT, on_update=frame,
                  parent=widget, on_finished=_done)
        except RuntimeError:
            pass

    QTimer.singleShot(max(0, delay), start)


# ------------------------------------------------------------------ 分段器
class SegmentedControl(QWidget):
    valueChanged = Signal(int)

    def __init__(self, items: list[str], index: int = 0, *, height: float = 40,
                 parent=None):
        super().__init__(parent)
        self._items = items
        self._index = index
        self._pill_x = 0.0
        self._h = height
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def set_index(self, i: int, animate: bool = True, notify: bool = True):
        """notify=False 用于把云端状态同步到控件：只改显示，不当作一次用户操作。"""
        i = max(0, min(len(self._items) - 1, i))
        old = self._index
        self._index = i
        target = self._slot_x(i)
        if animate:
            tween(self._pill_x, target, 260, on_update=self._set_pill, parent=self)
        else:
            self._set_pill(target)
        if notify and old != i:
            self.valueChanged.emit(i)

    def _slot_x(self, i: int) -> float:
        return (self.width() / len(self._items)) * i

    def _set_pill(self, v):
        self._pill_x = float(v)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._pill_x = self._slot_x(self._index)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ECEFF3"))
        p.drawRoundedRect(r, 12, 12)
        slot = self.width() / len(self._items)
        pill = QRectF(self._pill_x + 3, 3, slot - 6, self.height() - 6)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(pill, 10, 10)
        for i, text in enumerate(self._items):
            rect = QRectF(slot * i, 0, slot, self.height())
            p.setPen(QColor(C.TEXT if i == self._index else C.TEXT_2))
            p.setFont(bold(13) if i == self._index else medium(13))
            p.drawText(rect, Qt.AlignCenter, text)

    def mousePressEvent(self, event):
        i = int(event.position().x() / (self.width() / len(self._items)))
        self.set_index(i)


# ------------------------------------------------------------------ 胶囊标签
class Chip(QWidget, PressAnimMixin):
    clicked = Signal()

    def __init__(self, text: str, *, icon_name: str | None = None, selected: bool = False,
                 accent: str = C.ACCENT, height: float = 38, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.95)
        self._text = text
        self._icon = icon_name
        self._selected = selected
        self._accent = accent
        self._t = 1.0 if selected else 0.0
        self._h = height
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(height)

    @property
    def selected(self) -> bool:
        return self._selected

    def set_selected(self, selected: bool, animate: bool = True):
        selected = bool(selected)
        if selected == self._selected:
            return
        self._selected = selected
        target = 1.0 if selected else 0.0
        if animate:
            tween(self._t, target, 240, on_update=self._set_t, parent=self)
        else:
            self._set_t(target)

    def set_text(self, text: str):
        self._text = text
        fm = self.fontMetrics()
        w = fm.horizontalAdvance(self._text) + 34 + (22 if self._icon else 0)
        self.setFixedWidth(max(64, w))
        self.update()

    def _set_t(self, v):
        self._t = float(v)
        self.update()

    def sizeHint(self):
        fm = self.fontMetrics()
        w = fm.horizontalAdvance(self._text) + 34 + (22 if self._icon else 0)
        return QSize(int(w), int(self._h))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        r = QRectF(0, (self.height() - self._h) / 2, self.width(), self._h)
        bg = mix("#FFFFFF", self._accent, self._t)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(r, 12, 12)
        if self._t < 0.98:
            p.setPen(QPen(with_alpha("#D7DCE4", 1 - self._t), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, 12, 12)

        fg = mix(C.TEXT, "#FFFFFF", self._t)
        x = r.x() + 16
        if self._icon:
            p.drawPixmap(int(x), int(r.center().y() - 9),
                         icons.pixmap(self._icon, fg.name(), 18))
            x += 26
        p.setPen(fg)
        p.setFont(bold(13))
        p.drawText(QRectF(x, r.y(), r.width() - (x - r.x()) - 8, r.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, self._text)
        self.end_press_paint(p, active)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


# ------------------------------------------------------------------ 圆环仪表
class RingGauge(QWidget):
    def __init__(self, value: float = 0, maximum: float = 100, *, size: float = 120,
                 thickness: float = 11, colors: tuple[str, str] = (C.ACCENT, "#7FD0FF"),
                 unit: str = "%", label: str = "", big_size: float = 26,
                 track: str = "#EDF0F5", parent=None):
        super().__init__(parent)
        self._value = value
        self._shown = value
        self._max = maximum
        self._th = thickness
        self._colors = colors
        self._unit = unit
        self._label = label
        self._big = big_size
        self._track = track
        self._anim = None
        self.setFixedSize(size, size)

    def set_value(self, v: float, animate: bool = True):
        v = max(0.0, min(self._max, float(v)))
        self._value = v
        if animate:
            self._anim = safe_stop(self._anim)
            self._anim = tween(self._shown, v, 380, on_update=self._set_shown, parent=self)
        else:
            self._set_shown(v)

    def set_colors(self, colors: tuple[str, str]):
        self._colors = colors
        self.update()

    def _set_shown(self, v):
        self._shown = float(v)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self._th, self._th, self.width() - self._th * 2,
                      self.height() - self._th * 2)
        center = rect.center()
        ratio = 0 if self._max == 0 else self._shown / self._max

        p.setPen(QPen(QColor(self._track), self._th, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(rect, 90 * 16, -360 * 16)

        if ratio > 0.004:
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0, QColor(self._colors[0]))
            grad.setColorAt(1, QColor(self._colors[1]))
            p.setPen(QPen(QBrush(grad), self._th, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rect, 90 * 16, int(-360 * 16 * ratio))

        p.setPen(QColor(C.TEXT))
        p.setFont(bold(self._big))
        text = f"{self._shown:.0f}{self._unit}"
        metrics = p.fontMetrics()
        p.drawText(QRectF(0, center.y() - metrics.ascent(), self.width(), metrics.height()),
                   Qt.AlignHCenter | Qt.AlignTop, text)
        if self._label:
            p.setPen(QColor(C.TEXT_2))
            p.setFont(font(11))
            metrics = p.fontMetrics()
            p.drawText(QRectF(0, center.y() + 4, self.width(), metrics.height()),
                       Qt.AlignHCenter | Qt.AlignTop, self._label)


# ------------------------------------------------------------------ 迷你折线
class Sparkline(QWidget):
    def __init__(self, values: list[float] | None = None, *, height: float = 88,
                 color_: str = C.ACCENT, fill: bool = True, parent=None):
        super().__init__(parent)
        self._values = values or [random.uniform(20, 30) for _ in range(24)]
        self._color = color_
        self._fill = fill
        self._progress = 1.0
        self.setFixedHeight(height)
        self.setMinimumWidth(160)

    def set_values(self, values: list[float]):
        self._values = values
        self._progress = 0.0
        tween(0.0, 1.0, 460, on_update=self._set_progress, parent=self)

    def _set_progress(self, v):
        self._progress = float(v)
        self.update()

    def paintEvent(self, event):
        if not self._values:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        vmin, vmax = min(self._values), max(self._values)
        span = (vmax - vmin) or 1.0
        n = len(self._values)
        pts = []
        visible = max(2, int(n * self._progress))
        for i in range(visible):
            x = w * i / (n - 1)
            y = h - 10 - (self._values[i] - vmin) / span * (h - 24)
            pts.append(QPointF(x, y))

        path = QPainterPath()
        path.moveTo(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)

        if self._fill:
            fill = QPainterPath(path)
            fill.lineTo(pts[-1].x(), h)
            fill.lineTo(pts[0].x(), h)
            fill.closeSubpath()
            g = QLinearGradient(0, 0, 0, h)
            g.setColorAt(0, with_alpha(self._color, 0.28))
            g.setColorAt(1, with_alpha(self._color, 0.0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawPath(fill)

        p.setPen(QPen(QColor(self._color), 2.4, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        if len(pts) > 1:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(pts[-1], 5, 5)
            p.setBrush(QColor(self._color))
            p.drawEllipse(pts[-1], 3.2, 3.2)


# ------------------------------------------------------------------ 柱状图
class BarChart(QWidget):
    def __init__(self, values: list[float] | None = None, labels: list[str] | None = None,
                 *, height: float = 120, color_: str = C.ACCENT, parent=None):
        super().__init__(parent)
        self._values = values or [random.uniform(0.4, 1.0) for _ in range(7)]
        self._labels = labels or ["一", "二", "三", "四", "五", "六", "日"]
        self._color = color_
        self._progress = 0.0
        self.setFixedHeight(height)
        tween(0.0, 1.0, 480, on_update=self._set_progress, parent=self)

    def _set_progress(self, v):
        self._progress = float(v)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        n = len(self._values)
        gap = 12.0
        bw = (w - gap * (n - 1)) / n
        top = 12.0
        for i, v in enumerate(self._values):
            x = i * (bw + gap)
            bh = max(8.0, (h - top - 26) * v * self._progress)
            rect = QRectF(x, h - 26 - bh, bw, bh)
            p.setPen(Qt.NoPen)
            g = QLinearGradient(0, rect.top(), 0, rect.bottom())
            g.setColorAt(0, QColor(self._color))
            g.setColorAt(1, with_alpha(self._color, 0.35))
            p.setBrush(g)
            p.drawRoundedRect(rect, 7, 7)
            p.setPen(QColor(C.TEXT_3))
            p.setFont(font(10.5))
            p.drawText(QRectF(x, h - 22, bw, 18), Qt.AlignCenter, self._labels[i % len(self._labels)])


# ------------------------------------------------------------------ 雷达扫描
class FanBlades(QWidget):
    def __init__(self, size: float = 220, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._spin = 0.0
        self._speed = 0.0        # 0..1
        self._tilt = 0.0         # 左右摇头角度
        self._tilt_target = 0.0
        self._phase = 0.0
        FrameTimer.instance().subscribe(self._on_frame)

    def set_speed(self, level: int, max_level: int = 10):
        self._speed = min(1.0, level / max(1, max_level))

    def set_swing(self, on: bool):
        self._tilt_target = 12.0 if on else 0.0

    def _on_frame(self, dt: float):
        if not self.isVisible():
            return
        self._spin = (self._spin + dt * (60 + self._speed * 520)) % 360
        self._phase += dt * 1.5
        if abs(self._tilt - self._tilt_target) > 0.05:
            self._tilt += (self._tilt_target - self._tilt) * min(1.0, dt * 3)
        else:
            self._tilt = self._tilt_target
        self.update()

    def showEvent(self, event):
        # hideEvent 里退订了，重新显示必须重新订阅，否则风扇永久停转
        FrameTimer.instance().subscribe(self._on_frame)

    def hideEvent(self, event):
        FrameTimer.instance().unsubscribe(self._on_frame)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        max_r = min(self.width(), self.height()) / 2 - 6

        # 光晕
        g = QRadialGradient(center, max_r * 1.15)
        g.setColorAt(0.0, with_alpha(C.ACCENT, 0.10 + 0.10 * self._speed))
        g.setColorAt(1.0, with_alpha(C.ACCENT, 0.0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(center, max_r * 1.15, max_r * 1.15)

        # 外圈
        p.setPen(QPen(QColor("#E3E8F0"), 8))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(center, max_r, max_r)

        p.save()
        p.translate(center)
        p.rotate(self._tilt * math.sin(self._phase))   # 摇头
        p.rotate(self._spin)
        # 三片叶片
        for i in range(3):
            p.save()
            p.rotate(120 * i)
            path = QPainterPath()
            path.moveTo(0, -14)
            path.cubicTo(46, -30, 78, -12, 62, 34)
            path.cubicTo(44, 58, 6, 44, 0, 14)
            path.closeSubpath()
            g = QLinearGradient(0, -60, 60, 60)
            g.setColorAt(0, QColor("#8FB6FF"))
            g.setColorAt(1, QColor("#4C8DFF"))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawPath(path)
            p.restore()
        # 轮毂
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(0, 0), 20, 20)
        p.setBrush(QColor(C.ACCENT))
        p.drawEllipse(QPointF(0, 0), 11, 11)
        p.restore()


# ------------------------------------------------------------------ 水箱波浪
class WaveTank(QWidget):
    def __init__(self, size: tuple[float, float] = (150, 190), parent=None):
        super().__init__(parent)
        self._level = 0.68        # 0..1
        self._shown = 0.68
        self._phase = 0.0
        self._anim = None
        self.setFixedSize(*size)
        FrameTimer.instance().subscribe(self._on_frame)

    def set_level(self, v: float, animate: bool = True):
        v = max(0.0, min(1.0, v))
        if animate:
            self._anim = safe_stop(self._anim)
            self._anim = tween(self._shown, v, 460, on_update=self._set_shown, parent=self)
        else:
            self._set_shown(v)

    def _set_shown(self, v):
        self._shown = float(v)
        self.update()

    def _on_frame(self, dt: float):
        if not self.isVisible():
            return
        self._phase += dt * 2.0
        self.update()

    def showEvent(self, event):
        # hideEvent 里退订了，重新显示必须重新订阅，否则水波永久静止
        FrameTimer.instance().subscribe(self._on_frame)

    def hideEvent(self, event):
        FrameTimer.instance().unsubscribe(self._on_frame)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        radius = min(self.width(), self.height()) * 0.34

        # 罐体
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#EDF2F8"))
        p.drawRoundedRect(r, radius, radius)

        # 波浪
        level_y = self.height() * (1 - self._shown)
        wave_h = 8.0
        path = QPainterPath()
        path.moveTo(0, level_y)
        step = 6
        for x in range(0, int(self.width()) + step, step):
            y = level_y + math.sin(self._phase + x * 0.045) * wave_h
            path.lineTo(x, y)
        path.lineTo(self.width(), self.height())
        path.lineTo(0, self.height())
        path.closeSubpath()

        clip = QPainterPath()
        clip.addRoundedRect(r, radius, radius)
        p.save()
        p.setClipPath(clip)
        g = QLinearGradient(0, level_y, 0, self.height())
        g.setColorAt(0, QColor("#6FC8FF"))
        g.setColorAt(1, QColor("#2E86E8"))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(path)

        # 第二层波浪（透明叠加）
        path2 = QPainterPath()
        path2.moveTo(0, level_y + 6)
        for x in range(0, int(self.width()) + step, step):
            y = level_y + 6 + math.sin(self._phase * 1.3 + 2 + x * 0.06) * (wave_h * 0.7)
            path2.lineTo(x, y)
        path2.lineTo(self.width(), self.height())
        path2.lineTo(0, self.height())
        path2.closeSubpath()
        p.setBrush(with_alpha("#FFFFFF", 0.22))
        p.drawPath(path2)
        p.restore()

        # 高光
        p.setBrush(with_alpha("#FFFFFF", 0.35))
        p.drawRoundedRect(QRectF(self.width() * 0.16, self.height() * 0.1,
                                 self.width() * 0.12, self.height() * 0.26), 8, 8)
