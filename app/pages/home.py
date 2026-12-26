# -*- coding: utf-8 -*-
"""首页（完全对齐手机端米家）

标签：场景 | 全屋 | 各房间
- 场景页：环境 chips + 环境（统计+真实曲线）+ 安防 + 照明（按房间全开/全关）
- 全屋/房间页：chips + 手机式大设备卡网格（自适应列数，横屏 2-6 列）
"""

from __future__ import annotations

import threading
import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from .. import icons
from .. import theme
from ..core.models import DeviceKind
from ..theme import C, bold, font, glass, medium, with_alpha
from ..anim import PressAnimMixin, tween
from ..widgets.basic import (Card, HorizontalScroll, IconButton, NavHeader,
                             PressButton, ScrollPage, SectionLabel,
                             open_sheet, toast)
from ..widgets.home_widgets import (DarkChip, EnvChart, LightRoomCard,
                                    PhoneDeviceCard)
from ..widgets.misc import appear
from ..widgets.drag_grid import grid_cols
from ..widgets.tiles import DeviceTile, HeroDeviceCard, SceneChip
from .base import Page

HERO_PROPS = {
    DeviceKind.LIGHT: ("brightness", 0, 100, "%"),
    DeviceKind.AC: ("target_temp", 16, 30, "°"),
    DeviceKind.CURTAIN: ("open", 0, 100, "%"),
    DeviceKind.FAN: ("level", 1, 10, "档"),
    DeviceKind.HUMIDIFIER: ("mist", 1, 3, "档"),
}

TAB_SCENE = "场景"
TAB_ALL = "全屋"

# “运行中”口径：加湿器 / 净化器 / 风扇 / 空调
RUNNING_KINDS = (DeviceKind.HUMIDIFIER, DeviceKind.PURIFIER,
                 DeviceKind.FAN, DeviceKind.AC)


class LabelButton(QWidget, PressAnimMixin):
    """可点击的文字（首页名称等）"""
    clicked = Signal()

    def __init__(self, text: str, *, icon_name: str | None = "down",
                 fg: str = C.TEXT, size: float = 21, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.96)
        self._text = text
        self._icon = icon_name
        self._fg = fg
        self._size = size
        self.setCursor(Qt.PointingHandCursor)

    def set_text(self, text: str):
        self._text = text
        self.update()

    def sizeHint(self):
        fm = QFontMetrics(bold(self._size))
        w = fm.horizontalAdvance(self._text) + (24 if self._icon else 0) + 10
        return QSize(int(w), 44)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        fm = QFontMetrics(bold(self._size))
        tw = fm.horizontalAdvance(self._text)
        x = 6.0
        p.setPen(QColor(self._fg))
        p.setFont(bold(self._size))
        p.drawText(QRectF(x, 0, tw, self.height()), Qt.AlignVCenter, self._text)
        if self._icon:
            p.drawPixmap(int(x + tw + 6), int(self.height() / 2 - 7),
                         icons.pixmap(self._icon, self._fg, 14))
        self.end_press_paint(p, active)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


