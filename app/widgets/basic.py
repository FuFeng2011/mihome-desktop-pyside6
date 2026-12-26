# -*- coding: utf-8 -*-
"""基础控件：卡片 / 按钮 / 开关 / 导航头 / Toast / 底部弹窗"""

from __future__ import annotations

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QRectF, QSize, Qt, Signal)
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel,
                               QLayout, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from .. import theme
from ..theme import C, bold, color, font, medium, mix, with_alpha
from ..anim import PressAnimMixin, tween, safe_stop
from .. import icons


# ------------------------------------------------------------------ 阴影
# 自绘阴影外扩余量：阴影 rect 会向四周扩散 ~9.2px（底部含 dy 下沉 ~12px），
# widget 的 paintEvent 会把超出边界的阴影硬切成直线 —— 故卡片绘制矩形
# 统一内缩，给阴影留出完整渲染空间
SHADOW_PAD = 10.0
SHADOW_PAD_B = 14.0


def paint_soft_shadow(p: QPainter, rect: QRectF, radius: float, alpha: float = 0.07,
                      dy: float = 8.0):
    """轻量手绘阴影（避免大量 QGraphicsDropShadowEffect 开销）"""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    steps = 4
    for i in range(steps):
        spread = 2 + i * 2.4
        a = alpha * (1.0 - i / steps) * 0.55
        p.setBrush(QColor(40, 55, 85, int(255 * a)))
        p.drawRoundedRect(rect.adjusted(-spread, dy - spread * 0.2 + i * 1.2,
                                        spread, spread + dy * 0.35),
                          radius + spread * 0.6, radius + spread * 0.6)
    p.restore()


def shadow_rect(w: float, h: float, top: float = 6.0) -> QRectF:
    """卡片统一绘制矩形：内缩 SHADOW_PAD，避免阴影被 widget 边界裁切"""
    return QRectF(SHADOW_PAD, top, w - 2 * SHADOW_PAD, h - top - SHADOW_PAD_B)


class Card(QWidget):
    """白色圆角卡片，自带柔和阴影，内部提供垂直布局"""

    def __init__(self, parent=None, radius: float = theme.CARD_RADIUS,
                 fill: str = C.CARD, shadow_alpha: float = 0.07, padding: float = 18):
        super().__init__(parent)
        self._radius = radius
        self._fill = fill
        self._shadow_alpha = shadow_alpha
        self._padding = padding
        self.setAttribute(Qt.WA_StyledBackground, False)

    @property
    def body(self) -> QLayout:
        lay = self.layout()
        if lay is None:
            lay = QVBoxLayout(self)
            lay.setContentsMargins(int(self._padding + SHADOW_PAD), int(self._padding),
                                   int(self._padding + SHADOW_PAD),
                                   int(self._padding + SHADOW_PAD_B))
            lay.setSpacing(10)
        return lay

    def set_fill(self, fill: str):
        self._fill = fill
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = shadow_rect(self.width(), self.height(), 6)
        paint_soft_shadow(p, r, self._radius, self._shadow_alpha)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self._fill))
        p.drawRoundedRect(r, self._radius, self._radius)


