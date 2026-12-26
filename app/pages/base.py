# -*- coding: utf-8 -*-
"""页面基类"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from ..core.store import Store, store
from ..theme import C


class Page(QWidget):
    """所有页面的基类：持有主窗口引用以便跳转；自身绘制不透明背景，
    保证任何层级切换时不会透出下层页面。"""
    def __init__(self, win):
        super().__init__()
        self.win = win

    @property
    def store(self) -> Store:
        return store()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(C.BG))

    def on_enter(self):
        """页面显示时回调（可覆盖）"""
