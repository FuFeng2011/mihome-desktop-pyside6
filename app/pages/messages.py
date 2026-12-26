# -*- coding: utf-8 -*-
"""消息中心"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import icons
from ..theme import C, bold, font
from ..widgets.basic import Card, NavHeader, ScrollPage, toast
from ..widgets.misc import appear
from .base import Page


class MessagesPage(Page):
    def __init__(self, win):
        super().__init__(win)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        nav = NavHeader("消息中心", "设备提醒 · 智能执行记录")
        nav.back_clicked.connect(win.pop_page)
        read_all = QLabel("全部已读")
        read_all.setFont(bold(13))
        read_all.setStyleSheet(f"color:{C.ACCENT}")
        read_all.setCursor(Qt.PointingHandCursor)
        read_all.mousePressEvent = lambda e: self._read_all()
        nav.right.addWidget(read_all)
        root.addWidget(nav)

        self.scroll = ScrollPage(self)
        self.scroll.body.setSpacing(12)
        root.addWidget(self.scroll, 1)
        self._rebuild()

        self.store.messages_changed.connect(self._rebuild)

    def _rebuild(self):
        while self.scroll.body.count():
            item = self.scroll.body.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        msgs = self.store.messages
        if not msgs:
            empty = QLabel("暂无消息")
            empty.setFont(font(13))
            empty.setStyleSheet(f"color:{C.TEXT_3}")
            empty.setAlignment(Qt.AlignCenter)
            empty.setFixedHeight(200)
            self.scroll.body.addWidget(empty)
            return
        for i, m in enumerate(msgs):
            card = Card(radius=18, padding=16)
            row = QHBoxLayout()
            row.setSpacing(14)
            ib = QLabel()
            ib.setPixmap(icons.pixmap(m.icon, m.color, 24))
            row.addWidget(ib)
            texts = QVBoxLayout()
            texts.setSpacing(3)
            head = QHBoxLayout()
            t = QLabel(m.title)
            t.setFont(bold(13.5))
            t.setStyleSheet(f"color:{C.TEXT}")
            head.addWidget(t)
            if m.unread:
                dot = QLabel()
                dot.setFixedSize(8, 8)
                dot.setStyleSheet("background:#F5484A;border-radius:4px;")
                head.addWidget(dot)
            head.addStretch()
            time_lab = QLabel(m.time)
            time_lab.setFont(font(10.5))
            time_lab.setStyleSheet(f"color:{C.TEXT_3}")
            head.addWidget(time_lab)
            texts.addLayout(head)
            body = QLabel(m.body)
            body.setFont(font(12))
            body.setStyleSheet(f"color:{C.TEXT_2}")
            body.setWordWrap(True)
            texts.addWidget(body)
            row.addLayout(texts, 1)
            card.body.addLayout(row)
            self.scroll.body.addWidget(card)
            appear(card, delay=i * 35, duration=360, dy=14)
        self.scroll.body.addStretch()

    def _read_all(self):
        self.store.mark_all_read()
        toast(self, "已全部标记为已读")