# ------------------------------------------------------------------ 按钮
class PressButton(QWidget, PressAnimMixin):
    """胶囊按钮：渐变/纯色、按压缩放、点击涟漪"""
    clicked = Signal()

    def __init__(self, text: str = "", *, fg: str = C.TEXT_INV,
                 bg: str = C.ACCENT, bg2: str | None = None, radius: float = theme.PILL_RADIUS,
                 height: float = 44, icon_name: str | None = None,
                 outline: bool = False, parent=None):
        super().__init__(parent)
        self.init_press_anim(scale=0.96)
        self._text = text
        self._fg = fg
        self._bg = bg
        self._bg2 = bg2
        self._radius = radius
        self._h = height
        self._icon = icon_name
        self._outline = outline
        self._ripple = 0.0
        self._ripple_a = 0.0
        self._ripple_pos = QPointF(0, 0)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(height)

    def set_text(self, text: str):
        self._text = text
        self.update()

    def sizeHint(self):
        fm = QFontMetrics(font(14))
        w = fm.horizontalAdvance(self._text) + 46 + (22 if self._icon else 0)
        return QSize(max(96, w), self._h)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        rect = QRectF(0, (self.height() - self._h) / 2, self.width(), self._h)

        if self._outline:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(self._bg), 1.6))
            p.drawRoundedRect(rect, self._radius, self._radius)
        else:
            p.setPen(Qt.NoPen)
            if self._bg2:
                g = QLinearGradient(rect.topLeft(), rect.bottomRight())
                g.setColorAt(0, QColor(self._bg))
                g.setColorAt(1, QColor(self._bg2))
                p.setBrush(g)
            else:
                p.setBrush(QColor(self._bg))
            p.drawRoundedRect(rect, self._radius, self._radius)

        # 涟漪
        if self._ripple_a > 0.01:
            rr = self._ripple
            g = QRadialGradient(self._ripple_pos, rr)
            g.setColorAt(0, with_alpha("#FFFFFF", 0.45 * self._ripple_a))
            g.setColorAt(1, with_alpha("#FFFFFF", 0.0))
            p.setBrush(g)
            p.setPen(Qt.NoPen)
            p.drawEllipse(self._ripple_pos, rr, rr)

        # 内容
        fm = QFontMetrics(font(14))
        tw = fm.horizontalAdvance(self._text)
        iw = 20 if self._icon else 0
        total = tw + iw + (8 if self._icon else 0)
        x = rect.x() + (rect.width() - total) / 2
        if self._icon:
            p.drawPixmap(int(x), int(rect.center().y() - 10),
                         icons.pixmap(self._icon, self._fg, 20))
            x += iw + 8
        p.setPen(QColor(self._fg))
        p.setFont(bold(14))
        p.drawText(QRectF(x, rect.y(), tw + 2, rect.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   self._text)
        self.end_press_paint(p, active)

    def mousePressEvent(self, event):
        # 先触发业务，再播放动效——动效异常绝不能阻断点击
        if event.button() == Qt.LeftButton:
            self._fired = True
            self.clicked.emit()
        else:
            self._fired = False
        try:
            self.press_mousePressEvent(event)
            self._ripple_pos = event.position()
            self._ripple = 0.0
            tween(0, max(self.width(), self.height()) * 1.25, 420,
                  on_update=self._set_ripple, parent=self)
            tween(1.0, 0.0, 420, on_update=self._set_ripple_a, parent=self)
        except RuntimeError:
            pass

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if not getattr(self, "_fired", False):
            if self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
        self._fired = False

    def leaveEvent(self, event):
        self.press_leaveEvent(event)

    def _set_ripple(self, v):
        self._ripple = v
        self.update()

    def _set_ripple_a(self, v):
        self._ripple_a = v
        self.update()


class IconButton(QWidget, PressAnimMixin):
    """圆形图标按钮"""
    clicked = Signal()

    def __init__(self, icon_name: str, *, size: float = 40, fg: str = C.TEXT,
                 bg: str | None = "#EFF1F5", icon_size: float = 20, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.92)
        self._icon = icon_name
        self._fg = fg
        self._bg = bg
        self._size = size
        self._icon_size = icon_size
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(size, size)

    def set_icon(self, name: str, fg: str | None = None):
        self._icon = name
        if fg:
            self._fg = fg
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        r = QRectF(0, 0, self.width(), self.height())
        if self._bg:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self._bg))
            p.drawEllipse(r)
        p.drawPixmap(int(r.center().x() - self._icon_size / 2),
                     int(r.center().y() - self._icon_size / 2),
                     icons.pixmap(self._icon, self._fg, int(self._icon_size)))
        self.end_press_paint(p, active)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


