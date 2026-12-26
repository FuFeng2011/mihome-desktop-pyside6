# -*- coding: utf-8 -*-
"""可拖拽重排的卡片网格

QGridLayout 里换位置要重建控件，拖动会闪。这里把每张卡片放在自己的
QWidget 容器里，用 setGeometry 手工摆位；拖动时只改容器的几何，
配合 60fps 的补间就能做出手机米家那种「卡片滑开让位」的效果。

拖动开始的门槛是 6 像素：小于它就是普通点击（交给卡片自己响应）。
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRect, Qt, QTimer, Signal
from PySide6.QtWidgets import QWidget

from .. import theme

DRAG_THRESHOLD = 6

MIN_CARD_W = 280
GAP = 12
SCROLLBAR_W = 10


def grid_cols(viewport_width: int) -> int:
    """由 viewport 宽度算列数（首页与二级页共用，避免两套算法给出不同列数）

    无条件预留滚动条宽度：按需出现的滚动条会让可用宽度跳 10px，
    正好跨过 4/3 列临界点，导致同一窗口下设备多的房间 3 列、设备少的 4 列。

    窄屏（竖屏 / 贴半屏）不强行保底 2 列：保底会让卡片撑出容器，
    宽度不够时宁可 1 列。
    """
    vw = viewport_width - SCROLLBAR_W
    margin = theme.PAGE_MARGIN + max(0.0, (vw - theme.CONTENT_MAX) / 2)
    w = int(vw - margin * 2)
    return max(1, min(6, int((w + GAP) // (MIN_CARD_W + GAP))))


class DragGrid(QWidget):
    """卡片网格：拖动重排 + 点击透传"""

    order_changed = Signal(list)          # 新顺序（卡片对象列表）

    def __init__(self, parent=None, spacing: int = GAP, card_height: int = 196,
                 min_card_width: int = MIN_CARD_W):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        self.spacing = spacing
        self.card_height = card_height
        self.min_card_width = min_card_width
        self._cards: list[QWidget] = []
        self._cols = 1
        self._press_id: int | None = None
        self._press_pos = QPoint()
        self._dragging = False
        self._ghost_off = QPoint()
        self._target = -1
        self._drag_card: QWidget | None = None
        self._holder: QWidget | None = None
        self._anim = QTimer(self)
        self._anim.setInterval(16)
        self._anim.timeout.connect(self._animate)

    # ------------------------------------------------------------ 布局
    def set_cards(self, cards: list, cols: int):
        # 只清掉不在新列表里的卡片：窗口缩放时传进来的正是现有卡片，
        # 以前无条件 deleteLater 会把正在用的卡片删掉，界面直接空掉
        keep = set(map(id, cards))
        for c in list(self._cards):
            if id(c) not in keep:
                c.setParent(None)
                c.deleteLater()
        self._cards = list(cards)
        self._cols = max(1, cols)
        self.setMinimumWidth(self.min_card_width)   # 布局先给一个可算的宽度
        for c in self._cards:
            if c.parentWidget() is not self:
                c.setParent(self)
            c.show()
        self._relayout(animate=False)
        self.updateGeometry()

    def cards(self) -> list:
        return list(self._cards)

    def _cell_rect(self, index: int) -> QRect:
        cols = max(1, self._cols)
        total = max(0, self.width_for_cards() - self.spacing * (cols - 1))
        w = max(1, total // cols)
        row, col = divmod(index, cols)
        x = col * (w + self.spacing)
        y = row * (self.card_height + self.spacing)
        return QRect(x, y, w, self.card_height)

    def _target_rects(self, order: list) -> dict:
        return {c: self._cell_rect(i) for i, c in enumerate(order)}

    def _relayout(self, animate: bool):
        cols = max(1, self._cols)
        rows = (len(self._cards) + cols - 1) // cols
        need_h = rows * self.card_height + max(0, rows - 1) * self.spacing
        if self.height() != need_h or self.minimumHeight() != need_h:
            # 只锁高度；宽度交给布局（卡片按网格实际宽度均分）
            self.setFixedHeight(max(need_h, 1))
        targets = self._target_rects(self._cards)
        for card, rect in targets.items():
            if animate:
                card.setProperty("dst", rect)
            else:
                card.setGeometry(rect)
                card.setProperty("dst", None)

    def width_for_cards(self) -> int:
        """父容器给的可用宽度：自己在布局里还没拿到宽度时用它兜底"""
        w = self.width()
        if w > 1:
            return w
        p = self.parentWidget()
        return p.width() if p is not None else 0

    def _animate(self):
        moving = False
        for card in self._cards:
            dst = card.property("dst")
            if not isinstance(dst, QRect):
                continue
            cur = card.geometry()
            if cur == dst:
                card.setProperty("dst", None)
                continue
            nx = cur.x() + (dst.x() - cur.x()) * 0.35
            ny = cur.y() + (dst.y() - cur.y()) * 0.35
            if abs(nx - dst.x()) < 1 and abs(ny - dst.y()) < 1:
                card.setGeometry(dst)
                card.setProperty("dst", None)
            else:
                card.setGeometry(int(nx), int(ny), dst.width(), dst.height())
                moving = True
        if not moving:
            self._anim.stop()

    def _kick(self):
        if not self._anim.isActive():
            self._anim.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._cards:
            self._relayout(animate=False)
    # ------------------------------------------------------------ 拖动
    def _card_hit(self, pos) -> QWidget | None:
        """容器自己接管所有鼠标事件，所以自己算命中哪张卡片"""
        p = pos.toPoint() if isinstance(pos, QPointF) else pos
        for card in self._cards:
            if card.geometry().contains(p):
                return card
        return None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.position().toPoint()
            card = self._card_hit(pos)
            if card is not None:
                self._press_id = self._cards.index(card)
                self._press_pos = pos
                self._press_btn = (card, pos - card.pos())
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press_id is None:
            super().mouseMoveEvent(event)
            return
        card, offset = self._press_btn
        pos = event.position().toPoint()
        if not self._dragging:
            if (pos - self._press_pos).manhattanLength() < DRAG_THRESHOLD:
                event.accept()
                return
            self._begin_drag(card, offset)
        # 拖动中的卡片跟手，其余卡片按「卡片中心过线」决定让位方向
        self._drag_card.move(pos - offset)
        self._update_target()
        event.accept()

    def _begin_drag(self, card, offset):
        self._dragging = True
        self._drag_card = card
        self._ghost_off = offset
        others = [c for c in self._cards if c is not card]
        # 先排好「去掉拖动卡片后」的占位顺序，拖动卡片浮在最上层
        self._others = others
        card.raise_()
        card.setProperty("dst", None)
        self._target = self._index_of(card)

    def _index_of(self, card) -> int:
        return self._cards.index(card) if card in self._cards else -1

    def _ordered_without_drag(self) -> list:
        return [c for c in self._cards if c is not self._drag_card]

    def _slot_under(self) -> int:
        """拖动卡片当前中心对应第几格"""
        center = self._drag_card.geometry().center()
        best, best_d = 0, 1 << 30
        for i in range(len(self._cards)):
            r = self._cell_rect(i)
            d = (r.center() - center).manhattanLength()
            if d < best_d:
                best, best_d = i, d
        return min(best, max(0, len(self._cards) - 1))

    def _update_target(self):
        idx = self._slot_under()
        if idx == self._target:
            return
        self._target = idx
        order = self._ordered_without_drag()
        idx = max(0, min(idx, len(order)))
        order.insert(idx, self._drag_card)
        targets = self._target_rects(order)
        for card, rect in targets.items():
            if card is self._drag_card:
                continue
            card.setProperty("dst", rect)
        self._kick()

    def mouseReleaseEvent(self, event):
        if self._press_id is None:
            super().mouseReleaseEvent(event)
            return
        card, _offset = self._press_btn
        self._press_id = None
        if self._dragging:
            self._dragging = False
            order = self._ordered_without_drag()
            order.insert(max(0, min(self._target, len(order))), self._drag_card)
            self._cards = order
            self._target = -1
            for c in self._cards:
                c.setProperty("dst", self._cell_rect(self._cards.index(c)))
            self._kick()
            self._drag_card = None
            self.order_changed.emit(list(self._cards))
            event.accept()
            return
        # 没拖动过：按点击处理（松手点落在卡片内才算）
        local = (event.position() - card.pos()).toPoint()
        if card.rect().contains(local):
            card.activate(local)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        event.ignore()
