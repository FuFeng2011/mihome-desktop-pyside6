# -*- coding: utf-8 -*-
"""设备控制页基类 + 公共行组件 + 页面工厂"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QVBoxLayout,
                               QWidget)

from .. import icons
from .. import theme
from ..core.models import Device, DeviceKind
from ..theme import C, bold, font, medium, with_alpha
from ..anim import tween
from ..widgets.basic import (Card, HorizontalScroll, IconButton, MiSwitch,
                             NavHeader, PressButton, ScrollPage, open_sheet,
                             toast)
from ..widgets.misc import Chip, appear
from .base import Page


class DevicePageBase(Page):
    """设备页公共骨架：导航栏（返回/标题/收藏/更多）+ 滚动内容"""
    def __init__(self, win, device_id: str):
        super().__init__(win)
        self.device_id = device_id
        d = self.store.device(device_id)
        self.device = d

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.nav = NavHeader(d.name if d else "设备",
                             f"{d.room} · {d.kind_label}" if d else "")
        self.nav.back_clicked.connect(win.pop_page)
        self.nav.right.addSpacing(4)
        self.star_btn = IconButton("star" if (d and d.favorite) else "star_off",
                                   size=40, bg="#EFF1F5", icon_size=19,
                                   fg=C.ORANGE if (d and d.favorite) else C.TEXT_2)
        self.star_btn.clicked.connect(self._toggle_star)
        self.nav.right.addWidget(self.star_btn)
        more = IconButton("more", size=40, bg="#EFF1F5", icon_size=19)
        more.clicked.connect(self._more)
        self.nav.right.addWidget(more)
        root.addWidget(self.nav)

        self.scroll = ScrollPage(self)
        self.scroll.body.setSpacing(16)
        root.addWidget(self.scroll, 1)

        self.store.device_updated.connect(self._on_device_updated)

    # ---------------------------------------------------------- 入场
    def on_enter(self):
        """推入后内容卡片依次淡入。导航栏不参与 —— 它跟页面一起滑进来，
        再淡一次就会先空一帧，看起来像闪白。"""
        for i in range(self.scroll.body.count()):
            w = self.scroll.body.itemAt(i).widget()
            if w is not None:
                appear(w, delay=i * 20, duration=200, dy=10)

    # ---------------------------------------------------------- 子类钩子
    def on_props_changed(self):
        """设备属性变化时刷新界面"""

    def _on_device_updated(self, device_id: str):
        if device_id == self.device_id:
            self.device = self.store.device(device_id)
            self.on_props_changed()

    # ---------------------------------------------------------- 常用行
    def row_switch(self, title: str, subtitle: str, checked: bool,
                   on_toggle, icon_name: str | None = None,
                   accent: str = C.ACCENT) -> QWidget:
        card = Card(radius=theme.SMALL_RADIUS + 6, padding=16)
        row = QHBoxLayout()
        row.setSpacing(14)
        if icon_name:
            box = QWidget()
            box.setFixedSize(42, 42)
            lay = QVBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            icon_lab = QLabel()
            icon_lab.setPixmap(icons.pixmap(icon_name, accent, 22))
            icon_lab.setAlignment(Qt.AlignCenter)
            lay.addWidget(icon_lab)
            row.addWidget(box)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        t = QLabel(title)
        t.setFont(bold(14))
        t.setStyleSheet(f"color:{C.TEXT}")
        texts.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setFont(font(11.5))
            s.setStyleSheet(f"color:{C.TEXT_2}")
            texts.addWidget(s)
        row.addLayout(texts)
        row.addStretch()
        sw = MiSwitch(checked, on_color=accent)
        sw.toggled.connect(on_toggle)
        row.addWidget(sw)
        card.body.addLayout(row)
        return card

    def row_nav(self, title: str, value: str = "", icon_name: str | None = None,
                on_click=None, danger: bool = False) -> QWidget:
        card = Card(radius=theme.SMALL_RADIUS + 6, padding=16)
        row = QHBoxLayout()
        row.setSpacing(14)
        if icon_name:
            icon_lab = QLabel()
            icon_lab.setPixmap(icons.pixmap(icon_name, C.RED if danger else C.TEXT_2, 20))
            row.addWidget(icon_lab)
        t = QLabel(title)
        t.setFont(bold(14))
        t.setStyleSheet(f"color:{C.RED if danger else C.TEXT}")
        row.addWidget(t)
        row.addStretch()
        if value:
            v = QLabel(value)
            v.setFont(font(12.5))
            v.setStyleSheet(f"color:{C.TEXT_2}")
            row.addWidget(v)
        chev = QLabel()
        chev.setPixmap(icons.pixmap("chevron", C.TEXT_3, 16))
        row.addWidget(chev)
        card.body.addLayout(row)
        if on_click:
            card.setCursor(Qt.PointingHandCursor)
            card.mousePressEvent = lambda e: on_click()
        return card

    def chip_row(self, title: str, options: list[str], selected: str,
                 on_pick, accent: str = C.ACCENT, icons_map: dict | None = None) -> QWidget:
        card = Card(radius=theme.SMALL_RADIUS + 6, padding=16)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(12)
        t = QLabel(title)
        t.setFont(bold(13.5))
        t.setStyleSheet(f"color:{C.TEXT}")
        lay.addWidget(t)

        strip = HorizontalScroll(spacing=10)
        strip.setFixedHeight(44)
        chips: list[Chip] = []
        for opt in options:
            chip = Chip(opt, icon_name=(icons_map or {}).get(opt),
                        selected=(opt == selected), accent=accent)
            chip.clicked.connect(lambda _=False, o=opt: self._pick(chips, o, on_pick))
            strip.add(chip)
            chips.append(chip)
        lay.addWidget(strip)
        return card

    @staticmethod
    def _pick(chips: list[Chip], option: str, on_pick):
        for c in chips:
            c.set_selected(c._text == option)
        on_pick(option)

    def title_row(self, title: str, value: str = "") -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(4, 2, 4, 0)
        t = QLabel(title)
        t.setFont(bold(15))
        t.setStyleSheet(f"color:{C.TEXT}")
        lay.addWidget(t)
        lay.addStretch()
        if value:
            v = QLabel(value)
            v.setFont(bold(15))
            v.setStyleSheet(f"color:{C.ACCENT}")
            lay.addWidget(v)
            self._value_label = v
        return w

    # ---------------------------------------------------------- 交互
    def _toggle_star(self):
        self.store.toggle_favorite(self.device_id)
        d = self.store.device(self.device_id)
        self.star_btn.set_icon("star" if d.favorite else "star_off",
                               C.ORANGE if d.favorite else C.TEXT_2)

    def _more(self):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)
        lay.addWidget(self.row_nav("设备名称", self.device.name, "edit",
                                   on_click=self._rename_sheet))
        lay.addWidget(self.row_nav("设备信息", "型号 / 状态 / 所在房间", "info",
                                   on_click=self._device_info))
        lay.addWidget(self.row_nav("智能场景", "", "automation",
                                   on_click=lambda: self.win.switch_tab(1)))
        self.win.open_sheet(content, "设备设置")

    def _device_info(self):
        d = self.device
        did = str(d.props.get("did") or "--")
        model = d.props.get("model") or d.info["label"]
        state = "在线" if d.online else "离线"
        source = "小米云同步" if d.props.get("did") else "本机"
        toast(self, f"{d.name}\n型号：{model}\n设备ID：{did}\n"
                    f"状态：{state} · {d.room}\n数据来源：{source}")

    def _rename_sheet(self):
        self.win.close_sheet()
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)
        edit = QLineEdit(self.device.name)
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
            self.store.rename_device(self.device_id, edit.text())
            self.nav.set_title(edit.text().strip() or self.device.name)
            self.win.close_sheet()
        save.clicked.connect(_save)
        edit.returnPressed.connect(_save)
        self.win.open_sheet(content, "设备名称")


# ------------------------------------------------------------------ 工厂
def open_device_page(win, device_id: str):
    d = win.store.device(device_id) if hasattr(win, "store") else None
    if d is None:
        return
    page = device_page_class(d.kind, d)(win, device_id)
    win.push_page(page)


def device_page_class(kind: DeviceKind, device=None):
    """设备页工厂。

    云端真实设备（有 miot model）一律走规格驱动页：功能全部来自设备自身
    规格，读写用 siid.piid 真实下发，与手机米家同源。手绘页是早期按品类
    写死的（灯固定 8 色块/5 场景/4 定时、空调固定模式表），那些场景云端
    并不存在，语义属性在 send_control 里找不到映射还会被静默丢弃 —— 这
    正是「功能和手机端对不上」的根因。手绘页只留给无 model 的本地/测试
    设备兜底（main._capture_steps 截图、离屏自检都走这里）。
    """
    if device is not None and device.props.get("model"):
        from .spec_device import SpecDevicePage
        return SpecDevicePage

    from . import device_pages as dp
    _HAND = {
        DeviceKind.LIGHT: dp.LightPage,
        DeviceKind.AC: dp.ACPage,
        DeviceKind.VACUUM: dp.VacuumPage,
        DeviceKind.PURIFIER: dp.PurifierPage,
        DeviceKind.HUMIDIFIER: dp.HumidifierPage,
        DeviceKind.FAN: dp.FanPage,
        DeviceKind.CURTAIN: dp.CurtainPage,
        DeviceKind.SENSOR: dp.SensorPage,
        DeviceKind.LOCK: dp.LockPage,
        DeviceKind.SPEAKER: dp.SpeakerPage,
        DeviceKind.KETTLE: dp.KettlePage,
        DeviceKind.CAM: dp.CamPage,
    }
    if kind in _HAND:
        return _HAND[kind]
    # 插座 / 开关 / 路由器 / 网关 / 体脂秤 等 → 规格驱动通用页（渲染设备真实全部功能）
    from .spec_device import SpecDevicePage
    return SpecDevicePage
