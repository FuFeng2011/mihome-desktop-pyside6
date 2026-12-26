# -*- coding: utf-8 -*-
"""设备卡片：小卡片 / 大卡片（带内联滑杆）/ 场景卡片 / 自动化卡片"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFontMetrics, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)
from PySide6.QtWidgets import QWidget

from .. import icons
from .. import theme
from ..core.models import Device, DeviceKind
from ..theme import C, bold, font, glass, medium, mix, with_alpha
from ..anim import PressAnimMixin
from .basic import MiSwitch, paint_soft_shadow, shadow_rect
from .sliders import GlowSlider


def _elide(p: QPainter, rect: QRectF, text: str, font_, align=Qt.AlignLeft):
    metrics = QFontMetrics(font_)
    elided = metrics.elidedText(text, Qt.ElideRight, int(rect.width()))
    p.setFont(font_)
    p.drawText(rect, align | Qt.AlignVCenter, elided)


class DeviceTile(QWidget, PressAnimMixin):
    """首页小设备卡片"""
    clicked = Signal(str)
    toggle = Signal(str)

    def __init__(self, device: Device, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.955)
        self.device = device
        self._appear = 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(148)
        self.setMinimumWidth(176)

    def set_device(self, device: Device):
        self.device = device
        self.update()

    def refresh(self):
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)

        r = shadow_rect(self.width(), self.height(), 4)
        paint_soft_shadow(p, r, theme.TILE_RADIUS, 0.06, dy=6)
        p.setPen(Qt.NoPen)
        p.setBrush(glass(218))
        p.drawRoundedRect(r, theme.TILE_RADIUS, theme.TILE_RADIUS)

        d = self.device
        tint = d.tint
        on = d.powered

        # 图标底
        icon_rect = QRectF(r.x() + 18, r.y() + 16, 46, 46)
        p.setBrush(with_alpha(tint, 0.14 if on else 0.10))
        p.drawRoundedRect(icon_rect, 15, 15)
        p.drawPixmap(int(icon_rect.x() + 11), int(icon_rect.y() + 11),
                     icons.pixmap(d.icon_name, tint if on else C.TEXT_2, 24))

        # 电源键（只读设备不画）
        if d.can_power:
            pw = QRectF(r.right() - 52, r.y() + 18, 30, 30)
            p.setBrush(QColor(tint) if on else QColor("#EFF1F5"))
            p.drawEllipse(pw)
            p.drawPixmap(int(pw.x() + 7), int(pw.y() + 7),
                         icons.pixmap("power", "#FFFFFF" if on else C.TEXT_3, 16))

        # 名称 / 状态
        p.setPen(QColor(C.TEXT))
        _elide(p, QRectF(r.x() + 18, r.y() + 76, r.width() - 36, 20), d.name, bold(13.5))
        p.setPen(QColor(C.TEXT_2 if on else C.TEXT_3))
        _elide(p, QRectF(r.x() + 18, r.y() + 98, r.width() - 36, 18), d.status_text(), font(11.5))

        # 底部状态条（有亮度/开度时显示迷你进度）
        key = {"light": "brightness", "curtain": "open", "fan": "level",
               "humidifier": "mist"}.get(d.kind.value)
        if key and key in d.props:
            mini = QRectF(r.x() + 18, r.bottom() - 18, r.width() - 36, 5)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#EEF1F5"))
            p.drawRoundedRect(mini, 2.5, 2.5)
            maxi = {"brightness": 100, "open": 100, "level": 10,
                    "mist": 3}.get(key, 100)
            ratio = min(1.0, float(d.props.get(key, 0)) / max(1, maxi))
            if ratio > 0.01:
                fill = QRectF(mini.x(), mini.y(), mini.width() * ratio, mini.height())
                p.setBrush(QColor(tint) if on else QColor("#C9D2DD"))
                p.drawRoundedRect(fill, 2.5, 2.5)

        self.end_press_paint(p, active)

    def _pw_rect(self) -> QRectF:
        r = shadow_rect(self.width(), self.height(), 4)
        return QRectF(r.right() - 58, r.y() + 12, 42, 42)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if not self.rect().contains(event.position().toPoint()):
            return
        if self.device.can_power and self._pw_rect().contains(event.position()):
            self.toggle.emit(self.device.id)
        else:
            self.clicked.emit(self.device.id)

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


class HeroDeviceCard(QWidget, PressAnimMixin):
    """首页大卡片：设备概览 + 内联滑杆"""
    clicked = Signal(str)
    toggle = Signal(str)
    slider_commit = Signal(str, float)

    def __init__(self, device: Device, *, slider_prop: str, slider_min: float,
                 slider_max: float, slider_suffix: str = "", parent=None):
        super().__init__(parent)
        self.init_press_anim(0.985)
        self.device = device
        self._prop = slider_prop
        self._suffix = slider_suffix
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(178)

        self._switch = MiSwitch(device.powered, on_color=device.tint, parent=self)
        self._switch.toggled.connect(lambda _v: self.toggle.emit(self.device.id))

        self._slider = GlowSlider(slider_min, slider_max,
                                  float(device.props.get(slider_prop, slider_min)),
                                  height=40, groove=12,
                                  fill_colors=(device.tint, mix(device.tint, "#FFFFFF", 0.35).name()),
                                  glow_color=device.tint, parent=self)
        self._slider.valueCommit.connect(self._on_slider)

        self._hook_events(self._switch)
        self._hook_events(self._slider)

    def _hook_events(self, w):
        w.installEventFilter(self)

    def eventFilter(self, obj, event):
        # 子控件事件不影响卡片点击判定
        return False

    def set_device(self, device: Device):
        self.device = device
        self._switch.set_checked(device.powered, notify=False)
        self._slider.set_value(float(device.props.get(self._prop, 0)), animate=True)
        self.update()

    def refresh(self):
        d = self.device
        self._switch.set_checked(d.powered, animate=False, notify=False)
        self._slider.set_value(float(d.props.get(self._prop, 0)), animate=True)
        self.update()

    def _on_slider(self, v):
        self.slider_commit.emit(self.device.id, v)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        r = shadow_rect(self.width(), self.height(), 6)
        self._switch.move(int(r.right() - 62), int(r.y() + 18))
        self._slider.setGeometry(int(r.x() + 12), int(r.bottom() - 52),
                                 int(r.width() - 24), 40)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        d = self.device
        tint = d.tint
        on = d.powered

        r = shadow_rect(self.width(), self.height(), 6)
        paint_soft_shadow(p, r, theme.CARD_RADIUS, 0.07, dy=8)
        p.setPen(Qt.NoPen)

        # 背景：玻璃白 + 顶部彩色微渐变
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        g.setColorAt(0.0, mix(glass(216), tint, 0.07 if on else 0.0))
        g.setColorAt(1.0, glass(206))
        p.setBrush(g)
        p.drawRoundedRect(r, theme.CARD_RADIUS, theme.CARD_RADIUS)

        # 图标
        icon_rect = QRectF(r.x() + 12, r.y() + 16, 52, 52)
        p.setBrush(with_alpha(tint, 0.15 if on else 0.10))
        p.drawRoundedRect(icon_rect, 17, 17)
        p.drawPixmap(int(icon_rect.x() + 13), int(icon_rect.y() + 13),
                     icons.pixmap(d.icon_name, tint if on else C.TEXT_2, 26))

        p.setPen(QColor(C.TEXT))
        p.setFont(bold(15.5))
        p.drawText(QRectF(r.x() + 78, r.y() + 20, r.width() - 150, 22), Qt.AlignVCenter, d.name)
        p.setPen(QColor(C.TEXT_2))
        p.setFont(font(11.5))
        p.drawText(QRectF(r.x() + 78, r.y() + 44, r.width() - 150, 18), Qt.AlignVCenter, d.status_text())

        # 大数值
        val = d.props.get(self._prop, "")
        big = f"{val}{self._suffix}"
        p.setPen(QColor(C.TEXT if on else C.TEXT_3))
        p.setFont(bold(30))
        p.drawText(QRectF(r.x() + 12, r.y() + 76, r.width() - 24, 40), Qt.AlignVCenter, big)

        self.end_press_paint(p, active)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.device.id)

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


class SceneChip(QWidget, PressAnimMixin):
    """首页快捷场景条目"""
    clicked = Signal(str)

    def __init__(self, scene_id: str, name: str, icon_name: str,
                 colors: tuple[str, str], parent=None):
        super().__init__(parent)
        self.init_press_anim(0.95)
        self.scene_id = scene_id
        self._name = name
        self._icon = icon_name
        self._colors = colors
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(132, 66)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        r = QRectF(0, 2, self.width(), self.height() - 2)

        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(self._colors[0]))
        g.setColorAt(1, QColor(self._colors[1]))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 18, 18)

        # 高光
        p.setBrush(with_alpha("#FFFFFF", 0.13))
        p.drawEllipse(QPointF(r.x() + r.width() * 0.78, r.y() + 6), 34, 24)

        p.drawPixmap(int(r.x() + 14), int(r.y() + 13),
                     icons.pixmap(self._icon, "#FFFFFF", 20))
        p.setPen(QColor("#FFFFFF"))
        p.setFont(bold(13))
        p.drawText(QRectF(r.x() + 14, r.y() + 34, r.width() - 24, 22),
                   Qt.AlignVCenter, self._name)
        self.end_press_paint(p, active)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.scene_id)

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


class SceneCard(QWidget, PressAnimMixin):
    """智能页的大场景卡片"""
    run_clicked = Signal(str)
    edit_clicked = Signal(str)

    def __init__(self, scene_id: str, name: str, icon_name: str,
                 colors: tuple[str, str], parent=None):
        super().__init__(parent)
        self.init_press_anim(0.97)
        self.scene_id = scene_id
        self._name = name
        self._icon = icon_name
        self._colors = colors
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(300)     # 列宽自适应：卡片自己撑满整列
        self.setFixedHeight(164)
        self._run_hover = False

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        r = QRectF(0, 4, self.width(), self.height() - 4)
        pad = 26

        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(self._colors[0]))
        g.setColorAt(1, QColor(self._colors[1]))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 22, 22)
        p.setBrush(with_alpha("#FFFFFF", 0.12))
        p.drawEllipse(QPointF(r.width() - 56, 12), 72, 52)

        # 图标圆（左上，与文字块垂直居中）
        cir = QRectF(pad, pad, 54, 54)
        p.setBrush(with_alpha("#FFFFFF", 0.24))
        p.drawEllipse(cir)
        p.drawPixmap(int(cir.x() + 14), int(cir.y() + 14),
                     icons.pixmap(self._icon, "#FFFFFF", 26))

        tx = cir.right() + 16
        self_tw = r.width() - tx - pad - 96        # 右侧给执行按钮留位
        p.setPen(QColor("#FFFFFF"))
        p.setFont(bold(17))
        p.drawText(QRectF(tx, cir.y() + 2, self_tw, 26), Qt.AlignVCenter, self._name)
        p.setFont(font(11.5))
        p.setPen(with_alpha("#FFFFFF", 0.82))
        p.drawText(QRectF(tx, cir.y() + 30, self_tw, 20), Qt.AlignVCenter, "点击执行场景")

        # 执行按钮（右下）
        btn = self._run_rect()
        p.setBrush(with_alpha("#FFFFFF", 0.92))
        p.drawRoundedRect(btn, 18, 18)
        p.setPen(QColor(self._colors[1]))
        p.setFont(bold(13))
        p.drawText(btn, Qt.AlignCenter, "执行")
        self.end_press_paint(p, active)

    def _run_rect(self) -> QRectF:
        return QRectF(self.width() - 110, self.height() - 60, 84, 36)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if not self.rect().contains(event.position().toPoint()):
            return
        if self._run_rect().contains(event.position()):
            self.run_clicked.emit(self.scene_id)
        else:
            self.edit_clicked.emit(self.scene_id)

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


class AutomationCard(QWidget, PressAnimMixin):
    """自动化列表卡片"""
    clicked = Signal(str)
    toggle = Signal(str)

    def __init__(self, auto_id: str, name: str, icon_name: str, condition: str,
                 action: str, enabled: bool = True, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.985)
        self.auto_id = auto_id
        self._name = name
        self._icon = icon_name
        self._cond = condition
        self._act = action
        self._enabled = enabled
        self._t = 1.0 if enabled else 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(96)

    def set_enabled(self, enabled: bool):
        self._enabled = enabled
        from ..anim import tween
        tween(self._t, 1.0 if enabled else 0.0, 240, on_update=self._set_t, parent=self)

    def _set_t(self, v):
        self._t = float(v)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        r = shadow_rect(self.width(), self.height(), 4)
        paint_soft_shadow(p, r, theme.TILE_RADIUS, 0.05, dy=6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C.CARD))
        p.drawRoundedRect(r, theme.TILE_RADIUS, theme.TILE_RADIUS)

        # 图标
        icon_rect = QRectF(r.x() + 10, r.y() + 16, 50, 50)
        tint = mix(C.TEXT_3, C.ACCENT, self._t)
        p.setBrush(with_alpha(tint.name(), 0.13))
        p.drawRoundedRect(icon_rect, 16, 16)
        p.drawPixmap(int(icon_rect.x() + 13), int(icon_rect.y() + 13),
                     icons.pixmap(self._icon, tint.name(), 24))

        x = r.x() + 74
        p.setPen(QColor(C.TEXT))
        p.setFont(bold(14))
        p.drawText(QRectF(x, 14, r.width() - 84, 22), Qt.AlignVCenter, self._name)

        # 条件 → 动作
        y = 40
        p.setFont(font(11))
        fm = p.fontMetrics()
        p.setBrush(with_alpha(C.ACCENT, 0.10))
        cw = fm.horizontalAdvance("如果") + 16
        p.drawRoundedRect(QRectF(x, y, cw, 18), 9, 9)
        p.setPen(QColor(C.ACCENT))
        p.drawText(QRectF(x, y, cw, 18), Qt.AlignCenter, "如果")
        p.setPen(QColor(C.TEXT_2))
        p.drawText(QRectF(x + cw + 6, y, r.right() - 90 - (x + cw + 6), 18),
                   Qt.AlignVCenter, self._cond)

        y2 = 62
        p.setBrush(with_alpha("#FF8A1F", 0.12))
        aw = fm.horizontalAdvance("就") + 16
        p.drawRoundedRect(QRectF(x, y2, aw, 18), 9, 9)
        p.setPen(QColor("#FF8A1F"))
        p.drawText(QRectF(x, y2, aw, 18), Qt.AlignCenter, "就")
        p.setPen(QColor(C.TEXT_2))
        p.drawText(QRectF(x + aw + 6, y2, r.right() - 90 - (x + aw + 6), 18),
                   Qt.AlignVCenter, self._act)

        # 开关
        sw = QRectF(r.right() - 68, r.y() + 30, 50, 29)
        track = mix("#E4E7EC", C.ACCENT, self._t)
        p.setBrush(track)
        p.drawRoundedRect(sw, sw.height() / 2, sw.height() / 2)
        d = sw.height() - 6
        kx = sw.x() + 3 + (sw.width() - d - 6) * self._t
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(kx, sw.y() + 3, d, d))

        self.end_press_paint(p, active)

    def _sw_rect(self) -> QRectF:
        r = shadow_rect(self.width(), self.height(), 4)
        return QRectF(r.right() - 80, r.y() + 20, 70, 48)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if not self.rect().contains(event.position().toPoint()):
            return
        if self._sw_rect().contains(event.position()):
            self.toggle.emit(self.auto_id)
        else:
            self.clicked.emit(self.auto_id)

    def leaveEvent(self, event):
        self.press_leaveEvent(event)
