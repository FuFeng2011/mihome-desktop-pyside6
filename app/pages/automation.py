# -*- coding: utf-8 -*-
"""智能页：场景卡片 + 自动化列表 + 新建"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import icons
from .. import theme
from ..theme import C, bold, font, medium, with_alpha
from ..anim import PressAnimMixin
from ..widgets.basic import Card, PressButton, SectionLabel, toast
from ..widgets.misc import SegmentedControl, appear
from ..widgets.tiles import AutomationCard, SceneCard
from .base import Page


class FabButton(QWidget, PressAnimMixin):
    """右下角悬浮新建按钮"""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.92)
        self.setFixedSize(60, 60)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.begin_press_paint(p)
        c = QRectF(0, 0, self.width(), self.height())
        # 光晕
        p.setPen(Qt.NoPen)
        p.setBrush(with_alpha(C.ACCENT, 0.22))
        p.drawEllipse(c.adjusted(-8, -8, 8, 8))
        p.setBrush(QColor(C.ACCENT))
        p.drawEllipse(c)
        pm = icons.pixmap("plus", "#FFFFFF", 26)
        p.drawPixmap(int(c.center().x() - 13), int(c.center().y() - 13), pm)
        self.end_press_paint(p, active)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


class AutomationPage(Page):
    def paintEvent(self, event):
        pass          # 透明：让窗口的天空渐变透出来

    def __init__(self, win):
        super().__init__(win)
        self._tab = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QWidget()
        head.setFixedHeight(66)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(theme.PAGE_MARGIN, 10, theme.PAGE_MARGIN - 8, 6)
        t = QLabel("智能")
        t.setFont(bold(24))
        t.setStyleSheet("color:#FFFFFF")
        hl.addWidget(t)
        hl.addStretch()
        root.addWidget(head)

        tab_wrap = QWidget()
        tl = QHBoxLayout(tab_wrap)
        tl.setContentsMargins(theme.PAGE_MARGIN, 4, theme.PAGE_MARGIN, 10)
        self.seg = SegmentedControl(["智能场景", "自动化"], 0, height=42)
        self.seg.valueChanged.connect(self._switch)
        tl.addWidget(self.seg)
        root.addWidget(tab_wrap)

        self.content = QWidget()
        self.content.setStyleSheet("background:transparent;")
        self.content_lay = QVBoxLayout(self.content)
        self.content_lay.setContentsMargins(theme.PAGE_MARGIN, 6, theme.PAGE_MARGIN, 90)
        self.content_lay.setSpacing(16)
        root.addWidget(self.content, 1)

        self.fab = FabButton(self)
        self.fab.clicked.connect(self._create)
        self.fab.raise_()

        self.store.scenes_changed.connect(self._rebuild)
        self.store.automations_changed.connect(self._rebuild)
        self._rebuild()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fab.move(self.width() - 92, self.height() - 92)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self._reflow)

    def _cols(self) -> int:
        """按卡片最小宽 300 + 间距 16 算列数（2-4 列）"""
        avail = self.width() - theme.PAGE_MARGIN * 2
        return max(2, min(4, (avail + 16) // 316))

    def _reflow(self):
        cols = self._cols()
        if cols != getattr(self, "_last_cols", None):
            self._last_cols = cols
            if self._tab == 0:
                self._rebuild()

    # ------------------------------------------------------------ 构建
    def _clear(self):
        while self.content_lay.count():
            item = self.content_lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
            lay = item.layout()
            if lay:
                while lay.count():
                    sub = lay.takeAt(0)
                    sw = sub.widget()
                    if sw:
                        sw.deleteLater()

    def _bridge(self):
        return getattr(self.win, "bridge", None)

    def _rebuild(self):
        self._clear()
        if self._tab == 0:
            self._build_scenes()
        else:
            self._build_automations()

    def _build_scenes(self):
        scenes = list(self.store.scenes.values())
        cols = self._cols()
        rows: list[QHBoxLayout] = []
        for i, sc in enumerate(scenes):
            if i % cols == 0:
                row = QHBoxLayout()
                row.setSpacing(16)
                self.content_lay.addLayout(row)
                rows.append(row)
            card = SceneCard(sc.id, sc.name, sc.icon, sc.colors)
            card.run_clicked.connect(self._run_scene)
            card.edit_clicked.connect(self._edit_scene)
            rows[-1].addWidget(card, 1)
        if rows:
            for _ in range((-len(scenes)) % cols):
                rows[-1].addWidget(QWidget(), 1)
        if not scenes:
            self._empty("还没有手动场景\n在米家 App 里添加后会同步过来")
            return
        tip = QLabel("点击卡片查看详情，点击『执行』立即运行")
        tip.setFont(font(11.5))
        tip.setStyleSheet("color:rgba(255,255,255,160)")
        tip.setAlignment(Qt.AlignCenter)
        self.content_lay.addWidget(tip)
        self.content_lay.addStretch()

    def _build_automations(self):
        if not self.store.automations:
            self._empty("还没有自动化\n在米家 App 里添加后会同步过来")
            return
        self.content_lay.addWidget(SectionLabel("全部自动化", f"{len(self.store.automations)} 条", light=True))
        for i, auto in enumerate(self.store.automations.values()):
            card = AutomationCard(auto.id, auto.name, auto.icon, auto.condition,
                                  auto.action, auto.enabled)
            card.toggle.connect(self._toggle_auto)
            card.clicked.connect(self._edit_auto)
            self.content_lay.addWidget(card)
            appear(card, delay=i * 40, duration=380, dy=16)
        tip = QLabel("自动化由米家云端按条件触发，这里只做查看")
        tip.setFont(font(11.5))
        tip.setStyleSheet("color:rgba(255,255,255,160)")
        tip.setAlignment(Qt.AlignCenter)
        self.content_lay.addWidget(tip)
        self.content_lay.addStretch()

    def _empty(self, text: str):
        hint = QLabel(text)
        hint.setFont(font(13))
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet("color:rgba(255,255,255,175)")
        self.content_lay.addSpacing(60)
        self.content_lay.addWidget(hint)
        if self._bridge() is not None and self._bridge().logged_in:
            # 半透明白底不能写 rgba()：QColor 解析不了会被当成黑色
            sync = PressButton("立即同步", bg="#FFFFFF", fg=C.TEXT,
                               outline=False, height=44, icon_name="refresh")
            sync.clicked.connect(self._sync_now)
            wrap = QWidget()
            wl = QHBoxLayout(wrap)
            wl.setContentsMargins(0, 0, 0, 0)
            wl.addStretch()
            wl.addWidget(sync)
            wl.addStretch()
            self.content_lay.addWidget(wrap)
        self.content_lay.addStretch()

    # ------------------------------------------------------------ 交互
    def _switch(self, index: int):
        self._tab = index
        self._rebuild()

    def _run_scene(self, scene_id: str):
        bridge = self._bridge()
        if bridge is None:
            toast(self, "云端未连接，无法执行云端场景")
            return
        toast(self, "正在执行…")

        def done(err: str):
            toast(self, "场景已执行" if not err else f"执行失败：{err}")
        bridge.run_scene_async(scene_id, done)

    def _edit_scene(self, scene_id: str):
        sc = self.store.scenes.get(scene_id)
        if not sc:
            return
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)

        info = Card(radius=16, padding=16)
        row = QHBoxLayout()
        row.setSpacing(12)
        ib = QLabel()
        ib.setPixmap(icons.pixmap(sc.icon, sc.colors[1], 26))
        row.addWidget(ib)
        texts = QVBoxLayout()
        t = QLabel(sc.name)
        t.setFont(bold(15))
        t.setStyleSheet(f"color:{C.TEXT}")
        s = QLabel("云端手动场景")
        s.setFont(font(11.5))
        s.setStyleSheet(f"color:{C.TEXT_2}")
        texts.addWidget(t)
        texts.addWidget(s)
        row.addLayout(texts)
        info.body.addLayout(row)
        lay.addWidget(info)

        run = PressButton("立即执行", bg=sc.colors[1], height=48)
        run.clicked.connect(lambda: (self.win.close_sheet(),
                                     self._run_scene(scene_id)))
        lay.addWidget(run)
        self.win.open_sheet(content, "场景详情")

    def _toggle_auto(self, auto_id: str):
        """米家云端开关自动化需要写接口，这里只读展示当前状态"""
        auto = self.store.automations.get(auto_id)
        if auto is not None:
            toast(self, f"『{auto.name}』" + ("已启用" if auto.enabled else "已停用")
                  + "（在米家 App 里可开关）")

    def _edit_auto(self, auto_id: str):
        auto = self.store.automations.get(auto_id)
        if not auto:
            return
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)

        for tag, text, tint in (("当", auto.condition, C.ACCENT),
                                ("就", auto.action, C.ORANGE)):
            card = Card(radius=16, padding=16)
            row = QHBoxLayout()
            row.setSpacing(12)
            badge = QLabel(tag)
            badge.setFont(bold(12))
            badge.setStyleSheet(f"""
                background:{tint};color:white;border-radius:10px;
                padding:5px 12px;
            """)
            row.addWidget(badge)
            txt = QLabel(text)
            txt.setFont(medium(13))
            txt.setStyleSheet(f"color:{C.TEXT}")
            txt.setWordWrap(True)
            row.addWidget(txt, 1)
            card.body.addLayout(row)
            lay.addWidget(card)

        state = Card(radius=16, padding=16)
        srow = QHBoxLayout()
        sl = QLabel("当前状态")
        sl.setFont(font(13))
        sl.setStyleSheet(f"color:{C.TEXT_2}")
        sv = QLabel("已启用" if auto.enabled else "已停用")
        sv.setFont(bold(13))
        sv.setStyleSheet(f"color:{C.ACCENT if auto.enabled else C.TEXT_2}")
        srow.addWidget(sl)
        srow.addStretch()
        srow.addWidget(sv)
        state.body.addLayout(srow)
        lay.addWidget(state)

        tip = QLabel("自动化由米家云端按条件触发，这里只做查看；\n开关和修改请到米家 App 操作。")
        tip.setFont(font(11.5))
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color:{C.TEXT_2}")
        lay.addWidget(tip)
        self.win.open_sheet(content, auto.name)

    def _create(self):
        """云端场景的新建/编辑走米家 App；这里只做同步与说明"""
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(14)

        tip = QLabel("智能场景和自动化都从米家云端读取。\n"
                     "新建、修改、开关请直接在米家 App 里操作，"
                     "这里每 15 秒会自动同步一次。")
        tip.setFont(font(13))
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color:{C.TEXT}")
        lay.addWidget(tip)

        sync = PressButton("立即同步", bg=C.ACCENT, height=50, icon_name="refresh")
        sync.clicked.connect(self._sync_now)
        lay.addWidget(sync)
        self.win.open_sheet(content, "智能场景说明")

    def _sync_now(self):
        bridge = self._bridge()
        if bridge is None:
            toast(self, "云端未连接")
            return
        bridge.sync_once()
        toast(self, "正在从云端同步…")
