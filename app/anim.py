# -*- coding: utf-8 -*-
"""动效工具：补间动画 / 弹簧插值 / 帧定时器 / 按压缩放"""

import math
from time import monotonic

from PySide6.QtCore import (QObject, QPropertyAnimation, QEasingCurve, QPoint,
                            QTimer, QVariantAnimation, Signal, Property, Qt)
from PySide6.QtWidgets import QWidget

# 全局动效速度系数：所有 tween 的时长统一乘这个值。
# 想要整体更快/更慢只改这里，不用去改几十个调用点。
SPEED = 0.72

EASE_OUT = QEasingCurve.OutCubic
EASE_IN = QEasingCurve.InCubic
EASE_IN_OUT = QEasingCurve.InOutCubic
EASE_SMOOTH = QEasingCurve.OutQuint
EASE_SPRING = QEasingCurve.OutBack
EASE_LINEAR = QEasingCurve.Linear


def safe_stop(anim):
    """停止动画并容忍底层 C++ 对象已被销毁（DeleteWhenStopped 后的旧引用）"""
    try:
        if anim is not None:
            anim.stop()
    except RuntimeError:
        pass
    return None


def tween(start: float, end: float, duration: int = 320, easing=EASE_OUT,
          on_update=None, on_finished=None, parent: QObject | None = None) -> QVariantAnimation:
    """通用数值补间（对已销毁控件自动停止，避免 RuntimeError）"""
    anim = QVariantAnimation(parent)
    anim.setStartValue(float(start))
    anim.setEndValue(float(end))
    anim.setDuration(max(1, int(duration * SPEED)))
    anim.setEasingCurve(easing)

    def _update(v):
        try:
            if on_update:
                on_update(float(v))
        except RuntimeError:
            safe_stop(anim)

    def _finished():
        try:
            if on_finished:
                on_finished()
        except RuntimeError:
            pass

    if on_update:
        anim.valueChanged.connect(_update)
    if on_finished:
        anim.finished.connect(_finished)
    anim.start(QPropertyAnimation.DeleteWhenStopped)
    return anim


class SpringValue(QObject):
    """真弹簧插值：临界阻尼 + 轻微过冲，按 dt 积分（与帧率无关）。

    stiffness 越大越快；damping 越小越晃。默认参数是一下就到位、
    回弹幅度肉眼刚好能看出来（约 3% 过冲）。
    """
    changed = Signal(float)

    def __init__(self, value: float = 0.0, speed: float = 1.0,
                 stiffness: float = 170.0, parent=None):
        super().__init__(parent)
        self._target = float(value)
        self._value = float(value)
        self._vel = 0.0
        # speed 越大越快：按平方缩放刚度，手感更线性
        self._k = stiffness * max(0.05, float(speed)) ** 2
        self._c = 2.0 * math.sqrt(self._k) * 0.65   # <2*sqrt(k) 才有过冲；0.65 ≈ 7%
        self._subscribed = False
        # 宿主控件销毁时自动退订，避免全局帧信号留着死引用
        self.destroyed.connect(self._stop)

    def set_target(self, target: float):
        target = float(target)
        if abs(target - self._target) < 1e-6:
            return
        self._target = target
        self._start()

    def set_value(self, value: float):
        self._value = self._target = float(value)
        self._vel = 0.0
        self.changed.emit(self._value)

    @property
    def value(self) -> float:
        return self._value

    @property
    def target(self) -> float:
        return self._target

    def _start(self):
        if self._subscribed:
            return
        FrameTimer.instance().subscribe(self._step)
        self._subscribed = True

    def _stop(self):
        if not self._subscribed:
            return
        FrameTimer.instance().unsubscribe(self._step)
        self._subscribed = False

    def _step(self, dt: float):
        diff = self._target - self._value
        # 位置和速度都收敛才停，否则过冲时会提前刹车
        if abs(diff) < 1e-4 and abs(self._vel) < 1e-3:
            self._value = self._target
            self._vel = 0.0
            self._stop()
            self.changed.emit(self._value)
            return
        accel = self._k * diff - self._c * self._vel
        self._vel += accel * dt
        self._value += self._vel * dt
        self.changed.emit(self._value)


class FrameTimer(QObject):
    """全局 60fps 帧信号（供风扇/水波/雷达等持续动画使用）"""
    _instance: "FrameTimer | None" = None
    tick = Signal(float)     # dt 秒

    @classmethod
    def instance(cls) -> "FrameTimer":
        if cls._instance is None:
            cls._instance = FrameTimer()
        return cls._instance

    def __init__(self):
        super().__init__()
        self._timer = QTimer()
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._fire)
        self._last = 0.0
        self._subs = 0

    def _fire(self):
        now = monotonic()
        dt = 0.016 if self._last == 0 else min(0.05, now - self._last)
        self._last = now
        self.tick.emit(dt)

    def subscribe(self, slot) -> int:
        self.tick.connect(slot)
        self._subs += 1
        if self._subs == 1:
            self._last = 0.0
            self._timer.start()
        return self._subs

    def unsubscribe(self, slot):
        try:
            self.tick.disconnect(slot)
            self._subs = max(0, self._subs - 1)
        except RuntimeError:
            pass
        if self._subs == 0:
            self._timer.stop()


class PressAnimMixin:
    """按压缩放 mixin：自绘控件在 paintEvent 中调用 begin_press_paint(painter)。

    自带鼠标事件，按下缩到 0.965，松手以 OutBack 回弹。
    """
    press_scale_default = 0.965

    def init_press_anim(self, scale: float = 0.965, enabled: bool = True):
        self._press_scale = scale
        self._press_cur = 1.0
        self._press_anim = None
        self._press_enabled = enabled
        self.setMouseTracking(True)

    def press_value(self) -> float:
        return getattr(self, "_press_cur", 1.0)

    def _press_to(self, value: float):
        if not getattr(self, "_press_enabled", False):
            return
        try:
            self._press_anim = safe_stop(getattr(self, "_press_anim", None))
            self._press_anim = tween(self._press_cur, value,
                                     150 if value == 1.0 else 90,
                                     EASE_SPRING if value == 1.0 else EASE_OUT,
                                     on_update=self._press_apply, parent=self)
        except RuntimeError:
            # 兜底：控件或动画底层 C++ 对象已销毁（页面切换中收到残留鼠标事件）。
            # safe_stop 已容忍动画自身的销毁，这里防的是新建动画那一步失败；
            # 失败时静默回落到不缩放，绝不让动效异常冒泡成未捕获异常。
            self._press_anim = None

    def _press_apply(self, v: float):
        self._press_cur = v
        self.update()

    def begin_press_paint(self, painter):
        """在 paintEvent 中调用：返回是否已变换（结束后调用 end_press_paint）"""
        v = self.press_value()
        if abs(v - 1.0) < 0.001:
            return False
        painter.save()
        painter.translate(self.width() / 2, self.height() / 2)
        painter.scale(v, v)
        painter.translate(-self.width() / 2, -self.height() / 2)
        return True

    def end_press_paint(self, painter, active: bool):
        if active:
            painter.restore()

    def press_mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and getattr(self, "_press_enabled", False):
            self._press_to(self._press_scale)

    def press_mouseReleaseEvent(self, event):
        self._press_to(1.0)

    def press_leaveEvent(self, event):
        self._press_to(1.0)
