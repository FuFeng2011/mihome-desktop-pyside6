# -*- coding: utf-8 -*-
"""环境 / 照明 详情页（对齐手机端米家 图1/图2）

环境页：房间筛选 + 当下温湿度 + 真实曲线 + 该房间环境设备卡（点进设备详情）
照明页：房间状态筛选 + 全开/全关 + 灯具卡片（点进设备详情）
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import icons
from .. import theme
from ..core.models import DeviceKind
from ..theme import C, bold, font
from ..widgets.basic import (Card, HorizontalScroll, IconButton, NavHeader,
                             PressButton, ScrollPage, toast)
from ..widgets.home_widgets import EnvChart, PhoneDeviceCard
from ..widgets.misc import Chip
from ..widgets.drag_grid import grid_cols
from .base import Page

ENV_KINDS = (DeviceKind.SENSOR, DeviceKind.PURIFIER, DeviceKind.HUMIDIFIER,
             DeviceKind.AC, DeviceKind.FAN)


class _ScopeStrip(QWidget):
    """全部 + 房间 筛选条（chips）"""
    changed = Signal(str)

    def __init__(self, items: list[tuple[str, str]], initial: str = "", parent=None):
        super().__init__(parent)
        self._chips: list[Chip] = []
        self._items = items
        lay = QHBoxLayout(self)
        lay.setContentsMargins(theme.PAGE_MARGIN, 2, theme.PAGE_MARGIN, 6)
        strip = HorizontalScroll(spacing=10)
        current = initial or items[0][1]
        for text, scope in items:
            chip = Chip(text, selected=(scope == current))
            chip.clicked.connect(lambda _=False, s=scope: self._pick(s))
            strip.add(chip)
            self._chips.append(chip)
        lay.addWidget(strip)

    def _pick(self, scope: str):
        for i, (_text, s) in enumerate(self._items):
            self._chips[i].set_selected(s == scope)
        self.changed.emit(scope)


def _card_grid(parent_win, devices: list, viewport: QWidget) -> QWidget:
    """设备卡网格（点卡片进设备详情）"""
    host = QWidget()
    host.setStyleSheet("background:transparent;")
    lay = QVBoxLayout(host)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(12)
    cols = grid_cols(viewport.width())
    rows: list[QHBoxLayout] = []
    for i, d in enumerate(devices):
        if i % cols == 0:
            row = QHBoxLayout()
            row.setSpacing(12)
            lay.addLayout(row)
            rows.append(row)
        card = PhoneDeviceCard(d)
        card.clicked.connect(lambda _=False, dev_id=d.id: parent_win.push_device(dev_id))
        rows[-1].addWidget(card, 1)
    # 行尾补空占位，最后一行不被拉宽
    if rows:
        for _ in range((-len(devices)) % cols):
            spacer = QWidget()
            spacer.setStyleSheet("background:transparent;")
            rows[-1].addWidget(spacer, 1)
    lay.addStretch()
    return host


class EnvironmentPage(Page):
    """环境详情（图1）"""

    def __init__(self, win):
        super().__init__(win)
        self._scope = "全部"
        self._metric = "temperature"

        sensors = [d for d in self.store.devices.values()
                   if d.kind == DeviceKind.SENSOR]
        rooms = sorted({d.room for d in sensors})

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        nav = NavHeader("环境", f"{len(sensors)} 个传感器 · 每 15 秒同步")
        nav.back_clicked.connect(win.pop_page)
        root.addWidget(nav)

        self._strip = _ScopeStrip([("全部", "全部")] + [(r, r) for r in rooms])
        self._strip.changed.connect(self._on_scope)
        root.addWidget(self._strip)

        self.scroll = ScrollPage(self)
        self.scroll.body.setSpacing(14)
        root.addWidget(self.scroll, 1)

        self.store.env_changed.connect(self._refresh_stats)
        self._rebuild()

    # ------------------------------------------------------------ 构建
    def _devices(self) -> list:
        ds = [d for d in self.store.devices.values() if d.kind in ENV_KINDS]
        if self._scope != "全部":
            ds = [d for d in ds if d.room == self._scope]
        order = {DeviceKind.SENSOR: 0, DeviceKind.PURIFIER: 1,
                 DeviceKind.HUMIDIFIER: 2, DeviceKind.AC: 3, DeviceKind.FAN: 4}
        return sorted(ds, key=lambda d: (order.get(d.kind, 9), d.name))

    def _sensors(self) -> list:
        ss = [d for d in self.store.devices.values() if d.kind == DeviceKind.SENSOR]
        if self._scope != "全部":
            ss = [d for d in ss if d.room == self._scope]
        return ss

    def _rebuild(self):
        lay = self.scroll.body
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        sensors = self._sensors()

        # 当下温湿度大卡（真实）
        hero = Card(radius=24, padding=20)
        row = QHBoxLayout()
        row.setSpacing(28)
        box_t, self._temp_val = self._big_stat("temp", "温度", C.ORANGE)
        box_h, self._hum_val = self._big_stat("humidity", "湿度", C.ACCENT)
        row.addWidget(box_t, 1)
        row.addWidget(box_h, 1)
        hero.body.addLayout(row)
        scope_note = QLabel(f"{'全部房间' if self._scope == '全部' else self._scope}"
                            f" · {len(sensors)} 个传感器参与统计")
        scope_note.setFont(font(11.5))
        scope_note.setStyleSheet(f"color:{C.TEXT_3}")
        hero.body.addWidget(scope_note)
        self.scroll.body.addWidget(hero)

        # 曲线卡（真实采样）
        chart_card = Card(radius=24, padding=16)
        head = QHBoxLayout()
        t = QLabel("变化曲线")
        t.setFont(bold(15))
        t.setStyleSheet(f"color:{C.TEXT}")
        head.addWidget(t)
        head.addStretch()
        self._metric_btns: list[QLabel] = []
        for label, metric in (("温度", "temperature"), ("湿度", "humidity")):
            b = QLabel(label)
            b.setFont(bold(12.5))
            b.setCursor(Qt.PointingHandCursor)
            b.mousePressEvent = lambda e, m=metric: self._set_metric(m)
            head.addWidget(b)
            head.addSpacing(10)
            self._metric_btns.append(b)
        chart_card.body.addLayout(head)
        self._chart = EnvChart()
        self._chart.setStyleSheet("background:transparent;")
        chart_card.body.addWidget(self._chart)
        chart_card.mousePressEvent = lambda e: None
        self.scroll.body.addWidget(chart_card)
        self._style_metric_btns()
        self._sync_chart()

        # 相关设备（点进设备详情）
        devices = self._devices()
        sec = QLabel("环境设备")
        sec.setFont(bold(15))
        sec.setStyleSheet(f"color:{C.TEXT}")
        self.scroll.body.addWidget(sec)
        if devices:
            self.scroll.body.addWidget(_card_grid(self.win, devices, self.scroll))
        else:
            empty = QLabel("该房间暂无环境设备")
            empty.setFont(font(12.5))
            empty.setStyleSheet(f"color:{C.TEXT_3}")
            empty.setAlignment(Qt.AlignCenter)
            empty.setFixedHeight(90)
            self.scroll.body.addWidget(empty)
        self.scroll.body.addStretch()
        self._refresh_stats()

    def _big_stat(self, key: str, title: str, accent: str):
        box = QWidget()
        box.setStyleSheet("background:transparent;")
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        icon_row = QHBoxLayout()
        ib = QLabel()
        icon_name = "temp" if key == "temperature" else "humidity"
        ib.setPixmap(icons.pixmap(icon_name, accent, 20))
        icon_row.addWidget(ib)
        icon_row.addStretch()
        v.addLayout(icon_row)
        val = QLabel("--")
        val.setFont(bold(34))
        val.setStyleSheet("color:transparent;background:transparent;")
        val.setStyleSheet(f"color:{C.TEXT}")
        v.addWidget(val)
        lab = QLabel(title)
        lab.setFont(font(11.5))
        lab.setStyleSheet(f"color:{C.TEXT_2}")
        v.addWidget(lab)
        return box, val

    def _set_metric(self, metric: str):
        self._metric = metric
        self._style_metric_btns()
        self._sync_chart()

    def _style_metric_btns(self):
        for b in getattr(self, "_metric_btns", []):
            selected = (b.text() == "温度") == (self._metric == "temperature")
            b.setStyleSheet(f"color:{C.TEXT if selected else C.TEXT_3};"
                            "background:transparent;")

    def _sync_chart(self):
        if not hasattr(self, "_chart"):
            return
        series = self.store.env_series(self._metric)
        if self._scope != "全部":
            series = {self._scope: series.get(self._scope, [])}
        self._chart.set_series(series, self._metric)

    def _refresh_stats(self):
        if not hasattr(self, "_temp_val"):
            return
        sensors = self._sensors()
        temps = [float(d.props.get("temperature", 0)) for d in sensors
                 if d.props.get("temperature") is not None]
        hums = [float(d.props.get("humidity", 0)) for d in sensors
                if d.props.get("humidity") is not None]
        self._temp_val.setText(f"{sum(temps)/len(temps):.1f}°" if temps else "--")
        self._hum_val.setText(f"{sum(hums)/len(hums):.1f}%" if hums else "--")
        self._sync_chart()

    def _on_scope(self, scope: str):
        self._scope = scope
        self._rebuild()


class LightingPage(Page):
    """照明详情（图2）"""

    def __init__(self, win, room: str | None = None):
        super().__init__(win)
        lights = [d for d in self.store.devices.values() if d.kind == DeviceKind.LIGHT]
        rooms = sorted({d.room for d in lights})
        self._scope = room if room in rooms else "全部"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        on_total = sum(1 for d in lights if d.powered)
        nav = NavHeader("照明", f"{on_total} 个灯亮着" if on_total else "灯全关着")
        nav.back_clicked.connect(win.pop_page)
        all_off = IconButton("power", size=40, bg="#2B3442", fg="#FFFFFF",
                             icon_size=19)
        all_off.clicked.connect(lambda: self._set_all(False))
        nav.right.addWidget(all_off)
        root.addWidget(nav)

        # 房间 chips（带亮灯状态）
        items = [("全部", "全部")]
        for r in rooms:
            n = sum(1 for d in lights if d.room == r and d.powered)
            items.append((f"{r}·亮着{n}" if n else f"{r}·全关", r))
        self._strip = _ScopeStrip(items, initial=self._scope)
        self._strip.changed.connect(self._on_scope)
        root.addWidget(self._strip)

        self.scroll = ScrollPage(self)
        self.scroll.body.setSpacing(14)
        root.addWidget(self.scroll, 1)
        self._rebuild()

    # ------------------------------------------------------------ 构建
    def _lights(self) -> list:
        ls = [d for d in self.store.devices.values() if d.kind == DeviceKind.LIGHT]
        if self._scope != "全部":
            ls = [d for d in ls if d.room == self._scope]
        return ls

    def _rebuild(self):
        lay = self.scroll.body
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        lights = self._lights()
        on = sum(1 for d in lights if d.powered)

        # 全开 / 全关（对当前范围生效）
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)
        off_btn = PressButton("全 关", bg="#FFFFFF", fg=C.TEXT, height=52,
                              icon_name="light")
        off_btn.clicked.connect(lambda: self._set_all(False))
        on_btn = PressButton("全 开", bg=C.ACCENT, height=52,
                             icon_name="light_on")
        on_btn.clicked.connect(lambda: self._set_all(True))
        btn_row.addWidget(off_btn, 1)
        btn_row.addWidget(on_btn, 1)
        lay.addLayout(btn_row)

        # 状态摘要
        scope_note = QLabel(f"{'全部房间' if self._scope == '全部' else self._scope}"
                            f" · {on} / {len(lights)} 个灯亮着")
        scope_note.setFont(font(11.5))
        scope_note.setStyleSheet(f"color:{C.TEXT_3}")
        lay.addWidget(scope_note)

        # 灯具卡片（点进设备详情）
        sec = QLabel("灯具")
        sec.setFont(bold(15))
        sec.setStyleSheet(f"color:{C.TEXT}")
        lay.addWidget(sec)
        if lights:
            lay.addWidget(_card_grid(self.win, lights, self.scroll))
        else:
            empty = QLabel("该房间暂无灯具")
            empty.setFont(font(12.5))
            empty.setStyleSheet(f"color:{C.TEXT_3}")
            empty.setAlignment(Qt.AlignCenter)
            empty.setFixedHeight(90)
            lay.addWidget(empty)
        lay.addStretch()

    def _set_all(self, on: bool):
        lights = self._lights()
        n = 0
        for d in lights:
            if d.powered != on:
                self.store.set_prop(d.id, "power", on)
                n += 1
        scope = "全部房间" if self._scope == "全部" else self._scope
        toast(self.win, f"{scope} 灯已{'全部打开' if on else '全部关闭'}"
              + (f"（{n} 变化）" if n else ""))
        # 刷新 chips 状态
        lights_all = [d for d in self.store.devices.values()
                      if d.kind == DeviceKind.LIGHT]
        for i, (_text, s) in enumerate(self._strip._items):
            if s == "全部":
                continue
            cnt = sum(1 for d in lights_all if d.room == s and d.powered)
            self._strip._chips[i].set_text(f"{s}·亮着{cnt}" if cnt else f"{s}·全关")
        self._rebuild()

    def _on_scope(self, scope: str):
        self._scope = scope
        self._rebuild()
