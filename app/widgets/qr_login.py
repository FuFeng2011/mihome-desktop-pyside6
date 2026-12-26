# -*- coding: utf-8 -*-
"""扫码登录面板：米家 App 扫码授权（无需密码，天然通过安全验证）"""

from __future__ import annotations

import threading

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from .. import theme
from ..cloud.mi_cloud import log
from ..theme import C, bold, font
from .basic import toast


class QrLoginPanel(QWidget):
    finished = Signal(bool, str)          # ok, message（成功/失败都发）
    _login_ok = Signal(bool, str)         # 内部用：真正完成时才发一次
    qr_ready = Signal(bytes, dict)        # 图片数据, info
    failed = Signal(str)

    def __init__(self, win, parent=None, embedded: bool = False):
        super().__init__(parent)
        self.win = win
        self._embedded = bool(embedded)
        self._done = False
        self._poll_thread: threading.Thread | None = None
        # 跨线程 → 主线程（工作线程没有 Qt 事件循环，不能用 QTimer）
        self.qr_ready.connect(self._show_qr)
        self._login_ok.connect(self._finish)
        self.failed.connect(lambda msg: self._land(False, msg))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(12)

        self.qr_label = QLabel("正在获取登录二维码…")
        self.qr_label.setFixedSize(240, 240)
        self.qr_label.setAlignment(Qt.AlignCenter)
        self.qr_label.setStyleSheet("""
            QLabel{background:#F7F8FA;border:1.5px solid #E3E7EE;border-radius:18px;
                   color:#B4BAC3;font-size:13px;}
        """)
        wrap = QHBoxLayout()
        wrap.addStretch()
        wrap.addWidget(self.qr_label)
        wrap.addStretch()
        lay.addLayout(wrap)

        self.tip = QLabel("打开手机上的「米家」App 扫一扫，确认登录")
        self.tip.setFont(bold(14))
        self.tip.setStyleSheet(f"color:{C.TEXT}")
        self.tip.setAlignment(Qt.AlignCenter)
        self.tip.setWordWrap(True)
        lay.addWidget(self.tip)

        self.sub = QLabel("扫码登录由小米官方流程授权，无需输入密码，\n"
                          "也不会触发短信/人机安全验证")
        self.sub.setFont(font(11.5))
        self.sub.setStyleSheet(f"color:{C.TEXT_2}")
        self.sub.setAlignment(Qt.AlignCenter)
        self.sub.setWordWrap(True)
        lay.addWidget(self.sub)

        self.link = QLabel("")
        self.link.setFont(font(10.5))
        self.link.setStyleSheet(f"color:{C.TEXT_3}")
        self.link.setAlignment(Qt.AlignCenter)
        self.link.setWordWrap(True)
        self.link.setTextInteractionFlags(Qt.TextSelectableByMouse)
        if embedded:
            # 内嵌时把长链接压成一行，详细地址放 tooltip，别抢二维码的高度
            self.link.setFixedHeight(20)
        lay.addWidget(self.link)

        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        self.refresh_btn = QPushButton("刷新二维码")
        self.refresh_btn.setFixedHeight(42)
        self.refresh_btn.setStyleSheet("""
            QPushButton{background:#EFF1F5;border:none;border-radius:13px;
                        font-size:13px;color:#17191E;}
            QPushButton:hover{background:#E4E8EE;}
        """)
        self.refresh_btn.clicked.connect(self.start)
        bottom.addWidget(self.refresh_btn, 1)
        lay.addLayout(bottom)
        if not embedded:
            lay.addStretch()

        QTimer.singleShot(0, self.start)

    # ------------------------------------------------------------ 流程
    def start(self):
        self._done = False
        try:
            self.qr_label.setPixmap(QPixmap())
            self.qr_label.setText("正在获取登录二维码…")
            self.tip.setText("打开手机上的「米家」App 扫一扫，确认登录")
            self.refresh_btn.setEnabled(False)
        except RuntimeError:
            # 面板已被销毁，singleShot 排队的回调这时候才跑到
            return
        bridge = getattr(self.win, "bridge", None)
        if bridge is None:
            self._finish(False, "云端模块不可用")
            return
        client = bridge.client

        def emit(sig, *args):
            # 面板可能在等待扫码期间被关闭（deleteLater）。工作线程里没有
            # 事件循环，晚到的 emit 会抛
            # `RuntimeError: Signal source has been deleted`，就地吞掉即可。
            try:
                sig.emit(*args)
            except RuntimeError:
                pass

        def work():
            try:
                info = client.qr_start()
                try:
                    img = client.qr_get_image(info["qr_url"])
                except Exception:                      # noqa: BLE001
                    img = b""
                emit(self.qr_ready, img, info)
                result = client.qr_wait(info["lp_url"], info.get("timeout", 300))
                if result.get("ok"):
                    emit(self._login_ok, True, result.get("message", ""))
                else:
                    emit(self.failed, result.get("message", "扫码登录未完成"))
            except Exception as exc:                   # noqa: BLE001
                log(f"qr login failed: {exc!r}")
                emit(self.failed, f"扫码登录失败：{exc}")
        threading.Thread(target=work, daemon=True).start()

    def _show_qr(self, img: bytes, info: dict):
        pm = QPixmap()
        if img and pm.loadFromData(img):
            self.qr_label.setPixmap(pm.scaled(
                224, 224, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.qr_label.setText("二维码加载失败，可使用下方链接")
        login_url = info.get("login_url") or ""
        if login_url:
            if self._embedded:
                self.link.setText("无法扫码？链接可复制")
            else:
                self.link.setText(f"无法扫码？在手机浏览器打开：{login_url}")
            self.link.setToolTip(login_url)
        self.refresh_btn.setEnabled(True)

    def _finish(self, ok: bool, message: str):
        if ok and not self._done:
            self._done = True
            self.refresh_btn.setEnabled(True)
            self.tip.setText("登录成功，正在同步设备…")
            self.sub.setText(message)
            log("qr login ok")
        self.finished.emit(ok, message)

    def _land(self, ok: bool, message: str):
        """失败只在本面板显示，不结束登录（超时后仍需能刷新二维码）"""
        if ok:
            self._finish(True, message)
            return
        self.refresh_btn.setEnabled(True)
        self.tip.setText("未完成登录")
        self.sub.setText(message)
        log(f"qr login pending: {message}")
