# -*- coding: utf-8 -*-
"""未登录页：手机米家未登录时的空态——什么都不显示，只引导登录。

软件本身不再内置演示设备，未登录时没有任何设备/场景可看。
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import icons
from ..theme import C, bold, font
from ..widgets.basic import PressButton
from .base import Page


class LoginRequiredPage(Page):
    """空态引导页：扫码授权 / 账号密码"""

    login_requested = Signal(str)          # "qr" / "pwd"

    def __init__(self, win):
        super().__init__(win)
        self.setObjectName("loginRequired")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addStretch(1)

        center = QWidget()
        col = QVBoxLayout(center)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.setAlignment(Qt.AlignHCenter)

        logo = QLabel()
        logo.setPixmap(icons.pixmap("home", "#FFFFFF", 72))
        logo.setAlignment(Qt.AlignCenter)
        col.addWidget(logo)
        col.addSpacing(22)

        title = QLabel("登录小米账号")
        title.setFont(bold(26))
        title.setStyleSheet("color:#FFFFFF")
        title.setAlignment(Qt.AlignCenter)
        col.addWidget(title)
        col.addSpacing(10)

        desc = QLabel("登录后自动同步你的家庭、房间与设备")
        desc.setFont(font(12.5))
        desc.setStyleSheet("color:rgba(255,255,255,0.88)")
        desc.setAlignment(Qt.AlignCenter)
        col.addWidget(desc)
        col.addSpacing(30)

        btns = QWidget()
        btns.setFixedWidth(300)
        bl = QHBoxLayout(btns)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(12)
        self.qr_btn = PressButton("扫码登录", bg="#FFFFFF", fg="#2E63E0",
                                  height=48, icon_name="qrcode")
        self.pwd_btn = PressButton("账号密码登录", bg="#FFFFFF",
                                   fg="#FFFFFF", height=48, icon_name="shield",
                                   outline=True)
        self.pwd_btn._bg = "#FFFFFF"      # 描边色，实心色由 _bg2 表达
        self.qr_btn.clicked.connect(lambda: self.login_requested.emit("qr"))
        self.pwd_btn.clicked.connect(lambda: self.login_requested.emit("pwd"))
        bl.addWidget(self.qr_btn, 1)
        bl.addWidget(self.pwd_btn, 1)
        col.addWidget(btns, 0, Qt.AlignHCenter)

        note = QLabel("凭据仅保存在本机 · 也可在「我的」里随时登录")
        note.setFont(font(10.5))
        note.setStyleSheet("color:rgba(255,255,255,0.66)")
        note.setAlignment(Qt.AlignCenter)
        col.addSpacing(18)
        col.addWidget(note)

        root.addWidget(center)
        root.addStretch(1)

    def paintEvent(self, event):
        event.accept()    # 透明：不画背景，让窗口天空渐变透出来