class RoomTabStrip(QWidget):
    """房间标签条（手机端风格：白色文字 + 滑动下划线）

    前两个标签（场景 / 全屋）固定，后面的房间标签可以按住拖动排序，
    顺序写回 store.room_order 持久化。
    """
    roomChanged = Signal(str)
    reordered = Signal(list)        # 房间名新顺序（不含固定的前两个）

    DRAG_FROM = 2                   # 从第几个标签开始允许拖动
    DRAG_SLOP = 6                   # 移动超过这个距离才算拖动，否则当成点击

    def __init__(self, items: list[str], parent=None):
        super().__init__(parent)
        self._items = items
        self._index = 0
        self._pill_x = 0.0
        self._pill_w = 0.0
        self._press_i = -1          # 按下的标签下标
        self._press_x = 0.0
        self._drag_i = -1           # 正在拖的标签下标，-1 表示没在拖
        self.setFixedHeight(48)
        self.setCursor(Qt.PointingHandCursor)

    def set_items(self, items: list[str]):
        # 内容没变就别动：刷新可能正好落在拖动过程中，重置会打断拖拽
        if list(items) == self._items:
            return
        self._items = items
        self._index = min(self._index, len(items) - 1)
        self._press_i = self._drag_i = -1
        self.update()
        self._animate_pill()

    def select(self, name: str, animate: bool = True):
        if name in self._items:
            self.set_index(self._items.index(name), animate=animate)

    def current(self) -> str:
        return self._items[self._index] if self._items else TAB_SCENE

    def _slot_rects(self) -> list[QRectF]:
        rects = []
        x = 2.0
        fm = QFontMetrics(bold(15))
        for name in self._items:
            w = fm.horizontalAdvance(name) + 32
            rects.append(QRectF(x, 4, w, 34))
            x += w + 4
        return rects

    def set_index(self, i: int, animate: bool = True):
        i = max(0, min(len(self._items) - 1, i))
        changed = i != self._index
        self._index = i
        self._animate_pill(animate)
        self.update()
        if changed:
            self.roomChanged.emit(self._items[i])

    def _animate_pill(self, animate: bool = True):
        rects = self._slot_rects()
        if not rects:
            return
        target = rects[self._index]
        if animate:
            tween(self._pill_x, target.x(), 280, on_update=self._set_pill_x, parent=self)
            tween(self._pill_w, target.width(), 280, on_update=self._set_pill_w, parent=self)
        else:
            self._set_pill_x(target.x())
            self._set_pill_w(target.width())

    def _set_pill_x(self, v):
        self._pill_x = float(v)
        self.update()

    def _set_pill_w(self, v):
        self._pill_w = float(v)
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._animate_pill(animate=False)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rects = self._slot_rects()
        underline = QRectF(self._pill_x, self.height() - 7, self._pill_w, 3)
        if self._pill_w > 2:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(underline, 1.5, 1.5)
        for i, name in enumerate(self._items):
            if i >= len(rects):
                break
            r = rects[i]
            if i == self._drag_i:
                # 拖动中的标签：白底胶囊抬起，跟着鼠标走
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 56))
                p.drawRoundedRect(r.adjusted(-2, 0, 2, 0), 17, 17)
                p.setPen(QColor("#FFFFFF"))
                p.setFont(bold(15))
            else:
                selected = i == self._index
                p.setPen(with_alpha("#FFFFFF", 1.0 if selected else 0.60))
                p.setFont(bold(15) if selected else medium(14.5))
            p.drawText(r, Qt.AlignCenter, name)

    def mousePressEvent(self, event):
        self._press_x = event.position().x()
        self._press_i = self._hit(event.position())
        if self._press_i >= self.DRAG_FROM:
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self._press_i < self.DRAG_FROM:      # 场景/全屋 固定，不参与拖动
            return
        if self._drag_i < 0:
            if abs(event.position().x() - self._press_x) < self.DRAG_SLOP:
                return
            self._drag_i = self._press_i
        # 把拖着的标签移到鼠标所在位置对应的槽位
        rects = self._slot_rects()
        x = event.position().x()
        target = len(rects) - 1
        for i, r in enumerate(rects):
            if x < r.center().x():
                target = i
                break
        target = max(self.DRAG_FROM, min(len(self._items) - 1, target))
        if target != self._drag_i:
            name = self._items.pop(self._drag_i)
            self._items.insert(target, name)
            if self._index == self._drag_i:
                self._index = target
            elif self._drag_i < self._index <= target:
                self._index -= 1
            elif target <= self._index < self._drag_i:
                self._index += 1
            self._drag_i = target
            self.update()

    def mouseReleaseEvent(self, event):
        self.setCursor(Qt.PointingHandCursor)
        if self._drag_i >= 0:
            rooms = [n for n in self._items if n not in (TAB_SCENE, TAB_ALL)]
            self._drag_i = self._press_i = -1
            self.update()
            self._animate_pill(animate=False)
            self.reordered.emit(rooms)
            return
        i = self._hit(event.position())
        self._press_i = -1
        if i >= 0:
            self.set_index(i)

    def _hit(self, pos) -> int:
        for i, r in enumerate(self._slot_rects()):
            if r.contains(pos):
                return i
        return -1


