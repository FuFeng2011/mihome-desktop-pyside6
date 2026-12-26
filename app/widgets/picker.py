# -*- coding: utf-8 -*-
"""滚筒选择器（闹钟那种滚轮）

级联选择不再横向铺一堆按钮，改成 iOS 闹钟那样的多列滚轮：
每列是一个 QListWidget，中间一道选中高亮条，滚动停下时自动吸附到最近一项。

首尾要能滚到中间，靠的是列表上下各插一个 PAD 高的占位项（不可选），
这样第 i 个真实项的滚动位置恒等于 i * ITEM_H，吸附公式不用再算偏移。
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QSize, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QListWidget,
                               QListWidgetItem, QWidget)

from ..theme import C

ITEM_H = 40          # 每项高度，滚动吸附也按它对齐
VISIBLE = 5          # 中间高亮 + 上下各两项
WHEEL_H = ITEM_H * VISIBLE
PAD = (WHEEL_H - ITEM_H) // 2      # 上下留白，让首尾也能滚到中间


class WheelColumn(QListWidget):
    """一列滚轮：滚完自动吸附，选中项回调"""

    changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(WHEEL_H)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setFocusPolicy(Qt.NoFocus)
        # 不能开 uniformItemSizes：列表第一项是 80px 占位，开了它会把所有项都当成 80px
        self.setFrameShape(QListWidget.NoFrame)
        self.setStyleSheet(
            "QListWidget{background:transparent;border:none;outline:none;}"
            f"QListWidget::item{{color:{C.TEXT_2};font-size:15px;padding-left:16px;}}"
            f"QListWidget::item:selected{{color:{C.TEXT};background:transparent;}}"
        )
        self._items: list[str] = []
        self._syncing = False
        self._snapping = None
        self.verticalScrollBar().valueChanged.connect(self._on_scroll)

    # ---------------------------------------------------------------- 数据
    def set_items(self, items: list[str], select: str = ""):
        """换一列内容；能保留原选择就保留"""
        from ..anim import safe_stop
        self._syncing = True
        safe_stop(self._snapping)
        self.clear()
        self._items = list(items)
        self._add_spacer(PAD)
        for name in self._items:
            it = QListWidgetItem(name)
            it.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            it.setSizeHint(QSize(10, ITEM_H))
            self.addItem(it)
        self._add_spacer(PAD)
        self._syncing = False
        self.setVisible(bool(self._items))
        if not self._items:
            return
        row = self._items.index(select) if select in self._items else 0
        self.select(row, emit=False)

    def _add_spacer(self, h: int):
        it = QListWidgetItem("")
        it.setFlags(Qt.NoItemFlags)
        it.setSizeHint(QSize(10, h))
        self.addItem(it)

    def select(self, index: int, emit: bool = True):
        index = max(0, min(index, len(self._items) - 1))
        if not self._items:
            return
        self._syncing = True
        self.setCurrentRow(index + 1)          # +1 跳过顶部占位
        self.verticalScrollBar().setValue(index * ITEM_H)
        self._syncing = False
        if emit:
            self.changed.emit(self._items[index])

    def row(self) -> int:
        r = self.currentRow() - 1
        return max(0, min(r, len(self._items) - 1)) if self._items else -1

    def value(self) -> str:
        r = self.row()
        return self._items[r] if r >= 0 else ""

    # ---------------------------------------------------------------- 吸附
    def _on_scroll(self, value: int):
        if self._syncing or not self._items:
            return
        index = max(0, min(int(round(value / ITEM_H)), len(self._items) - 1))
        self._syncing = True
        self.setCurrentRow(index + 1)
        self._syncing = False
        self.changed.emit(self._items[index])

    def wheelEvent(self, event):
        # 鼠标滚轮一格滚一项，否则一次会滚过头好几项
        delta = event.angleDelta().y()
        if delta:
            self.select(self.row() + (-1 if delta > 0 else 1))
        event.accept()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self._snap()

    def _snap(self):
        from ..anim import safe_stop, tween
        bar = self.verticalScrollBar()
        target = max(0, self.row()) * ITEM_H
        if bar.value() == target:
            return
        safe_stop(self._snapping)
        self._snapping = tween(
            bar.value(), target, 200, easing=QEasingCurve.OutCubic,
            on_update=lambda v: bar.setValue(int(v)), parent=self)


class WheelPicker(QWidget):
    """N 列滚轮 + 中间高亮条

    columns: [(标题, [选项...]), ...]；value() 返回每列当前选中值。
    """

    changed = Signal(list)

    def __init__(self, columns: list[tuple[str, list[str]]], parent=None):
        super().__init__(parent)
        self.setFixedHeight(WHEEL_H)
        self._cols: list[WheelColumn] = []

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for _title, items in columns:
            col = WheelColumn(self)
            col.set_items(items)
            col.changed.connect(self._on_col)
            lay.addWidget(col, 1)
            self._cols.append(col)

    def _on_col(self, _value: str):
        self.changed.emit(self.value())

    def value(self) -> list[str]:
        return [c.value() for c in self._cols]

    def column(self, index: int) -> WheelColumn:
        return self._cols[index]

    def set_column(self, index: int, items: list[str], select: str = ""):
        if index < len(self._cols):
            self._cols[index].set_items(items, select)

    def show_column(self, index: int, visible: bool):
        if index < len(self._cols):
            self._cols[index].setVisible(visible and bool(self._cols[index]._items))

    def paintEvent(self, event):
        """中间那条选中高亮；画在子控件之前，所以列表文字压在它上面"""
        from PySide6.QtGui import QColor, QPainter
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C.ACCENT_SOFT))
        top = (self.height() - ITEM_H) / 2
        p.drawRoundedRect(0, top, self.width(), ITEM_H, 12, 12)


__all__ = ["WheelColumn", "WheelPicker", "ITEM_H", "WHEEL_H"]