# ------------------------------------------------------------------ 开关
class MiSwitch(QWidget):
    toggled = Signal(bool)

    def __init__(self, checked: bool = False, *, on_color: str = C.ACCENT,
                 scale: float = 1.0, parent=None):
        super().__init__(parent)
        self._checked = checked
        self._on_color = on_color
        self._t = 1.0 if checked else 0.0
        self._anim = None
        self.setCursor(Qt.PointingHandCursor)
        self._w = 50 * scale
        self._h = 29 * scale
        self.setFixedSize(self._w, self._h)

    @property
    def checked(self) -> bool:
        return self._checked

    def set_checked(self, checked: bool, animate: bool = True, notify: bool = True):
        checked = bool(checked)
        if checked == self._checked and self._anim is None:
            return
        self._checked = checked
        target = 1.0 if checked else 0.0
        if animate:
            self._anim = safe_stop(self._anim)
            self._anim = tween(self._t, target, 240,
                               easing=QEasingCurve.OutCubic,
                               on_update=self._set_t, parent=self)
        else:
            self._set_t(target)
        if notify:
            self.toggled.emit(checked)

    def _set_t(self, v):
        self._t = v
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        track = mix("#E4E7EC", self._on_color, self._t)
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(r, 12, 12)
        # 高光
        p.setBrush(with_alpha("#FFFFFF", 0.18))
        p.drawRoundedRect(QRectF(1.5, 1.5, r.width() - 3, r.height() * 0.42),
                          r.height(), r.height())
        d = r.height() - 6
        x = 3 + (r.width() - d - 6) * self._t
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, 3, d, d))

    def mousePressEvent(self, event):
        self.set_checked(not self._checked)


# ------------------------------------------------------------------ 导航头
class NavHeader(QWidget):
    """页面顶部导航：返回 / 标题 / 右侧插槽"""

    back_clicked = Signal()

    def __init__(self, title: str = "", subtitle: str = "", *, show_back: bool = True,
                 parent=None):
        super().__init__(parent)
        self.setFixedHeight(64)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(theme.PAGE_MARGIN - 10, 8, theme.PAGE_MARGIN - 10, 8)
        lay.setSpacing(12)

        if show_back:
            back = IconButton("back", size=40, bg="#EFF1F5")
            back.clicked.connect(self.back_clicked.emit)
            lay.addWidget(back)
        else:
            lay.addSpacing(8)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        self.title_label = QLabel(title)
        self.title_label.setFont(bold(18))
        self.title_label.setStyleSheet(f"color:{C.TEXT}")
        titles.addWidget(self.title_label)
        self.sub_label = QLabel(subtitle)
        self.sub_label.setFont(font(11.5))
        self.sub_label.setStyleSheet(f"color:{C.TEXT_2}")
        self.sub_label.setVisible(bool(subtitle))
        titles.addWidget(self.sub_label)
        titles.addStretch()
        lay.addLayout(titles)
        lay.addStretch()

        self.right = QHBoxLayout()
        self.right.setSpacing(10)
        lay.addLayout(self.right)

    def set_title(self, title: str, subtitle: str = ""):
        self.title_label.setText(title)
        self.sub_label.setText(subtitle)
        self.sub_label.setVisible(bool(subtitle))


# ------------------------------------------------------------------ 文本辅助
class SectionLabel(QWidget):
    def __init__(self, text: str, action: str | None = None, parent=None, *,
                 light: bool = False):
        """light=True：压在天空渐变上（白字）；默认给白卡片用（深字）"""
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 10, 4, 6)
        lab = QLabel(text)
        lab.setFont(bold(16))
        lab.setStyleSheet(f"color:{'#FFFFFF' if light else C.TEXT}")
        lay.addWidget(lab)
        lay.addStretch()
        if action:
            a = QLabel(action)
            a.setFont(font(12))
            a.setStyleSheet(f"color:{'rgba(255,255,255,170)' if light else C.TEXT_2}")
            lay.addWidget(a)