class HomePage(Page):
    _weather_ready = Signal(object)     # 后台线程 → UI 线程（QTimer.singleShot 在无事件循环的线程里不触发）
    def paintEvent(self, event):
        pass          # 透明：让窗口的天空渐变透出来

    def __init__(self, win):
        super().__init__(win)
        self._tab = TAB_SCENE
        self._tiles: dict[str, PhoneDeviceCard] = {}
        self._wx_busy = False       # 天气请求进行中
        self._wx_at = 0.0           # 上次天气请求时间（节流用）
        self._weather_ready.connect(self._apply_weather)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---------------- 居中对齐容器
        outer = QHBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addStretch()
        body = QVBoxLayout()
        body.setSpacing(0)
        holder = QWidget()
        holder.setLayout(body)
        holder.setMaximumWidth(theme.CONTENT_MAX)
        outer.addWidget(holder, 1)
        outer.addStretch()
        root.addLayout(outer)

        # ---------------- 顶部功能行
        top_row = QHBoxLayout()
        top_row.setContentsMargins(4, 10, 0, 0)
        top_row.setSpacing(6)
        top_row.addStretch()
        search = IconButton("search", size=40, bg="transparent", fg="#FFFFFF",
                            icon_size=21)
        search.clicked.connect(self._open_search)
        top_row.addWidget(search)

        bell_wrap = QWidget()
        bell_wrap.setFixedSize(40, 40)
        bw = QVBoxLayout(bell_wrap)
        bw.setContentsMargins(0, 0, 0, 0)
        self.bell_btn = IconButton("bell", size=40, bg="transparent", fg="#FFFFFF",
                                   icon_size=21)
        self.bell_btn.clicked.connect(self._open_messages)
        bw.addWidget(self.bell_btn)
        dot = QLabel(bell_wrap)
        dot.setFixedSize(8, 8)
        dot.setStyleSheet("background:#FF4B4B;border-radius:4px;")
        dot.move(24, 6)
        self._bell_dot = dot
        top_row.addWidget(bell_wrap)

        add = IconButton("plus", size=40, bg="transparent", fg="#FFFFFF",
                         icon_size=22)
        add.clicked.connect(self._open_add)
        top_row.addWidget(add)
        body.addLayout(top_row)

        # ---------------- 家庭名 + 天气
        name_row = QHBoxLayout()
        name_row.setContentsMargins(4, 2, 0, 4)
        name_row.setSpacing(12)
        self.home_btn = LabelButton(self.store.home_name, fg="#FFFFFF", size=24)
        self.home_btn.clicked.connect(self._edit_home_name)
        name_row.addWidget(self.home_btn)
        name_row.addStretch()
        self.weather = QLabel("🌙 --°")
        self.weather.setFont(bold(17))
        self.weather.setStyleSheet("color:#FFFFFF;background:transparent;")
        name_row.addWidget(self.weather)
        name_row.addSpacing(6)
        body.addLayout(name_row)

        # ---------------- 标签：场景 | 全屋 | 房间… + 房间管理
        tab_row = QHBoxLayout()
        tab_row.setSpacing(0)
        self.tabs = RoomTabStrip([TAB_SCENE, TAB_ALL] + self.store.rooms_with_devices())
        self.tabs.roomChanged.connect(self._on_room)
        self.tabs.reordered.connect(self._on_rooms_reordered)
        tab_row.addWidget(self.tabs, 1)
        menu = IconButton("more", size=40, bg="transparent", fg="#FFFFFF",
                          icon_size=20)
        menu.clicked.connect(self._rooms_menu)
        tab_row.addWidget(menu)
        body.addLayout(tab_row)

        # ---------------- 滚动区
        self.scroll = ScrollPage(self)
        self.scroll.body.setSpacing(14)
        body.addWidget(self.scroll, 1)

        # 环境 chips（全局）
        self.chips_row = QHBoxLayout()
        self.chips_row.setSpacing(12)
        self._chips: list[DarkChip] = []
        for _ in range(5):
            chip = DarkChip("temp", "--")
            chip.clicked.connect(self._on_chip_clicked)
            self.chips_row.addWidget(chip, 1)
            self._chips.append(chip)
        self.scroll.body.addLayout(self.chips_row)

        # ---- 场景页专属分区
        self.scene_host = QWidget()
        self.scene_host.setStyleSheet("background:transparent;")
        self.scene_lay = QVBoxLayout(self.scene_host)
        self.scene_lay.setContentsMargins(0, 0, 0, 0)
        self.scene_lay.setSpacing(14)
        self.scroll.body.addWidget(self.scene_host)

        # ---- 设备网格（全屋 / 房间）
        self.devices_section = self._w_section("全部设备", "0 台设备")
        self._sec_act = self.devices_section.findChildren(QLabel)[-1]
        self.scroll.body.addWidget(self.devices_section)

        self.grid_host = QWidget()
        self.grid_host.setStyleSheet("background:transparent;")
        self.scroll.body.addWidget(self.grid_host)
        self._grid_lay = QVBoxLayout(self.grid_host)
        self._grid_lay.setContentsMargins(0, 0, 0, 0)
        self._grid_lay.setSpacing(12)

        # 卡片网格：支持拖动重排（顺序落盘到 store.device_order）
        from ..widgets.drag_grid import DragGrid
        self.grid = DragGrid(self.grid_host)
        self.grid.order_changed.connect(self._on_grid_reordered)
        self._grid_lay.addWidget(self.grid)
        self._grid_lay.addStretch()

        self.refresh()

        st = self.store
        st.devices_changed.connect(self.refresh)
        st.device_updated.connect(self._on_device_updated)
        st.scenes_changed.connect(self.refresh)

        st.env_changed.connect(self._on_env)

    # ------------------------------------------------------------ 标签切换
    def _on_room(self, room: str):
        self._tab = room
        self.refresh()
        self._fade_in_cards()

    def _on_rooms_reordered(self, rooms: list):
        """拖动房间标签后落盘。标签条自己已经换好顺序，这里只写 store，不 rebuild。"""
        self.store.room_order = {r: i for i, r in enumerate(rooms)}
        self.store.save()
        self._tab_items = [TAB_SCENE, TAB_ALL] + list(rooms)

    def _fade_in_cards(self):
        """切房间时卡片依次淡入。dy=0 —— 网格是手工 setGeometry 的，
        位移会和 DragGrid._relayout 打架，只留透明度。"""
        for i, card in enumerate(self.grid.cards()[:12]):
            appear(card, delay=i * 18, duration=200, dy=0)

    def _is_scene_tab(self) -> bool:
        return self._tab == TAB_SCENE

    # ------------------------------------------------------------ 构建
    def refresh(self):
        tabs = [TAB_SCENE, TAB_ALL] + self.store.rooms_with_devices()
        self._tab_items = list(tabs)
        self.tabs.set_items(tabs)
        scene = self._is_scene_tab()
        self.scene_host.setVisible(scene)
        self.devices_section.setVisible(not scene)
        self.grid_host.setVisible(not scene)
        self._bell_dot.setVisible(self.store.unread_count() > 0)

        self._update_weather()
        self._refresh_chips()
        if scene:
            self._build_scene_sections()
        self._build_grid()

    # ---- chips
    def _refresh_chips(self):
        if self._is_scene_tab() or self._tab == TAB_ALL:
            data = self._env_data()
        else:
            data = self._room_env_data(self._tab)
        while len(self._chips) < len(data):
            chip = DarkChip("temp", "--")
            chip.clicked.connect(self._on_chip_clicked)
            self.chips_row.addWidget(chip, 1)
            self._chips.append(chip)
        for i, chip in enumerate(self._chips):
            visible = i < len(data)
            chip.setVisible(visible)
            if visible:
                kind, text = data[i]
                chip.set_data(kind, text)
                # 每个统计都能点进去看是谁贡献的（温湿度也一样）
                chip.set_clickable(kind in ("fan", "light_on", "temp", "humidity"))

    def _metric_devices(self, kind: str) -> list:
        """温湿度 chip 的贡献者：与 _stats 同一口径（在线 + 有该指标读数）"""
        from app.core.models import DeviceKind as K
        if kind == "temp":
            kinds, keys = (K.SENSOR, K.AC), ("temperature",)
        else:
            kinds = (K.SENSOR, K.HUMIDIFIER, K.AC, K.PURIFIER)
            keys = ("humidity", "relative_humidity")

        def has(d):
            for k in keys:
                v = d.props.get(k)
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    continue
                return True
            return False

        return [d for d in self._scoped_devices()
                if d.kind in kinds and d.online and has(d)]

    def _on_chip_clicked(self, kind: str):
        """1 台直接进设备页，多台按房间分组列出"""
        if kind == "fan":
            devs = self._running_devices()
            title = "运行中"
        elif kind == "light_on":
            devs = [d for d in self._scoped_devices()
                    if d.kind == DeviceKind.LIGHT and d.powered and d.online]
            title = "亮灯"
        elif kind in ("temp", "humidity"):
            devs = self._metric_devices(kind)
            title = "温度" if kind == "temp" else "湿度"
        else:
            return
        if not devs:
            return
        if len(devs) == 1:
            self._open_device(devs[0].id)
            return
        self.win.push_page(DeviceGroupPage(self.win, title, devs, self._on_pick_device))

    def _on_pick_device(self, dev_id: str):
        # 分组页留在栈里：设备页返回时回到列表，而不是直接回首页
        self._open_device(dev_id)


    def _running_devices(self) -> list:
        """正在运行的环境电器（与 chip 统计口径一致；离线设备不算运行中）"""
        return [d for d in self._scoped_devices()
                if d.kind in RUNNING_KINDS and d.powered and d.online]

    def _scoped_devices(self) -> list:
        if self._is_scene_tab() or self._tab == TAB_ALL:
            return list(self.store.devices.values())
        return self.store.devices_by_room(self._tab)

    def _env_data(self) -> list[tuple[str, str]]:
        if self._is_scene_tab() or self._tab == TAB_ALL:
            return self._stats(None)
        return self._stats(self._tab)

    def _room_env_data(self, room: str) -> list[tuple[str, str]]:
        return self._stats(room)

    def _stats(self, room: str | None) -> list[tuple[str, str]]:
        """环境条：只产出有真实数据的分项，没有就整项不显示（不显示 0 / 关闭）"""
        from app.core.models import DeviceKind as K
        devs = [d for d in self.store.devices.values()
                if room is None or d.room == room]

        def vals(kind, key):
            out = []
            for d in devs:
                # 离线设备的属性是最后一次快照，不是实时环境，不能计入
                if d.kind != kind or not d.online:
                    continue
                v = d.props.get(key)
                if v is None or isinstance(v, bool):
                    continue
                try:
                    out.append(float(v))
                except (TypeError, ValueError):
                    continue
            return out

        temps = [v for kind in (K.SENSOR, K.AC) for v in vals(kind, "temperature")]
        hums = [v for kind in (K.SENSOR, K.HUMIDIFIER) for v in vals(kind, "humidity")]
        if not hums:
            hums = [v for kind in (K.AC, K.PURIFIER)
                    for v in vals(kind, "relative_humidity")]

        out: list[tuple[str, str]] = []
        if temps:
            lo, hi = min(temps), max(temps)
            out.append(("temp", f"{lo:.1f}°" if lo == hi else f"{lo:.1f}-{hi:.1f}°"))
        if hums:
            lo, hi = min(hums), max(hums)
            out.append(("humidity", f"{lo:.0f}%" if lo == hi else f"{lo:.0f}-{hi:.0f}%"))

        # 亮灯：有灯亮着才显示（按数量）；离线设备不算
        lit = [d for d in devs if d.kind == K.LIGHT and d.powered and d.online]
        if lit:
            out.append(("light_on", f"亮灯 {len(lit)}"))

        # 环境电器运行中：加湿 / 净化 / 风扇 / 空调 统一算“运行中”；离线设备不算
        running = [d for d in devs
                   if d.kind in RUNNING_KINDS and d.powered and d.online]
        if running:
            out.append(("fan", f"{len(running)} 台运行中"))
        return out

    # ---- 场景页分区
    def _build_scene_sections(self):
        lay = self.scene_lay
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
            l = item.layout()
            if l:
                while l.count():
                    sub = l.takeAt(0)
                    sw = sub.widget()
                    if sw:
                        sw.deleteLater()

        # 一台设备都没有（未登录 / 云端还没同步）→ 不画环境、安防、照明空壳
        if not self.store.devices:
            hint = QLabel("还没有设备，登录小米账号后自动同步")
            hint.setFont(font(13))
            hint.setStyleSheet("color:rgba(255,255,255,0.8);background:transparent;")
            hint.setAlignment(Qt.AlignCenter)
            hint.setFixedHeight(180)
            lay.addWidget(hint)
            return

        # 环境（点标题/卡片 → 环境详情页）
        lay.addWidget(self._w_section("环境", "›", on_click=self._open_env_page))
        env_card = Card(radius=24, fill=theme.glass(210), padding=16)
        env_card.setCursor(Qt.PointingHandCursor)
        env_card.mousePressEvent = lambda e: self._open_env_page()
        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        for icon_name, title in (("temp", "温度"), ("humidity", "湿度")):
            mini = self._stat_mini(icon_name, title)
            stats_row.addWidget(mini, 1)
        env_card.body.addLayout(stats_row)

        chart_card = Card(radius=20, fill=theme.glass(224), padding=12)
        chart_head = QHBoxLayout()
        chart_head.setSpacing(8)
        self._chart_metric = "temperature"
        self._metric_btns: list[QLabel] = []
        for label, metric in (("温度", "temperature"), ("湿度", "humidity")):
            b = QLabel(label)
            b.setFont(bold(12.5))
            b.setCursor(Qt.PointingHandCursor)
            b.mousePressEvent = lambda e, m=metric: self._set_chart_metric(m)
            chart_head.addWidget(b)
            self._metric_btns.append(b)
        chart_head.addStretch()
        note = QLabel("云端近24小时历史")
        note.setFont(font(11))
        note.setStyleSheet(f"color:{C.TEXT_3}")
        chart_head.addWidget(note)
        chart_card.body.addLayout(chart_head)
        self._chart = EnvChart()
        self._chart.setStyleSheet("background:transparent;")
        chart_card.body.addWidget(self._chart)
        env_card.body.addWidget(chart_card)
        lay.addWidget(env_card)
        self._sync_chart()
        self._style_metric_btns()

        # 安防
        targets = [d for d in self.store.devices.values()
                   if d.kind in (DeviceKind.LOCK, DeviceKind.CAM)]
        lay.addWidget(self._w_section("安防", f"{len(targets)} 台设备" if targets else ""))
        if targets:
            sec_card = Card(radius=24, fill=theme.glass(210), padding=10)
            for d in targets:
                if d.kind == DeviceKind.LOCK:
                    status = "已上锁" if d.props.get("locked", True) else "已开锁"
                    icon = "lock_dev"
                else:
                    status = "实时监控中" if d.powered else "隐私遮蔽中"
                    icon = "cam"
                sec_card.body.addWidget(self._device_row(d.id, icon, d.name,
                                                         f"{d.room} · {status}"))
            lay.addWidget(sec_card)
        else:
            empty = Card(radius=24, fill=theme.glass(150), padding=20)
            v = QVBoxLayout()
            ib = QLabel()
            ib.setPixmap(icons.pixmap("cam", with_alpha("#FFFFFF", 0.85), 40))
            ib.setAlignment(Qt.AlignCenter)
            v.addWidget(ib)
            t = QLabel("暂无安防设备")
            t.setFont(font(13))
            t.setStyleSheet("color:rgba(255,255,255,0.85)")
            t.setAlignment(Qt.AlignCenter)
            v.addWidget(t)
            empty.body.addLayout(v)
            lay.addWidget(empty)

        # 照明（按房间，点标题/卡片主体 → 照明详情页）
        rooms_with_lights: dict[str, list] = {}
        for d in self.store.devices.values():
            if d.kind == DeviceKind.LIGHT:
                rooms_with_lights.setdefault(d.room, []).append(d)
        lights_on_total = sum(1 for ds in rooms_with_lights.values()
                              for d in ds if d.powered)
        lay.addWidget(self._w_section(
            "照明",
            f"{lights_on_total} 个房间灯开着 ›" if lights_on_total else "灯全关着 ›",
            on_click=self._open_light_page))
        if rooms_with_lights:
            strip_wrap = Card(radius=24, fill=theme.glass(210), padding=14)
            strip = HorizontalScroll(spacing=12)
            strip.setFixedHeight(158)
            for room, lights in rooms_with_lights.items():
                on = sum(1 for d in lights if d.powered)
                card = LightRoomCard(room, on, len(lights))
                card.allOff.connect(self._room_lights_off)
                card.allOn.connect(self._room_lights_on)
                card.openPage.connect(self._open_light_page)
                strip.add(card)
            strip_wrap.body.addWidget(strip)
            lay.addWidget(strip_wrap)

    def _open_env_page(self):
        from .env_light import EnvironmentPage
        self.win.push_page(EnvironmentPage(self.win))

    def _open_light_page(self, room: str = "全部"):
        from .env_light import LightingPage
        self.win.push_page(LightingPage(self.win, room if room else None))

    def _set_chart_metric(self, metric: str):
        self._chart_metric = metric
        self._sync_chart()
        self._style_metric_btns()

    def _style_metric_btns(self):
        for b in self._metric_btns:
            selected = (b.text() == "温度") == (self._chart_metric == "temperature")
            b.setStyleSheet(f"color:{C.TEXT if selected else C.TEXT_3};"
                            "background:transparent;")

    def _stat_mini(self, icon_name: str, title: str) -> QWidget:
        sensors = [d for d in self.store.devices.values()
                   if d.kind == DeviceKind.SENSOR]
        key = "temperature" if icon_name == "temp" else "humidity"
        vals = [float(d.props.get(key, 0)) for d in sensors
                if d.props.get(key) is not None]
        suffix = "°" if key == "temperature" else "%"
        box = QWidget()
        box.setStyleSheet("background:transparent;")
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        head = QHBoxLayout()
        ib = QLabel()
        ib.setPixmap(icons.pixmap(icon_name, C.ACCENT, 22))
        head.addWidget(ib)
        head.addStretch()
        val = QLabel(f"{sum(vals)/len(vals):.1f}{suffix}" if vals else "--")
        val.setFont(bold(26))
        val.setStyleSheet("color:transparent;background:transparent;")
        val.setStyleSheet(f"color:{C.TEXT}")
        v.addWidget(val)
        t = QLabel(f"{title} · {len(vals)} 个传感器")
        t.setFont(font(11.5))
        t.setStyleSheet(f"color:{C.TEXT_2}")
        v.addWidget(t)
        return box

    def _sync_chart(self):
        if not hasattr(self, "_chart"):
            return
        metric = getattr(self, "_chart_metric", "temperature")
        # 有云端24h历史的房间用云端曲线，其余房间用本地累计采样兜底
        series = self.store.env_series(metric)
        series.update(self.store.room_cloud_series(metric))
        self._chart.set_series(series, metric)

    # ---- 设备网格（全屋 / 房间）
    def _build_grid(self):
        if self._is_scene_tab():
            return
        all_dids = {d.props.get("did") for d in self.store.devices.values()}

        def hidden_master(d) -> bool:
            # 分体开关 master（四位开关等）：其分身已单独列出时隐藏 master，与米家一致
            subs = d.props.get("split_dids")
            return bool(subs) and all(s in all_dids for s in subs)

        if self._tab == TAB_ALL:
            devices = self.store.sort_key(
                [d for d in self.store.devices.values() if not hidden_master(d)])
            self._sec_act.setText(f"{len(devices)} 台设备")
        else:
            devices = self.store.sort_key(
                [d for d in self.store.devices_by_room(self._tab)
                 if not hidden_master(d)])
            self._sec_act.setText(f"{len(devices)} 台设备")

        self._tiles.clear()
        self._grid_ids = [d.id for d in devices]
        cards = []
        for d in devices:
            card = PhoneDeviceCard(d)
            card.clicked.connect(self._open_device)
            card.toggle.connect(self._toggle)
            cards.append(card)
            self._tiles[d.id] = card
        self.grid.set_cards(cards, self._columns())

        if not devices:
            empty = QLabel("该房间暂无设备，点右上角 + 添加")
            empty.setFont(font(13))
            empty.setStyleSheet("color:rgba(255,255,255,0.8)")
            empty.setAlignment(Qt.AlignCenter)
            empty.setFixedHeight(120)
            self._grid_lay.insertWidget(0, empty)
            self._empty_labels = [empty]
        else:
            self._clear_grid_empty()

    def _clear_grid_empty(self):
        """只清掉空态文案，别动 grid 本身和布局占位"""
        for label in getattr(self, "_empty_labels", []):
            try:
                label.setParent(None)
                label.deleteLater()
            except RuntimeError:
                pass
        self._empty_labels = []

    def _on_grid_reordered(self, cards: list):
        """拖完之后把新顺序写进 store（按拖动后的相邻关系逐条落位）"""
        order = dict(self.store.device_order)
        for i, c in enumerate(cards):
            order[c.device.id] = i
        self.store.device_order = order
        self.store.save()
        self._grid_ids = [c.device.id for c in cards]

    def _columns(self) -> int:
        # 宽度从 viewport 同步算，别读 self.grid.width()：网格宽度是布局的结果，
        # resizeEvent 里还是上一帧的旧值，_reflow 会据此算出过期列数并锁死。
        return grid_cols(self.scroll.viewport().width())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self._reflow)

    def _reflow(self):
        cols = self._columns()
        if cols != getattr(self, "_last_cols", None):
            self._last_cols = cols
            # 只重排，不重建卡片：拖动出来的顺序和按下状态都不会丢
            self.grid.set_cards(self.grid.cards(), cols)

    # ------------------------------------------------------------ 工具
    def _w_section(self, title: str, action: str = "", on_click=None) -> QWidget:
        w = QWidget()
        w.setStyleSheet("background:transparent;")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(4, 10, 4, 2)
        lab = QLabel(title)
        lab.setFont(bold(17))
        lab.setStyleSheet("color:#FFFFFF;background:transparent;")
        lay.addWidget(lab)
        lay.addStretch()
        if action:
            a = QLabel(action)
            a.setFont(medium(12.5))
            a.setStyleSheet("color:rgba(255,255,255,170);background:transparent;")
            lay.addWidget(a)
            if on_click:
                w.setCursor(Qt.PointingHandCursor)
                w.mousePressEvent = lambda e: on_click()
        return w

    def _device_row(self, dev_id: str, icon_name: str, name: str,
                    sub: str) -> QWidget:
        row = QWidget()
        row.setCursor(Qt.PointingHandCursor)
        rl = QHBoxLayout(row)
        rl.setContentsMargins(8, 9, 10, 9)
        rl.setSpacing(12)
        ib = QLabel()
        ib.setPixmap(icons.pixmap(icon_name, C.ACCENT, 20))
        rl.addWidget(ib)
        t = QLabel(name)
        t.setFont(bold(13))
        t.setStyleSheet(f"color:{C.TEXT}")
        rl.addWidget(t)
        rl.addStretch()
        s = QLabel(sub)
        s.setFont(font(11.5))
        s.setStyleSheet(f"color:{C.TEXT_2}")
        rl.addWidget(s)
        chev = QLabel()
        chev.setPixmap(icons.pixmap("chevron", C.TEXT_3, 14))
        rl.addWidget(chev)
        row.mousePressEvent = lambda e, i=dev_id: self._open_device(i)
        return row

    def _update_weather(self):
        """右上角气温：设置了城市就拉真实室外天气，否则退回室内传感器均值"""
        if self.store.weather_place:
            self._fetch_weather()
            return
        temps = [float(d.props.get("temperature", 0))
                 for d in self.store.devices.values()
                 if d.kind == DeviceKind.SENSOR and d.props.get("temperature")]
        avg = sum(temps) / len(temps) if temps else None
        from PySide6.QtCore import QTime
        hour = QTime.currentTime().hour()
        night = hour >= 19 or hour < 6
        icon = "🌙" if night else "☀️"
        self.weather.setText(f"{icon} {avg:.0f}°" if avg else f"{icon} --°")

    def _fetch_weather(self):
        """后台线程拉 Open-Meteo（单次约 2 秒，不能卡 UI 线程）。

        节流 10 分钟：环境每 15 秒刷新一次，不节流会每 15 秒发一次请求。
        """
        if self._wx_busy or time.time() - self._wx_at < 600:
            return
        self._wx_busy = True
        self._wx_at = time.time()
        lat, lon = self.store.weather_lat, self.store.weather_lon

        def work():
            from ..core import weather as wx
            try:
                data = wx.current(lat, lon)
            except Exception:                       # noqa: BLE001
                data = None
            self._weather_ready.emit(data)          # 跨线程信号，自动排队到 UI 线程

        threading.Thread(target=work, daemon=True).start()

    def _apply_weather(self, data):
        self._wx_busy = False
        if not data:
            return                      # 拉不到就保留上次显示，不清空
        from ..core import weather as wx
        icon = wx.icon_for(data["code"], data["is_day"])
        self.weather.setText(f"{icon} {data['temp']:.0f}°")


    def _on_env(self):
        if self._is_scene_tab():
            self._sync_chart()

    def _rooms_menu(self):
        rooms = self.store.rooms_with_devices()
        toast(self, "房间：" + "、".join(rooms))

    # ------------------------------------------------------------ 交互
    def _room_lights_off(self, room: str):
        for d in self.store.devices.values():
            if d.kind == DeviceKind.LIGHT and d.room == room and d.powered:
                self.store.set_prop(d.id, "power", False)
        toast(self, f"{room} 灯已全部关闭")

    def _room_lights_on(self, room: str):
        n = 0
        for d in self.store.devices.values():
            if d.kind == DeviceKind.LIGHT and d.room == room and not d.powered:
                self.store.set_prop(d.id, "power", True)
                n += 1
        toast(self, f"{room} 已打开 {n} 个灯" if n else f"{room} 灯已全部开着")

    def _open_device(self, device_id: str):
        self.win.push_device(device_id)

    def _toggle(self, device_id: str):
        self.store.toggle_power(device_id)

    def _slider(self, device_id: str, value: float):
        pass

    def _run_scene(self, scene_id: str):
        bridge = getattr(self.win, "bridge", None)
        if bridge is not None:
            bridge.run_scene_async(
                scene_id,
                lambda err: toast(self, "场景已执行" if not err else f"执行失败：{err}"))
            return
        self.store.run_scene(scene_id)

    def _open_messages(self):
        from .messages import MessagesPage
        self.win.push_page(MessagesPage(self.win))

    def _open_add(self):
        from .add_device import AddDevicePage
        self.win.push_page(AddDevicePage(self.win))

    def _edit_home_name(self):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)
        edit = QLineEdit(self.store.home_name)
        edit.setPlaceholderText("家庭名称")
        edit.setFixedHeight(48)
        edit.setStyleSheet("""
            QLineEdit{border:1.6px solid #E3E7EE;border-radius:14px;padding:0 16px;
                      font-size:14px;color:#17191E;background:#F7F8FA;}
            QLineEdit:focus{border-color:#3478F6;background:#FFFFFF;}
        """)
        lay.addWidget(edit)
        row = QHBoxLayout()
        row.setSpacing(12)
        cancel = PressButton("取消", bg="#EFF1F5", fg=C.TEXT)
        cancel.clicked.connect(self.win.close_sheet)
        save = PressButton("保存", bg=C.ACCENT)
        row.addWidget(cancel)
        row.addWidget(save)
        lay.addLayout(row)

        def _save():
            name = edit.text().strip()
            if name:
                self.store.home_name = name
                self.home_btn.set_text(name)
                self.store.save()
            self.win.close_sheet()
        edit.returnPressed.connect(_save)
        save.clicked.connect(_save)
        self.win.open_sheet(content, "家庭名称")

    # ------------------------------------------------------------ 搜索
    def _open_search(self):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)

        edit = QLineEdit()
        edit.setPlaceholderText("搜索设备名称 / 房间 / 类型…")
        edit.setFixedHeight(46)
        edit.setStyleSheet("""
            QLineEdit{border:1.6px solid #E3E7EE;border-radius:14px;padding:0 16px;
                      font-size:13.5px;color:#17191E;background:#F7F8FA;}
            QLineEdit:focus{border-color:#3478F6;background:#FFFFFF;}
        """)
        lay.addWidget(edit)

        result_box = QWidget()
        result_lay = QVBoxLayout(result_box)
        result_lay.setContentsMargins(0, 0, 0, 0)
        result_lay.setSpacing(8)
        lay.addWidget(result_box)

        hint = QLabel("")
        hint.setFont(font(11))
        hint.setStyleSheet(f"color:{C.TEXT_3}")
        hint.setAlignment(Qt.AlignCenter)
        lay.addWidget(hint)

        matched: list[str] = []

        def rebuild(text: str = ""):
            while result_lay.count():
                item = result_lay.takeAt(0)
                w = item.widget()
                if w:
                    w.deleteLater()
            kw = text.strip().lower()
            devices = [d for d in self.store.devices.values()
                       if not kw or kw in d.name.lower() or kw in d.room.lower()
                       or kw in d.info["label"].lower()
                       or kw in (d.props.get("model") or "").lower()]
            devices = devices[:12]
            matched.clear()
            matched.extend(d.id for d in devices)
            hint.setText(f"共 {len(self.store.devices)} 台设备"
                         + (f" · 匹配 {len(devices)} 台" if kw else " · 输入关键字筛选")
                         + ("　⏎ 打开第一台" if kw and devices else ""))
            for d in devices:
                row = QWidget()
                row.setCursor(Qt.PointingHandCursor)
                rl = QHBoxLayout(row)
                rl.setContentsMargins(12, 10, 12, 10)
                rl.setSpacing(12)
                ib = QLabel()
                ib.setPixmap(icons.pixmap(d.icon_name, d.tint, 22))
                rl.addWidget(ib)
                name = QLabel(d.name)
                name.setFont(bold(13))
                name.setStyleSheet(f"color:{C.TEXT}")
                rl.addWidget(name)
                rl.addStretch()
                sub = QLabel(f"{d.room} · {d.status_text()}")
                sub.setFont(font(11))
                sub.setStyleSheet(f"color:{C.TEXT_2}")
                rl.addWidget(sub)

                def _open(_e=None, dev_id=d.id):
                    self.win.close_sheet()
                    self._open_device(dev_id)
                row.mousePressEvent = _open
                result_lay.addWidget(row)

        def _enter():
            if matched:
                self.win.close_sheet()
                self._open_device(matched[0])

        edit.textChanged.connect(rebuild)
        edit.returnPressed.connect(_enter)
        rebuild()
        from PySide6.QtCore import QTimer as _QTimer
        _QTimer.singleShot(60, edit.setFocus)
        self.win.open_sheet(content, "搜索设备")

    # ------------------------------------------------------------ 数据更新
    def _on_device_updated(self, device_id: str):
        d = self.store.device(device_id)
        if d is None:
            return
        card = self._tiles.get(device_id)
        if card:
            card.set_device(d)
        if self._is_scene_tab():
            # chips / 照明 / 安防 可能随状态变化
            self._refresh_chips()
        self._sync_room_tabs(d)

    def _sync_room_tabs(self, d):
        """设备换了房间：房间标签列表跟着变（不能每次状态刷新都重建卡片）"""
        room_tabs = list(self.store.rooms_with_devices())
        expected = [TAB_SCENE, TAB_ALL] + room_tabs
        if expected != self._tab_items:
            self._tab_items = expected
            self.tabs.set_items(expected)
            if self._tab not in expected:
                self._tab = TAB_ALL
                self._build_grid()


