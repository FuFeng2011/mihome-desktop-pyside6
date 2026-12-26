# -*- coding: utf-8 -*-
"""添加设备页：手机米家 App 配网指引 + 一键同步（真实功能）"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import icons
from ..theme import C, bold, font
from ..widgets.basic import Card, NavHeader, PressButton, ScrollPage, toast
from .base import Page


class AddDevicePage(Page):
    def __init__(self, win):
        super().__init__(win)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        nav = NavHeader("添加设备", "手机配网 · 云同步")
        nav.back_clicked.connect(win.pop_page)
        root.addWidget(nav)

        self.scroll = ScrollPage(self)
        self.scroll.body.setSpacing(16)
        root.addWidget(self.scroll, 1)

        bridge = getattr(self.win, "bridge", None)
        logged = bool(bridge and bridge.logged_in)

        # ---------------- 主说明卡
        card = Card(radius=26, padding=24)
        v = QVBoxLayout()
        v.setSpacing(10)
        icon = QLabel()
        icon.setPixmap(icons.pixmap("wifi", C.ACCENT, 56))
        icon.setAlignment(Qt.AlignCenter)
        v.addWidget(icon)

        title = QLabel("新设备请先用手机「米家」App 配网" if logged
                       else "连接小米账号后自动同步设备")
        title.setFont(bold(16))
        title.setStyleSheet(f"color:{C.TEXT}")
        title.setAlignment(Qt.AlignCenter)
        v.addWidget(title)

        steps = ("1. 手机米家 App → 右上角「+」→ 添加设备\n"
                 "2. 按提示完成配网（蓝牙 / Wi-Fi）\n"
                 "3. 回到本应用点下方按钮即可同步" if logged else
                 "本应用通过小米云读取你账号下的全部设备，\n"
                 "无需在本机重新配网。")
        desc = QLabel(steps)
        desc.setFont(font(12.5))
        desc.setStyleSheet(f"color:{C.TEXT_2}")
        desc.setAlignment(Qt.AlignCenter)
        desc.setWordWrap(True)
        v.addWidget(desc)

        if logged:
            sync_btn = PressButton("立即同步设备", bg=C.ACCENT, height=50,
                                   icon_name="refresh")
            sync_btn.clicked.connect(self._sync_now)
        else:
            sync_btn = PressButton("去登录小米账号", bg=C.ACCENT, height=50,
                                   icon_name="qrcode")
            sync_btn.clicked.connect(self._open_login)
        v.addWidget(sync_btn)
        card.body.addLayout(v)
        self.scroll.body.addWidget(card)

        self.scroll.body.addStretch()

    # ------------------------------------------------------------ 组件
    def _section(self, title: str) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(4, 8, 4, 0)
        t = QLabel(title)
        t.setFont(bold(15))
        t.setStyleSheet(f"color:{C.TEXT}")
        lay.addWidget(t)
        lay.addStretch()
        return w

    # ------------------------------------------------------------ 动作
    def _sync_now(self):
        bridge = getattr(self.win, "bridge", None)
        if bridge is None:
            toast(self, "云端模块不可用")
            return
        bridge.sync_once()
        toast(self, "正在从小米云同步设备…")

    def _open_login(self):
        self.win.pop_page()
        self.win.switch_tab(2)
        self.win.profile_page._cloud_sheet()