class Toast(QWidget):
    def __init__(self, parent: QWidget, message: str):
        super().__init__(parent)
        self._message = message
        self._alpha = 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        fm = QFontMetrics(medium(13.5))
        w = min(parent.width() - 80, fm.horizontalAdvance(message) + 56)
        self.resize(int(w), 46)
        self._base_y = int(parent.height() * 0.82)
        self.move(int((parent.width() - w) / 2), self._base_y)
        self.show()
        tween(0, 1, 220, on_update=self._set_a, parent=self)
        tween(0, -18, 1600, on_update=self._set_y, parent=self,
              on_finished=self._fade_out)

    def _set_a(self, v):
        self._alpha = v
        self.update()

    def _set_y(self, v):
        self.move(self.x(), int(self._base_y + v))

    def _fade_out(self):
        tween(self._alpha, 0, 320, on_update=self._set_a, parent=self,
              on_finished=self.deleteLater)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(max(0.0, min(1.0, self._alpha)))
        r = QRectF(0, 0, self.width(), self.height())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(28, 32, 40, 216))
        p.drawRoundedRect(r, 12, 12)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(medium(13.5))
        p.drawText(r, Qt.AlignCenter, self._message)


def toast(widget: QWidget, message: str):
    win = widget.window()
    if win is not None and hasattr(win, "show_toast"):
        win.show_toast(message)
    else:
        Toast(win if win else widget, message)


# ------------------------------------------------------------------ 底部弹窗
class BottomSheet(QWidget):
    """从底部滑出的面板 + 半透明遮罩"""

    def __init__(self, parent: QWidget, content: QWidget, title: str = "",
                 max_height_ratio: float = 0.82):
        super().__init__(parent)
        self._content = content
        self._title = title
        self._ratio = max_height_ratio
        self._dim = 0.0
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._panel = QWidget(self)
        self._panel.setObjectName("sheetPanel")
        lay = QVBoxLayout(self._panel)
        lay.setContentsMargins(26, 12, 26, 24)
        lay.setSpacing(14)

        handle = QFrame()
        handle.setFixedSize(44, 5)
        handle.setStyleSheet("background:#DDE1E7;border-radius:2.5px;")
        hl = QHBoxLayout()
        hl.addStretch()
        hl.addWidget(handle)
        hl.addStretch()
        lay.addLayout(hl)

        if title:
            head = QHBoxLayout()
            t = QLabel(title)
            t.setFont(bold(17))
            t.setStyleSheet(f"color:{C.TEXT}")
            head.addWidget(t)
            head.addStretch()
            close = IconButton("close", size=34, bg="#EFF1F5", icon_size=16)
            close.clicked.connect(self.close_sheet)
            head.addWidget(close)
            lay.addLayout(head)

        lay.addWidget(content, 1)
        content.show()

        self._update_geometry()
        ph = self._panel.height()
        self._panel.move(int((self.width() - self._panel.width()) / 2), self.height())
        self.raise_()
        self.show()
        tween(0, 1, 300, on_update=self._set_dim, parent=self)
        tween(self.height(), self.height() - ph, 360,
              easing=QEasingCurve.OutCubic,
              on_update=self._set_panel_y, parent=self)

    def refit(self):
        """内容变高变矮后重新量高（级联选择会一层层往下加）"""
        if getattr(self, "_closing", False):
            return
        lay = self._content.layout()
        if lay is not None:
            lay.activate()
        self._content.adjustSize()
        self._update_geometry()
        self._panel.move(self._panel.x(), self.height() - self._panel.height())

    def _update_geometry(self):
        if not hasattr(self, "_panel"):
            return
        self.setGeometry(self.parent().rect())
        ph = min(int(self.parent().height() * self._ratio),
                 self._content.sizeHint().height() + 96)
        ph = max(ph, 180)
        self._panel.setFixedWidth(min(int(self.parent().width() * 0.86), 720))
        self._panel.setFixedHeight(ph)

    def _set_dim(self, v):
        self._dim = v
        self.update()

    def _set_panel_y(self, y):
        self._panel.move(self._panel.x(), int(y))

    def close_sheet(self):
        if getattr(self, "_closing", False):
            return
        self._closing = True
        tween(self._dim, 0, 240, on_update=self._set_dim, parent=self)
        tween(self._panel.y(), self.height(), 300, on_update=self._set_panel_y,
              parent=self, on_finished=self.deleteLater)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_geometry()

    def mousePressEvent(self, event):
        if not self._panel.geometry().contains(event.position().toPoint()):
            self.close_sheet()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 20, 30, int(120 * self._dim)))
        p.drawRect(self.rect())
        # 面板圆角背景
        r = QRectF(self._panel.geometry())
        path = QPainterPath()
        path.addRoundedRect(r, 26, 26)
        p.setBrush(QColor("#FFFFFF"))
        p.drawPath(path)