class DeviceGroupPage(Page):
    """设备分组页：按房间分组列出设备（多台运行中 / 多盏亮灯时进入）"""

    def __init__(self, win, title: str, devices: list, on_pick):
        super().__init__(win)
        self._on_pick = on_pick

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        rooms = {d.room for d in devices}
        nav = NavHeader(title, f"{len(devices)} 台 · {len(rooms)} 个房间")
        nav.back_clicked.connect(win.pop_page)
        root.addWidget(nav)

        scroll = ScrollPage(self)
        scroll.body.setSpacing(14)
        root.addWidget(scroll, 1)

        # 按房间分组，房间内保持原始顺序
        order: list[str] = []
        groups: dict[str, list] = {}
        for d in devices:
            if d.room not in groups:
                groups[d.room] = []
                order.append(d.room)
            groups[d.room].append(d)

        for room in order:
            head = SectionLabel(room or "未分组",
                                f"{len(groups[room])} 台")
            scroll.body.addWidget(head)
            row = QHBoxLayout()
            row.setSpacing(12)
            for d in groups[room]:
                tile = DeviceTile(d)
                tile.clicked.connect(self._on_pick)
                row.addWidget(tile)
            row.addStretch(1)
            scroll.body.addLayout(row)
        scroll.body.addStretch(1)


