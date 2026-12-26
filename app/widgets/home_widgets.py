# -*- coding: utf-8 -*-
"""首页组件：手机式大卡 / 深色环境条 / 真实环境曲线 / 照明房间卡"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QLinearGradient,
                           QPainter, QPainterPath, QPen, QRadialGradient)
from PySide6.QtWidgets import QWidget
from .. import icons
from ..core.models import Device
from ..theme import C, bold, font, glass, medium, mix, with_alpha
from ..anim import PressAnimMixin, tween
from .basic import paint_soft_shadow, shadow_rect

class PhoneDeviceCard(QWidget, PressAnimMixin):
    """手机端米家式大设备卡：大图标 + 电源键 + 名称/房间状态"""
    clicked = Signal(str)
    toggle = Signal(str)

    def __init__(self, device: Device, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.97)
        self.device = device
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(286)
        self.setFixedHeight(196)

    def set_device(self, device: Device):
        self.device = device
        self.update()

    # -------------------------------------------------------------- 绘制
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        d = self.device
        tint = d.tint
        on = d.powered
        offline = not d.online

        r = shadow_rect(self.width(), self.height(), 6)
        paint_soft_shadow(p, r, 26, 0.06, dy=6)
        p.setPen(Qt.NoPen)

        # 卡片底：开灯时带一点暖色，关灯/离线偏灰白
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        if offline:
            g.setColorAt(0.0, with_alpha("#FFFFFF", 0.30))
            g.setColorAt(1.0, with_alpha("#FFFFFF", 0.22))
        else:
            g.setColorAt(0.0, mix(glass(220), tint, 0.10 if on else 0.0))
            g.setColorAt(1.0, glass(206))
        p.setBrush(g)
        p.drawRoundedRect(r, 26, 26)

        # 大图标（左上）：按设备名称手绘
        icon_color = tint if (on and not offline) else (
            with_alpha("#5E6B7E", 0.9) if offline else C.TEXT_2)
        ix, iy = int(r.x() + 26), int(r.y() + 20)
        p.setOpacity(0.55 if offline else 1.0)
        p.drawPixmap(ix, iy, icons.pixmap(d.icon_name, icon_color, 54))
        p.setOpacity(1.0)

        # 电源按钮（右上）
        if d.can_power:                               # 传感器没有开关，不画这个键
            btn = QRectF(r.right() - 70, r.y() + 20, 44, 44)
            if on:
                p.setBrush(QColor("#37C878"))
            else:
                p.setBrush(with_alpha("#FFFFFF", 0.85))
            p.drawEllipse(btn)
            ic = icons.pixmap("power", "#FFFFFF" if on else "#63707F", 20)
            p.drawPixmap(int(btn.x() + 12), int(btn.y() + 12), ic)
        elif d.kind.value == "vacuum" and not offline:
            # 扫地机：清扫按钮
            btn = QRectF(r.right() - 70, r.y() + 20, 44, 44)
            p.setBrush(with_alpha("#FFFFFF", 0.85))
            p.drawEllipse(btn)
            ic = icons.pixmap("vacuum", "#63707F", 22)
            p.drawPixmap(int(btn.x() + 11), int(btn.y() + 11), ic)

        # 名称 / 房间·状态（真实状态：亮着的灯显示亮度、空调显示模式温度等）
        name_color = with_alpha("#FFFFFF", 0.95) if offline else C.TEXT
        p.setPen(QColor(name_color))
        p.setFont(bold(17))
        name_rect = QRectF(r.x() + 26, r.bottom() - 84, r.width() - 52, 28)
        p.drawText(name_rect, Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(d.name, Qt.ElideRight,
                                                     int(name_rect.width())))
        st = d.status_text()
        trivial = st in ("已关闭", "待机", "关", "")
        if d.kind.value == "plug":
            trivial = True       # 插座不显示功率噪音
        sub = d.room if trivial else f"{d.room} | {st}"
        p.setPen(QColor(with_alpha("#FFFFFF", 0.72) if offline else C.TEXT_2))
        p.setFont(font(13))
        sub_rect = QRectF(r.x() + 26, r.bottom() - 52, r.width() - 52, 24)
        p.drawText(sub_rect, Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(sub, Qt.ElideRight,
                                                     int(sub_rect.width())))
        self.end_press_paint(p, active)

    # -------------------------------------------------------------- 交互
    def _btn_rect(self) -> QRectF:
        r = shadow_rect(self.width(), self.height(), 6)
        return QRectF(r.right() - 80, r.y() + 18, 60, 60)

    def mousePressEvent(self, event):
        # 卡片放在可拖动的网格里：点击/拖动都由网格视图统一处理，
        # 这样拖到别的格子上时卡片本身不会跑掉
        if event.button() == Qt.LeftButton:
            event.ignore()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        event.ignore()

    def mouseReleaseEvent(self, event):
        event.ignore()

    def mouseDoubleClickEvent(self, event):
        event.ignore()

    def hit_power(self, pos) -> bool:
        return self._btn_rect().contains(QPointF(pos))

    def activate(self, pos):
        """网格视图判定为「点击」时调用：电源键区切换开关，其余打开详情"""
        d = self.device
        if self.hit_power(pos):
            if d.can_power:
                self.toggle.emit(d.id)
            elif d.kind.value == "vacuum" and d.online:
                # 扫地机电源键 = 开始/暂停清扫
                from ..core.store import store
                state = d.get("state", "idle")
                store().set_props(
                    d.id, state="paused" if state == "cleaning" else "cleaning")
            return
        self.clicked.emit(d.id)

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


class DarkChip(QWidget, PressAnimMixin):
    """场景页深色环境条（图标在上、数值在下，对齐手机端）"""
    clicked = Signal(str)          # 发出 kind（temp/humidity/light_on/fan）

    def __init__(self, icon_name: str, text: str, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.95)
        self._icon = icon_name
        self._text = text
        self._clickable = False
        self.setFixedHeight(92)
        self.setCursor(Qt.ArrowCursor)

    def set_data(self, icon_name: str, text: str):
        self._icon = icon_name
        self._text = text
        self.update()

    def set_clickable(self, on: bool):
        self._clickable = bool(on)
        self.setCursor(Qt.PointingHandCursor if on else Qt.ArrowCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        r = QRectF(0, 2, self.width(), self.height() - 2)
        p.setPen(Qt.NoPen)
        p.setBrush(with_alpha("#3D5F8C", 0.42))
        p.drawRoundedRect(r, 22, 22)
        ic = icons.pixmap(self._icon, "#FFFFFF", 26)
        p.drawPixmap(int(r.center().x() - 13), int(r.y() + 16), ic)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(bold(15))
        p.drawText(QRectF(6, r.y() + 52, r.width() - 12, 26),
                   Qt.AlignCenter, self._text)
        self.end_press_paint(p, active)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self._clickable and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self._icon)

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


class TrendChart(QWidget):
    """单传感器真实趋势曲线：当前点 / 最高·最低数值标注 / 右侧刻度 / 底部时间轴"""

    def __init__(self, unit: str = "°", color: str = "#FF8A1F", parent=None):
        super().__init__(parent)
        self._unit = unit
        self._color = color
        self._times: list = []
        self._values: list = []
        self.setFixedHeight(230)
        self.setMinimumWidth(280)

    def set_data(self, times: list, values: list):
        self._times = times
        self._values = values
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = float(self.width()), float(self.height())
        if len(self._values) < 2:
            p.setPen(QColor(C.TEXT_2))
            p.setFont(font(13))
            p.drawText(self.rect(), Qt.AlignCenter,
                       "环境数据采集中…（每 15 秒同步一次，曲线随时间增长）")
            return

        left, right = 10.0, w - 52
        top, bottom = 30.0, h - 28
        vals = self._values
        vmin, vmax = min(vals), max(vals)
        if vmax - vmin < 0.5:
            vmax = vmin + 0.5
        pad = (vmax - vmin) * 0.18
        vmin, vmax = vmin - pad, vmax + pad

        def y_of(v):
            return bottom - (bottom - top) * ((v - vmin) / (vmax - vmin))

        # 网格 + 右侧刻度
        p.setPen(QPen(QColor(C.DIVIDER), 1, Qt.DashLine))
        p.setFont(font(10.5))
        for i in range(4):
            gy = top + (bottom - top) * i / 3
            p.drawLine(QPointF(left, gy), QPointF(right, gy))
            val = vmax - (vmax - vmin) * i / 3
            p.setPen(QColor(C.TEXT_3))
            p.drawText(QPointF(right + 8, gy + 4), f"{val:.1f}{self._unit}")

        n = len(vals)
        pts = []
        for j, v in enumerate(vals):
            x = left + (right - left) * (j / max(1, n - 1))
            pts.append(QPointF(x, y_of(v)))

        # 面积 + 曲线
        path = QPainterPath()
        path.moveTo(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        fill = QPainterPath(path)
        fill.lineTo(pts[-1].x(), bottom)
        fill.lineTo(pts[0].x(), bottom)
        fill.closeSubpath()
        g = QLinearGradient(0, top, 0, bottom)
        g.setColorAt(0.0, with_alpha(self._color, 0.30))
        g.setColorAt(1.0, with_alpha(self._color, 0.02))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(fill)
        p.setPen(QPen(QColor(self._color), 2.6, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        # 最高 / 最低：点 + 数值标签
        i_max = max(range(n), key=lambda j: vals[j])
        i_min = min(range(n), key=lambda j: vals[j])
        p.setFont(bold(12))
        for idx, above in ((i_max, True), (i_min, False)):
            pt = pts[idx]
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self._color))
            p.drawEllipse(pt, 4.5, 4.5)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(pt, 2.2, 2.2)
            label = f"{vals[idx]:.1f}{self._unit}"
            tw = QFontMetrics(p.font()).horizontalAdvance(label)
            ly = pt.y() - 14 if above else pt.y() + 22
            lx = max(left, min(right - tw, pt.x() - tw / 2))
            p.setPen(QColor(self._color))
            p.drawText(QPointF(lx, ly), label)

        # 当前点：大一点 + 白描边
        cur = pts[-1]
        p.setPen(QPen(QColor("#FFFFFF"), 2))
        p.setBrush(QColor(self._color))
        p.drawEllipse(cur, 6, 6)

        # 底部时间轴（真实采样时间）
        p.setPen(QColor(C.TEXT_3))
        p.setFont(font(10.5))
        import time as _time
        t0 = self._times[0]
        t1 = self._times[-1]
        labels = [(_time.strftime("%H:%M", _time.localtime(t0)), left),
                  (_time.strftime("%H:%M", _time.localtime((t0 + t1) / 2)),
                   (left + right) / 2),
                  ("现在", right - 30)]
        for text, x in labels:
            p.drawText(QPointF(x, h - 8), text)


class EnvChart(QWidget):
    """真实环境曲线（多房间温度/湿度，采样自云端状态轮询）"""
    ROOM_COLORS = ("#5470FF", "#22B8E6", "#37C878", "#FFB020",
                   "#FF7A5C", "#B07BFF", "#FF6FA5", "#7F8FA6")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.series: dict[str, list] = {}
        self.metric_name = "temperature"
        self.setFixedHeight(260)
        self.setMinimumWidth(320)

    def set_series(self, series: dict[str, list], metric: str = "temperature"):
        self.series = {k: v for k, v in series.items() if len(v) >= 2}
        self.metric_name = metric
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.series:
            p.setPen(QColor(C.TEXT_2))
            p.setFont(font(13))
            p.drawText(self.rect(), Qt.AlignCenter,
                       "环境数据采集中…（每 15 秒同步一次，曲线随时间增长）")
            return

        legend_y = 14.0
        chart_top = 44.0
        chart_bottom = self.height() - 18.0
        left, right = 8.0, float(self.width()) - 48

        all_vals = [v for vals in self.series.values() for v in vals]
        vmin, vmax = min(all_vals), max(all_vals)
        if vmax - vmin < 1.0:
            vmax = vmin + 1.0
        pad = (vmax - vmin) * 0.15
        vmin, vmax = vmin - pad, vmax + pad

        # 图例（白卡上：深色文字）
        lx = 4.0
        p.setFont(font(12))
        for i, (room, vals) in enumerate(self.series.items()):
            color = QColor(self.ROOM_COLORS[i % len(self.ROOM_COLORS)])
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(lx + 4, legend_y + 6), 4, 4)
            p.setPen(QColor(C.TEXT))
            label = f"{room} {vals[-1]:.1f}°" if self.metric_name == "temperature" \
                else f"{room} {vals[-1]:.0f}%"
            fm = QFontMetrics(p.font())
            p.drawText(QPointF(lx + 14, legend_y + 11), label)
            lx += fm.horizontalAdvance(label) + 24

        # 网格 + 刻度
        p.setPen(QPen(QColor(C.DIVIDER), 1, Qt.DashLine))
        for i in range(4):
            gy = chart_top + (chart_bottom - chart_top) * i / 3
            p.drawLine(QPointF(left, gy), QPointF(right, gy))
        unit = "°" if self.metric_name == "temperature" else "%"
        p.setPen(QColor(C.TEXT_3))
        p.setFont(font(11))
        for i in range(4):
            gy = chart_top + (chart_bottom - chart_top) * i / 3
            val = vmax - (vmax - vmin) * i / 3
            p.drawText(QPointF(right + 8, gy + 4), f"{val:.1f}{unit}")

        # 曲线（纯线，不填充——画笔状态不能漏刷子，否则路径被隐式闭合填成三角）
        for i, (room, vals) in enumerate(self.series.items()):
            color = QColor(self.ROOM_COLORS[i % len(self.ROOM_COLORS)])
            n = len(vals)
            pts = []
            for j, v in enumerate(vals):
                x = left + (right - left) * (j / max(1, n - 1))
                y = chart_bottom - (chart_bottom - chart_top) * \
                    ((v - vmin) / (vmax - vmin))
                pts.append(QPointF(x, y))
            if len(pts) > 1:
                path = QPainterPath()
                path.moveTo(pts[0])
                for pt in pts[1:]:
                    path.lineTo(pt)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(color, 2.6, Qt.SolidLine, Qt.RoundCap))
                p.drawPath(path)
                p.setBrush(color)
                p.setPen(QPen(QColor("#FFFFFF"), 1.6))
                p.drawEllipse(pts[-1], 4.2, 4.2)


class LightRoomCard(QWidget, PressAnimMixin):
    """照明分区：每个房间一张小卡（N 个灯亮着 + 全开/全关）"""
    allOff = Signal(str)     # room
    allOn = Signal(str)      # room
    openPage = Signal(str)   # 点卡片主体 → 照明详情页

    def __init__(self, room: str, lights_on: int, total: int, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.95)
        self._room = room
        self._on = lights_on
        self._total = total
        self.setFixedSize(228, 150)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        r = QRectF(0, 4, self.width(), self.height() - 4)
        p.setPen(Qt.NoPen)
        p.setBrush(glass(212))
        p.drawRoundedRect(r, 22, 22)

        p.setPen(QColor(C.TEXT))
        p.setFont(bold(16))
        p.drawText(QRectF(18, 14, r.width() - 36, 26), Qt.AlignVCenter, self._room)
        p.setPen(QColor(C.TEXT_2))
        p.setFont(font(12))
        sub = f"{self._on} 个灯亮着" if self._on else "灯全关着"
        p.drawText(QRectF(18, 42, r.width() - 36, 20), Qt.AlignVCenter, sub)

        # 全开 / 全关 两个圆形按钮
        on_btn = QRectF(18, r.height() - 62, 44, 44)
        off_btn = QRectF(74, r.height() - 62, 44, 44)
        p.setBrush(QColor("#FFC24B") if self._on else with_alpha("#FFFFFF", 0.9))
        p.drawEllipse(on_btn)
        p.drawPixmap(int(on_btn.x() + 11), int(on_btn.y() + 11),
                     icons.pixmap("light_on", "#FFFFFF" if self._on else "#8A94A6", 22))
        p.setBrush(with_alpha("#FFFFFF", 0.9))
        p.drawEllipse(off_btn)
        p.drawPixmap(int(off_btn.x() + 11), int(off_btn.y() + 11),
                     icons.pixmap("light", "#8A94A6", 22))
        self.end_press_paint(p, active)

    def _on_rect(self) -> QRectF:
        return QRectF(18, self.height() - 62, 44, 44)

    def _off_rect(self) -> QRectF:
        return QRectF(74, self.height() - 62, 44, 44)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        pos = event.position()
        if not self.rect().contains(pos.toPoint()):
            return
        if self._on_rect().contains(pos):
            self.allOn.emit(self._room)
        elif self._off_rect().contains(pos):
            self.allOff.emit(self._room)
        else:
            self.openPage.emit(self._room)