def open_sheet(window: QWidget, content: QWidget, title: str = "") -> BottomSheet:
    return BottomSheet(window, content, title)


# ------------------------------------------------------------------ 滚动页容器
class _Body(QVBoxLayout):
    """页面内容布局：末尾永远压着一个弹性占位。

    QScrollArea 的 widgetResizable 会把容器拉满视口，没有这个占位时
    多出来的高度会平摊给每张卡，窗口一拉高卡片就被撑成一大片空白。
    各页面都是先建 ScrollPage 再往里 addWidget，所以每次加入后把占位挪回末尾。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tail = QWidget()
        self._tail.setStyleSheet("background:transparent;")
        self._tail.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        super().addWidget(self._tail, 1)

    def _pin(self):
        if self.indexOf(self._tail) != self.count() - 1:
            super().removeWidget(self._tail)
            super().addWidget(self._tail, 1)

    def addWidget(self, *a, **k):
        super().addWidget(*a, **k)
        self._pin()

    def addLayout(self, *a, **k):
        super().addLayout(*a, **k)
        self._pin()

    def insertWidget(self, *a, **k):
        super().insertWidget(*a, **k)
        self._pin()


class ScrollPage(QScrollArea):
    """带居中限宽内容的滚动容器"""

    def __init__(self, parent=None, max_width: int = theme.CONTENT_MAX):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setStyleSheet("""
            QScrollArea{background:transparent;border:none;}
            QScrollBar:vertical{width:10px;background:transparent;margin:0;}
            QScrollBar::handle:vertical{background:#C9CFD8;border-radius:5px;min-height:40px;}
            QScrollBar::handle:vertical:hover{background:#A9B2BE;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
            QScrollBar:horizontal{height:0;}
        """)
        self._container = QWidget()
        self._container.setStyleSheet("background:transparent;")
        self.setWidget(self._container)
        self._max_width = max_width
        self._body = _Body(self._container)
        self._body.setContentsMargins(theme.PAGE_MARGIN, 8, theme.PAGE_MARGIN, 24)
        self._body.setSpacing(18)

    @property
    def body(self) -> QVBoxLayout:
        return self._body

    def resizeEvent(self, event):
        super().resizeEvent(event)
        m = theme.PAGE_MARGIN
        w = self.viewport().width()
        extra = max(0, (w - self._max_width) / 2)
        self._body.setContentsMargins(int(m + extra), 8, int(m + extra), 28)


class HorizontalScroll(QScrollArea):
    def __init__(self, parent=None, spacing: int = 10):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("background:transparent;border:none;")
        self._inner = QWidget()
        self.setWidget(self._inner)
        self._lay = QHBoxLayout(self._inner)
        self._lay.setContentsMargins(0, 2, 0, 2)
        self._lay.setSpacing(spacing)
        self._lay.addStretch()

    @property
    def body(self) -> QHBoxLayout:
        return self._lay

    def add(self, w: QWidget):
        self._lay.insertWidget(self._lay.count() - 1, w)
        return w

    def clear(self):
        while self._lay.count() > 1:
            item = self._lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
