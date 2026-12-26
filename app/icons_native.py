# -*- coding: utf-8 -*-
"""原生手绘图标库（米家线条风格）

所有图标在 100x100 虚拟坐标系中用 QPainterPath/基础图元绘制，
线宽 ~ 8%，圆角笔帽 —— 不依赖任何字体文件，冻结打包100%可靠。
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF


# ---------------------------------------------------------------- 绘制基座
def paint(painter: QPainter, name: str, rect: QRectF, color: str) -> bool:
    """在 rect 内绘制图标；未收录返回 False"""
    fn = _ICONS.get(name)
    if fn is None:
        return False
    painter.save()
    try:
        painter.setRenderHint(QPainter.Antialiasing)
        s = rect.width() / 100.0
        painter.translate(rect.topLeft())
        painter.scale(s, s)
        stroke = 100 * _STROKE_W.get(name, 0.085)
        pen = QPen(QColor(color))
        pen.setWidthF(stroke)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        fn(painter)
    finally:
        painter.restore()
    return True


# ---------------------------------------------------------------- 图元助手
def _line(p, x1, y1, x2, y2):
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _poly(p, *pts):
    # pts 是扁平坐标序列 (x1,y1,x2,y2,...)，需两两配对成点
    it = iter(pts)
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in zip(it, it)]))


def _circ(p, cx, cy, r, fill=False):
    if fill:
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(p.pen().color())
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.restore()
    else:
        p.drawEllipse(QPointF(cx, cy), r, r)


def _rc(p, x, y, w, h, r):
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def _arc(p, x, y, w, h, start_deg, span_deg):
    p.drawArc(QRectF(x, y, w, h), int(start_deg * 16), int(span_deg * 16))


def _fill_path(p, path: QPainterPath):
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(p.pen().color())
    p.drawPath(path)
    p.restore()


# ---- 双色调基元：低透明度铺底 + 细描边 = 有体积感的高精度图标 ----
def _tint(p, alpha: float):
    c = QColor(p.pen().color())
    c.setAlphaF(alpha)
    p.setBrush(c)


def _fillr(p, x, y, w, h, r, a=0.16):
    p.save()
    p.setPen(Qt.NoPen)
    _tint(p, a)
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)
    p.restore()


def _fille(p, cx, cy, rx, ry, a=0.16):
    p.save()
    p.setPen(Qt.NoPen)
    _tint(p, a)
    p.drawEllipse(QPointF(cx, cy), rx, ry)
    p.restore()


def _fillp(p, path: QPainterPath, a=0.16):
    p.save()
    p.setPen(Qt.NoPen)
    _tint(p, a)
    p.drawPath(path)
    p.restore()


def _ell(p, x, y, w, h):
    p.drawEllipse(QRectF(x, y, w, h))


def _path(*pts):
    path = QPainterPath()
    path.moveTo(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    path.closeSubpath()
    return path

# ---------------------------------------------------------------- 图标定义
def _home(p):
    _poly(p, 18, 52, 50, 22, 82, 52)
    _line(p, 28, 50, 28, 80)
    _line(p, 72, 50, 72, 80)
    _line(p, 28, 80, 72, 80)
    _line(p, 44, 80, 44, 62)
    _line(p, 56, 80, 56, 62)


def _automation(p):          # 智能：六瓣小花
    _circ(p, 50, 50, 11)
    for cx, cy in ((50, 24), (72, 37), (72, 63), (50, 76), (28, 63), (28, 37)):
        _circ(p, cx, cy, 9)


def _user(p):
    _circ(p, 50, 34, 16)
    _arc(p, 22, 54, 56, 44, 0, 180)


def _back(p):
    _poly(p, 62, 22, 38, 50, 62, 78)


def _chevron(p):
    _poly(p, 40, 22, 62, 50, 40, 78)


def _down(p):
    _poly(p, 22, 38, 50, 62, 78, 38)


def _close(p):
    _line(p, 30, 30, 70, 70)
    _line(p, 70, 30, 30, 70)


def _more(p):
    _line(p, 24, 32, 76, 32)
    _line(p, 24, 50, 76, 50)
    _line(p, 24, 68, 76, 68)


def _plus(p):
    _line(p, 50, 24, 50, 76)
    _line(p, 24, 50, 76, 50)


def _minus(p):
    _line(p, 24, 50, 76, 50)


def _search(p):
    _circ(p, 44, 44, 22)
    _line(p, 60, 60, 80, 80)


def _bell(p):
    _poly(p, 28, 66, 28, 46, 36, 34, 64, 34, 72, 46, 72, 66)
    _line(p, 22, 66, 78, 66)
    _poly(p, 42, 76, 50, 84, 58, 76)


def _star(p, filled):
    pts = [(50, 20), (62, 42), (86, 45), (68, 61), (74, 85), (50, 72), (26, 85),
           (32, 61), (14, 45), (38, 42)]
    path = QPainterPath()
    path.moveTo(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    path.closeSubpath()
    if filled:
        _fill_path(p, path)
    else:
        p.drawPath(path)


def _star_off(p):
    _star(p, False)


def _edit(p):
    _poly(p, 26, 74, 32, 58, 60, 30, 70, 40, 42, 68)
    _line(p, 60, 30, 70, 40)


def _check(p):
    _poly(p, 26, 52, 42, 68, 74, 32)


def _cog(p):
    _circ(p, 50, 50, 24)
    _circ(p, 50, 50, 9)
    import math
    for i in range(8):
        a = math.radians(i * 45)
        _line(p, 50 + 30 * math.cos(a), 50 + 30 * math.sin(a),
              50 + 38 * math.cos(a), 50 + 38 * math.sin(a))


def _info(p):
    _circ(p, 50, 50, 28)
    _circ(p, 50, 33, 3.6, fill=True)
    _line(p, 50, 44, 50, 70)


def _shield(p):
    _poly(p, 50, 16, 80, 28, 80, 50, 50, 84, 20, 50, 20, 28)
    _poly(p, 36, 48, 46, 58, 66, 36)


def _wifi(p):
    _arc(p, 14, 40, 72, 72, 45, 90)
    _arc(p, 28, 54, 44, 44, 45, 90)
    _circ(p, 50, 74, 5, fill=True)


def _refresh(p):
    _arc(p, 22, 22, 56, 56, 40, 260)
    _poly(p, 66, 18, 78, 32, 60, 36)


def _power(p):
    _arc(p, 22, 22, 56, 56, 40, 280)
    _line(p, 50, 20, 50, 48)


def _timer(p):
    _circ(p, 50, 54, 26)
    _line(p, 50, 54, 50, 38)
    _line(p, 50, 54, 62, 62)
    _line(p, 40, 22, 60, 22)


def _calendar(p):
    _rc(p, 20, 26, 60, 56, 8)
    _line(p, 20, 42, 80, 42)
    _line(p, 36, 18, 36, 32)
    _line(p, 64, 18, 64, 32)


def _leaf(p):
    path = QPainterPath()
    path.moveTo(QPointF(24, 78))
    path.cubicTo(QPointF(24, 44), QPointF(46, 22), QPointF(80, 20))
    path.cubicTo(QPointF(80, 54), QPointF(56, 78), QPointF(24, 78))
    path.closeSubpath()
    p.drawPath(path)
    _line(p, 24, 78, 56, 46)


def _eye(p):
    path = QPainterPath()
    path.moveTo(QPointF(16, 50))
    path.cubicTo(QPointF(32, 28), QPointF(68, 28), QPointF(84, 50))
    path.cubicTo(QPointF(68, 72), QPointF(32, 72), QPointF(16, 50))
    path.closeSubpath()
    p.drawPath(path)
    _circ(p, 50, 50, 10)


def _lock(p):
    _rc(p, 26, 44, 48, 36, 8)
    _arc(p, 36, 20, 28, 40, 0, 180)
    _circ(p, 50, 60, 4, fill=True)


def _wallet(p):
    _rc(p, 18, 30, 64, 42, 10)
    _line(p, 18, 44, 82, 44)
    _circ(p, 66, 58, 4, fill=True)


def _cart(p):
    _poly(p, 16, 28, 30, 28, 40, 68, 74, 68, 84, 40, 36, 40)
    _circ(p, 46, 80, 4, fill=True)
    _circ(p, 68, 80, 4, fill=True)


def _people(p):
    _circ(p, 36, 34, 13)
    _arc(p, 14, 54, 44, 36, 0, 180)
    _circ(p, 66, 38, 11)
    _arc(p, 48, 56, 36, 30, 0, 180)


def _room(p):
    _rc(p, 24, 18, 52, 64, 6)
    _circ(p, 64, 52, 3.6, fill=True)


def _history(p):
    _circ(p, 50, 52, 26)
    _line(p, 50, 52, 50, 36)
    _line(p, 50, 52, 62, 58)
    _line(p, 50, 18, 50, 26)


def _alert(p):
    _circ(p, 50, 50, 28)
    _circ(p, 50, 32, 3.6, fill=True)
    _line(p, 50, 43, 50, 70)


def _logout(p):
    _rc(p, 58, 20, 22, 60, 6)
    _line(p, 20, 50, 54, 50)
    _poly(p, 42, 36, 56, 50, 42, 64)


def _share(p):
    _circ(p, 26, 50, 10)
    _circ(p, 74, 26, 10)
    _circ(p, 74, 74, 10)
    _line(p, 35, 45, 65, 31)
    _line(p, 35, 55, 65, 69)


def _delete(p):
    _line(p, 30, 28, 70, 28)
    _rc(p, 24, 36, 52, 46, 6)
    _line(p, 42, 46, 42, 68)
    _line(p, 58, 46, 58, 68)
    _line(p, 42, 20, 58, 20)


def _qrcode(p):
    _rc(p, 18, 18, 24, 24, 4)
    _rc(p, 58, 18, 24, 24, 4)
    _rc(p, 18, 58, 24, 24, 4)
    _circ(p, 64, 64, 4, fill=True)
    _circ(p, 76, 76, 4, fill=True)
    _circ(p, 64, 76, 4, fill=True)


def _chart(p):
    _line(p, 18, 82, 82, 82)
    _rc(p, 26, 50, 12, 28, 4)
    _rc(p, 44, 34, 12, 44, 4)
    _rc(p, 62, 20, 12, 58, 4)


def _arrow_right(p):
    _line(p, 24, 50, 72, 50)
    _poly(p, 56, 34, 74, 50, 56, 66)


def _help(p):
    _circ(p, 50, 50, 28)
    _arc(p, 38, 24, 24, 24, 0, -160)
    _line(p, 50, 46, 50, 58)
    _circ(p, 50, 70, 3.6, fill=True)


def _sun(p):
    _circ(p, 50, 50, 17)
    import math
    for i in range(8):
        a = math.radians(i * 45)
        _line(p, 50 + 26 * math.cos(a), 50 + 26 * math.sin(a),
              50 + 36 * math.cos(a), 50 + 36 * math.sin(a))


def _moon(p):
    path = QPainterPath()
    path.moveTo(QPointF(62, 18))
    path.arcTo(QRectF(22, 18, 62, 62), 90, 240)
    path.arcTo(QRectF(30, 22, 56, 56), 330, -240)
    path.closeSubpath()
    _fill_path(p, path)


def _map(p):
    path = QPainterPath()
    path.moveTo(QPointF(50, 16))
    path.cubicTo(QPointF(66, 16), QPointF(78, 28), QPointF(78, 42))
    path.cubicTo(QPointF(78, 62), QPointF(50, 86), QPointF(50, 86))
    path.cubicTo(QPointF(50, 86), QPointF(22, 62), QPointF(22, 42))
    path.cubicTo(QPointF(22, 28), QPointF(34, 16), QPointF(50, 16))
    path.closeSubpath()
    p.drawPath(path)
    _circ(p, 50, 42, 9)


def _mic(p):
    _rc(p, 40, 16, 20, 34, 10)
    _arc(p, 30, 40, 40, 40, 0, 180)
    _line(p, 50, 60, 50, 76)
    _line(p, 36, 78, 64, 78)


def _speaker(p):
    _rc(p, 30, 14, 40, 72, 10)
    _circ(p, 50, 62, 12)
    _circ(p, 50, 32, 4, fill=True)


# ---- 播放控制（媒体键）----
def _i_play(p):
    path = QPainterPath()
    path.moveTo(QPointF(36, 26))
    path.lineTo(QPointF(36, 74))
    path.lineTo(QPointF(76, 50))
    path.closeSubpath()
    _fill_path(p, path)


def _i_pause(p):
    _line(p, 40, 28, 40, 72)
    _line(p, 60, 28, 60, 72)


def _i_skip_next(p):
    path = QPainterPath()
    path.moveTo(QPointF(34, 28))
    path.lineTo(QPointF(34, 72))
    path.lineTo(QPointF(64, 50))
    path.closeSubpath()
    _fill_path(p, path)
    _line(p, 74, 28, 74, 72)


def _i_skip_prev(p):
    _line(p, 26, 28, 26, 72)
    path = QPainterPath()
    path.moveTo(QPointF(66, 28))
    path.lineTo(QPointF(66, 72))
    path.lineTo(QPointF(36, 50))
    path.closeSubpath()
    _fill_path(p, path)


def _gift(p):
    _rc(p, 20, 40, 60, 40, 6)
    _line(p, 50, 40, 50, 80)
    _arc(p, 26, 20, 22, 24, 0, 180)
    _arc(p, 52, 20, 22, 24, 0, 180)


def _thermometer(p):
    _rc(p, 42, 16, 16, 44, 8)
    _circ(p, 50, 70, 13)
    _circ(p, 50, 70, 7, fill=True)
    _line(p, 50, 40, 50, 62)


def _droplet(p):
    path = QPainterPath()
    path.moveTo(QPointF(50, 16))
    path.cubicTo(QPointF(50, 16), QPointF(78, 46), QPointF(78, 60))
    path.arcTo(QRectF(22, 46, 56, 56), 0, -180)
    path.cubicTo(QPointF(22, 46), QPointF(50, 16), QPointF(50, 16))
    path.closeSubpath()
    p.drawPath(path)


def _bulb(p, filled):
    _circ(p, 50, 42, 22)
    _line(p, 40, 62, 40, 72)
    _line(p, 60, 62, 60, 72)
    _line(p, 40, 78, 60, 78)
    if filled:
        _circ(p, 50, 42, 14, fill=True)


def _light(p):
    _bulb(p, False)


def _light_on(p):
    _bulb(p, True)


def _humidifier(p):
    _droplet(p)
    _line(p, 34, 56, 66, 56)
    _line(p, 36, 68, 64, 68)


def _fan(p):
    _circ(p, 50, 50, 8, fill=True)
    import math
    for i in range(3):
        a = math.radians(i * 120)
        _line(p, 50 + 10 * math.cos(a), 50 + 10 * math.sin(a),
              50 + 34 * math.cos(a), 50 + 34 * math.sin(a))
    _circ(p, 50, 50, 34)


def _ac(p):
    _rc(p, 14, 26, 72, 30, 10)
    _line(p, 26, 41, 74, 41)
    _poly(p, 32, 66, 38, 74, 44, 66)
    _poly(p, 56, 66, 62, 74, 68, 66)


def _vacuum(p):
    _circ(p, 50, 50, 30)
    _circ(p, 50, 50, 11)
    _line(p, 50, 20, 50, 32)


def _purifier(p):
    _rc(p, 26, 14, 48, 72, 10)
    _circ(p, 50, 38, 11)
    _line(p, 36, 58, 64, 58)
    _line(p, 36, 68, 64, 68)


def _curtain(p):
    _line(p, 14, 22, 86, 22)
    _rc(p, 22, 28, 24, 52, 4)
    _rc(p, 54, 28, 24, 52, 4)
    _line(p, 34, 34, 34, 74)
    _line(p, 66, 34, 66, 74)


def _plug(p):
    _poly(p, 36, 30, 36, 52, 42, 60, 42, 74, 58, 74, 58, 60, 64, 52, 64, 30)
    _line(p, 42, 30, 42, 18)
    _line(p, 58, 30, 58, 18)
    _line(p, 36, 44, 64, 44)


def _kettle(p):
    _poly(p, 28, 40, 72, 40, 66, 78, 34, 78)
    _arc(p, 62, 26, 28, 28, 250, 160)
    _line(p, 40, 28, 60, 28)


def _tv(p):
    _rc(p, 14, 24, 72, 46, 6)
    _line(p, 38, 82, 62, 82)
    _line(p, 50, 70, 50, 82)


def _cam(p):
    _rc(p, 14, 32, 52, 36, 8)
    _circ(p, 40, 50, 11)
    _rc(p, 66, 38, 14, 22, 5)


def _molecule(p):
    _circ(p, 34, 38, 9)
    _circ(p, 66, 38, 9)
    _circ(p, 50, 66, 9)
    _line(p, 42, 43, 58, 43)
    _line(p, 39, 46, 47, 59)
    _line(p, 61, 46, 53, 59)


def _scene_home(p):
    _home(p)


def _scene_out(p):
    _poly(p, 14, 46, 46, 20, 78, 46)
    _line(p, 24, 44, 24, 76)
    _line(p, 68, 44, 68, 76)
    _line(p, 24, 76, 68, 76)
    _line(p, 40, 76, 40, 58)
    _line(p, 56, 76, 56, 58)


def _scene_sleep(p):
    _moon(p)


def _scene_wake(p):
    _arc(p, 30, 34, 40, 40, 0, 180)
    _line(p, 16, 76, 84, 76)
    import math
    for dx in (-30, 0, 30):
        _line(p, 50 + dx, 28, 50 + dx, 18)


def _scene_movie(p):
    _rc(p, 12, 24, 76, 52, 10)
    path = QPainterPath()
    path.moveTo(QPointF(42, 38))
    path.lineTo(QPointF(66, 50))
    path.lineTo(QPointF(42, 62))
    path.closeSubpath()
    _fill_path(p, path)


def _scene_read(p):
    path = QPainterPath()
    path.moveTo(QPointF(50, 30))
    path.cubicTo(QPointF(42, 22), QPointF(28, 22), QPointF(20, 26))
    path.lineTo(QPointF(20, 72))
    path.cubicTo(QPointF(28, 68), QPointF(42, 68), QPointF(50, 76))
    path.cubicTo(QPointF(58, 68), QPointF(72, 68), QPointF(80, 72))
    path.lineTo(QPointF(80, 26))
    path.cubicTo(QPointF(72, 22), QPointF(58, 22), QPointF(50, 30))
    path.closeSubpath()
    p.drawPath(path)
    _line(p, 50, 30, 50, 76)


def _scene_party(p):
    _gift(p)


def _scene_bath(p):
    _droplet(p)
    _line(p, 22, 82, 44, 82)
    _line(p, 56, 82, 78, 82)


def _check_circle(p):
    _circ(p, 50, 50, 30)
    _poly(p, 34, 50, 45, 61, 67, 38)


# ================================================================ 设备图标
# 按设备名称绘制的高精度图标：低透明度铺底 + 细描边，54px 下仍有体积感

def _d_lamp(p):                      # 台灯 / 床头灯 / 夜灯
    shade = _path((26, 16), (74, 16), (64, 48), (36, 48))
    _fillp(p, shade)
    p.drawPath(shade)
    _line(p, 50, 48, 50, 72)
    _fillr(p, 32, 70, 36, 7, 3)
    _rc(p, 32, 70, 36, 7, 3)
    _rc(p, 24, 78, 52, 6, 3)
    _line(p, 38, 84, 62, 84)
    # 灯光
    _line(p, 24, 54, 16, 62)
    _line(p, 76, 54, 84, 62)


def _d_ceiling(p):                   # 顶灯（吸顶灯，仰视）
    _fille(p, 50, 44, 30, 21)
    _ell(p, 20, 23, 60, 42)
    _ell(p, 33, 33, 34, 22)
    _fille(p, 50, 44, 12, 6, 0.28)
    _line(p, 50, 52, 50, 58)


def _d_downlight(p):                 # 筒灯 / 射灯
    _fille(p, 50, 36, 24, 24)
    _circ(p, 50, 36, 24)
    _circ(p, 50, 36, 15)
    _fille(p, 50, 36, 9, 9, 0.30)
    _line(p, 24, 30, 14, 22)
    _line(p, 76, 30, 86, 22)
    for dx in (-14, 0, 14):
        _line(p, 50 + dx * 0.55, 62, 50 + dx, 82)


def _d_strip(p):                     # 灯带 / 条形灯
    _fillr(p, 8, 42, 84, 16, 8)
    _rc(p, 8, 42, 84, 16, 8)
    for x in (26, 40, 54, 68):
        _circ(p, x, 50, 2.6, fill=True)
    for x in (20, 44, 68):
        _line(p, x, 34, x, 26)
        _line(p, x, 66, x, 74)


def _d_ac(p):                        # 空调
    _fillr(p, 8, 26, 84, 30, 10)
    _rc(p, 8, 26, 84, 30, 10)
    _line(p, 16, 42, 84, 42)
    _line(p, 16, 50, 62, 50)
    _fillr(p, 68, 32, 16, 7, 3)
    _rc(p, 68, 32, 16, 7, 3)
    for x in (20, 36, 52, 68):
        _line(p, x, 62, x - 6, 78)


def _d_fan(p):                       # 风扇 / 循环扇
    import math
    _fille(p, 50, 36, 27, 27)
    _circ(p, 50, 36, 27)
    _circ(p, 50, 36, 20)
    for i in range(3):
        a = math.radians(i * 120 - 90)
        b = math.radians(i * 120 - 50)
        _line(p, 50 + 6 * math.cos(a), 36 + 6 * math.sin(a),
              50 + 18 * math.cos(b), 36 + 18 * math.sin(b))
    _circ(p, 50, 36, 4, fill=True)
    _line(p, 50, 63, 50, 80)
    _rc(p, 30, 78, 40, 8, 4)


def _d_purifier(p):                  # 空气净化器
    _fillr(p, 28, 14, 44, 68, 12)
    _rc(p, 28, 14, 44, 68, 12)
    _fille(p, 50, 16, 16, 5, 0.26)
    _ell(p, 34, 12, 32, 9)
    for y in (36, 44, 52, 60):
        _line(p, 38, y, 62, y)
    _circ(p, 50, 72, 2.6, fill=True)
    _line(p, 34, 82, 66, 82)


def _d_humidifier(p):                # 加湿器
    body = _path((30, 34), (70, 34), (68, 84), (32, 84))
    _fillp(p, body)
    p.drawPath(body)
    _fillr(p, 42, 24, 16, 11, 4)
    _rc(p, 42, 24, 16, 11, 4)
    _line(p, 36, 66, 64, 66)
    _fillr(p, 34, 74, 32, 8, 3, 0.26)
    for dx in (-12, 0, 12):
        _arc(p, 50 + dx - 7, 6, 14, 14, 90, 180)


def _d_vacuum(p):                    # 扫地机器人（俯视）
    _fille(p, 50, 54, 31, 31)
    _circ(p, 50, 54, 31)
    _arc(p, 16, 30, 68, 68, 30, 120)
    _fille(p, 50, 18, 8, 6)
    _rc(p, 43, 14, 14, 12, 6)
    _circ(p, 50, 54, 8)
    _circ(p, 50, 54, 2.5, fill=True)
    _line(p, 28, 74, 14, 86)
    _circ(p, 34, 80, 3, fill=True)
    _line(p, 26, 40, 20, 32)


def _d_speaker(p):                   # 智能音箱（圆柱 + 喇叭网罩）
    _fillr(p, 30, 20, 40, 62, 16)
    _rc(p, 30, 20, 40, 62, 16)
    _ell(p, 36, 16, 28, 10)
    _circ(p, 44, 27, 1.8, fill=True)
    _circ(p, 50, 27, 1.8, fill=True)
    _circ(p, 56, 27, 1.8, fill=True)
    _fille(p, 50, 56, 15, 15, 0.12)
    _circ(p, 50, 56, 15)
    for dx in (-6, 0, 6):
        _circ(p, 50 + dx, 56, 1.6, fill=True)
    _fillr(p, 44, 75, 12, 4, 2, 0.30)


def _d_speaker_touch(p):             # 触屏音箱
    _fillr(p, 14, 24, 60, 40, 6)
    _rc(p, 14, 24, 60, 40, 6)
    _rc(p, 21, 30, 46, 27, 3)
    _fillr(p, 24, 33, 40, 21, 2, 0.10)
    stand = _path((30, 64), (70, 64), (64, 78), (36, 78))
    _fillp(p, stand)
    p.drawPath(stand)
    _line(p, 50, 64, 50, 72)


def _d_lock(p):                      # 智能门锁
    _fillr(p, 34, 10, 32, 78, 10)
    _rc(p, 34, 10, 32, 78, 10)
    _circ(p, 50, 26, 7)
    _arc(p, 45, 21, 10, 10, 200, 140)
    _line(p, 42, 46, 58, 46)
    _line(p, 42, 46, 42, 56)
    _line(p, 58, 46, 58, 56)
    _fillr(p, 44, 58, 12, 6, 3)
    _circ(p, 50, 76, 3, fill=True)


def _d_presence(p):                  # 人体存在传感器
    _circ(p, 34, 26, 8)
    arc = _path((20, 60), (20, 40), (48, 40), (48, 60))
    _fillp(p, arc, 0.14)
    p.drawPath(arc)
    for r, x in ((18, 56), (26, 62), (34, 68)):
        _arc(p, x, 52 - r / 2, r, r, -60, 120)
    _circ(p, 66, 66, 4, fill=True)
    _line(p, 30, 72, 30, 84)
    _line(p, 44, 72, 44, 84)


def _d_gateway(p):                   # 网关
    _fillr(p, 20, 36, 60, 38, 9)
    _rc(p, 20, 36, 60, 38, 9)
    _line(p, 30, 36, 22, 16)
    _line(p, 70, 36, 78, 16)
    _circ(p, 22, 16, 2.5, fill=True)
    _circ(p, 78, 16, 2.5, fill=True)
    _line(p, 30, 52, 70, 52)
    for x in (32, 40, 48):
        _circ(p, x, 62, 2, fill=True)
    _line(p, 32, 74, 68, 74)


def _d_tv(p):                        # 电视
    _fillr(p, 8, 20, 84, 50, 7)
    _rc(p, 8, 20, 84, 50, 7)
    _rc(p, 16, 27, 68, 36, 3)
    _fillr(p, 19, 30, 62, 30, 2, 0.10)
    _line(p, 50, 70, 50, 80)
    _rc(p, 34, 78, 32, 6, 3)


def _d_monitor(p):                   # 电脑 / 显示器
    _fillr(p, 10, 18, 80, 48, 6)
    _rc(p, 10, 18, 80, 48, 6)
    _rc(p, 17, 25, 66, 34, 2)
    _fillr(p, 20, 28, 60, 28, 2, 0.10)
    _line(p, 50, 66, 50, 76)
    _rc(p, 36, 76, 28, 6, 3)
    _line(p, 26, 88, 74, 88)


def _d_printer(p):                   # 打印机
    _fillr(p, 30, 20, 40, 18, 3)
    _rc(p, 30, 20, 40, 18, 3)
    _fillr(p, 14, 38, 72, 32, 7)
    _rc(p, 14, 38, 72, 32, 7)
    _line(p, 24, 48, 76, 48)
    _fillr(p, 30, 54, 40, 10, 2, 0.10)
    _circ(p, 74, 62, 2.2, fill=True)
    _rc(p, 28, 70, 44, 14, 3)


def _d_scale(p):                     # 体脂秤
    _fillr(p, 14, 28, 72, 50, 12)
    _rc(p, 14, 28, 72, 50, 12)
    for cx, cy in ((26, 40), (74, 40), (26, 66), (74, 66)):
        _fille(p, cx, cy, 7, 7, 0.16)
    _rc(p, 40, 44, 20, 13, 3)
    _line(p, 46, 50, 54, 50)
    _line(p, 46, 54, 50, 54)


def _d_aroma(p):                     # 香氛机 / 香薰（细颈瓶 + 扩香棒）
    _fillr(p, 36, 50, 28, 34, 10)
    _rc(p, 36, 50, 28, 34, 10)
    _line(p, 46, 50, 46, 40)
    _line(p, 54, 50, 54, 40)
    _line(p, 46, 40, 54, 40)
    _line(p, 37, 24, 44, 40)
    _line(p, 50, 22, 50, 40)
    _line(p, 63, 24, 56, 40)
    _line(p, 40, 71, 60, 71)
    _fillr(p, 38, 76, 24, 8, 3, 0.24)


def _d_switch(p):                    # 多位开关面板
    _fillr(p, 18, 12, 64, 76, 9)
    _rc(p, 18, 12, 64, 76, 9)
    for x, y in ((26, 20), (52, 20), (26, 50), (52, 50)):
        _fillr(p, x, y, 22, 24, 4)
        _rc(p, x, y, 22, 24, 4)
    _circ(p, 50, 80, 2.2, fill=True)


def _d_plug(p):                      # 插座 / 供电
    _fillr(p, 22, 22, 56, 56, 12)
    _rc(p, 22, 22, 56, 56, 12)
    _fillr(p, 38, 36, 7, 16, 3)
    _rc(p, 38, 36, 7, 16, 3)
    _fillr(p, 55, 36, 7, 16, 3)
    _rc(p, 55, 36, 7, 16, 3)
    _circ(p, 50, 66, 4)


def _d_washer(p):                    # 洗衣机
    _fillr(p, 14, 10, 72, 80, 10)
    _rc(p, 14, 10, 72, 80, 10)
    _line(p, 14, 30, 86, 30)
    _line(p, 28, 20, 44, 20)
    _circ(p, 74, 20, 3)
    _circ(p, 50, 58, 22)
    _circ(p, 50, 58, 13)
    _circ(p, 50, 58, 4, fill=True)


def _d_router(p):                    # 路由器
    _fillr(p, 14, 46, 72, 34, 8)
    _rc(p, 14, 46, 72, 34, 8)
    _line(p, 30, 46, 22, 18)
    _line(p, 70, 46, 78, 18)
    _circ(p, 22, 18, 2.5, fill=True)
    _circ(p, 78, 18, 2.5, fill=True)
    for x in (30, 38, 46):
        _circ(p, x, 63, 2, fill=True)
    _line(p, 58, 63, 78, 63)


def _d_cooker(p):                    # 电饭煲
    _fillr(p, 16, 40, 68, 44, 14)
    _rc(p, 16, 40, 68, 44, 14)
    _rc(p, 20, 30, 60, 12, 6)
    _line(p, 40, 16, 60, 16)
    _line(p, 40, 16, 40, 30)
    _line(p, 60, 16, 60, 30)
    _line(p, 28, 62, 72, 62)
    _circ(p, 50, 38, 3, fill=True)


def _d_amp(p):                       # 功放 / 放大器
    _fillr(p, 10, 30, 80, 40, 8)
    _rc(p, 10, 30, 80, 40, 8)
    _circ(p, 28, 50, 9)
    _circ(p, 28, 50, 3, fill=True)
    _circ(p, 50, 50, 9)
    _circ(p, 50, 50, 3, fill=True)
    for x in (68, 74, 80):
        _circ(p, x, 46, 1.8, fill=True)
    _line(p, 68, 62, 82, 62)


def _d_dryer(p):                     # 干衣机
    _fillr(p, 14, 10, 72, 80, 10)
    _rc(p, 14, 10, 72, 80, 10)
    _line(p, 14, 30, 86, 30)
    _circ(p, 74, 20, 3)
    _line(p, 28, 20, 44, 20)
    _circ(p, 50, 58, 22)
    for dy in (-7, 0, 7):
        _line(p, 38, 58 + dy, 62, 58 + dy)


def _d_dishwasher(p):                # 洗碗机
    _fillr(p, 12, 14, 76, 74, 9)
    _rc(p, 12, 14, 76, 74, 9)
    _line(p, 12, 34, 88, 34)
    _line(p, 26, 24, 50, 24)
    _circ(p, 74, 24, 3)
    _circ(p, 38, 56, 9)
    _circ(p, 60, 56, 9)
    _line(p, 24, 74, 76, 74)


def _d_fridge(p):                    # 冰箱
    _fillr(p, 22, 8, 56, 84, 7)
    _rc(p, 22, 8, 56, 84, 7)
    _line(p, 22, 40, 78, 40)
    _line(p, 64, 18, 64, 32)
    _line(p, 64, 50, 64, 68)


def _d_waterpurifier(p):             # 净水器
    _fillr(p, 28, 10, 44, 62, 8)
    _rc(p, 28, 10, 44, 62, 8)
    _line(p, 28, 28, 72, 28)
    drop = _path((50, 38), (60, 50), (50, 62), (40, 50), (50, 38))
    p.drawPath(drop)
    _line(p, 50, 72, 50, 82)
    _line(p, 40, 84, 60, 84)


def _d_waterheater(p):               # 热水器
    _fillr(p, 24, 20, 52, 62, 26)
    _rc(p, 24, 20, 52, 62, 26)
    _line(p, 34, 20, 34, 8)
    _line(p, 66, 20, 66, 8)
    for dy in (-12, 2, 16):
        _line(p, 40, 48 + dy, 52, 48 + dy)
    _line(p, 58, 48, 60, 48)


def _d_hood(p):                      # 油烟机
    _fillr(p, 34, 10, 32, 22, 5)
    _rc(p, 34, 10, 32, 22, 5)
    _rc(p, 18, 32, 64, 20, 6)
    _line(p, 22, 52, 18, 62)
    _line(p, 78, 52, 82, 62)
    _circ(p, 38, 78, 8)
    _circ(p, 62, 78, 8)


def _d_microwave(p):                 # 微波炉
    _fillr(p, 8, 26, 84, 48, 8)
    _rc(p, 8, 26, 84, 48, 8)
    _rc(p, 16, 34, 52, 32, 4)
    _line(p, 70, 34, 70, 66)
    for y in (40, 50, 60):
        _line(p, 76, y, 82, y)


def _d_oven(p):                      # 烤箱
    _fillr(p, 10, 22, 80, 56, 8)
    _rc(p, 10, 22, 80, 56, 8)
    _line(p, 10, 38, 90, 38)
    _rc(p, 20, 46, 60, 24, 4)
    for x in (70, 78):
        _circ(p, x, 30, 2.4, fill=True)


def _d_airfryer(p):                  # 空气炸锅
    _rc(p, 38, 8, 24, 10, 5)
    _line(p, 50, 18, 50, 26)
    _fillr(p, 22, 26, 56, 62, 14)
    _rc(p, 22, 26, 56, 62, 14)
    _line(p, 22, 44, 78, 44)
    _line(p, 36, 58, 64, 58)
    _line(p, 36, 66, 64, 66)


def _d_induction(p):                 # 电磁炉
    _fillr(p, 10, 30, 80, 44, 7)
    _rc(p, 10, 30, 80, 44, 7)
    _circ(p, 40, 52, 14)
    _circ(p, 40, 52, 6)
    _circ(p, 72, 42, 2.4, fill=True)
    _circ(p, 72, 58, 2.4, fill=True)


def _d_juicer(p):                    # 破壁机 / 豆浆机
    _fillr(p, 30, 12, 40, 16, 5)
    _rc(p, 30, 12, 40, 16, 5)
    _rc(p, 28, 28, 44, 42, 4)
    _line(p, 34, 36, 34, 62)
    _line(p, 66, 36, 66, 62)
    _fillr(p, 22, 70, 56, 20, 7)
    _rc(p, 22, 70, 56, 20, 7)
    _circ(p, 50, 80, 3, fill=True)


def _d_dehumidifier(p):              # 除湿机
    _fillr(p, 20, 12, 60, 78, 9)
    _rc(p, 20, 12, 60, 78, 9)
    _line(p, 20, 34, 80, 34)
    for x in (32, 44, 56, 68):
        _line(p, x, 22, x, 28)
    drop = _path((50, 44), (60, 56), (50, 68), (40, 56), (50, 44))
    p.drawPath(drop)


def _d_heater(p):                    # 取暖器
    _fillr(p, 16, 18, 68, 64, 8)
    _rc(p, 16, 18, 68, 64, 8)
    for x in (32, 44, 56, 68):
        _line(p, x, 28, x, 72)
    _line(p, 24, 84, 76, 84)


def _d_freshair(p):                  # 新风机
    _fillr(p, 10, 26, 80, 48, 8)
    _rc(p, 10, 26, 80, 48, 8)
    for y in (38, 50, 62):
        _line(p, 22, y, 44, y)
    _line(p, 54, 50, 76, 50)
    _line(p, 70, 44, 76, 50)
    _line(p, 70, 56, 76, 50)


def _d_projector(p):                 # 投影仪
    _fillr(p, 10, 34, 56, 32, 7)
    _rc(p, 10, 34, 56, 32, 7)
    _circ(p, 26, 50, 7)
    _circ(p, 26, 50, 3, fill=True)
    _line(p, 66, 42, 88, 30)
    _line(p, 66, 50, 88, 50)
    _line(p, 66, 58, 88, 70)


def _d_doorbell(p):                  # 门铃
    _fillr(p, 30, 8, 40, 80, 10)
    _rc(p, 30, 8, 40, 80, 10)
    _circ(p, 50, 26, 6)
    _circ(p, 50, 56, 9)
    _circ(p, 50, 56, 4, fill=True)


def _d_smoke(p):                     # 烟雾报警
    _circ(p, 50, 52, 24)
    _circ(p, 50, 52, 5, fill=True)
    for a in ((50, 18, 50, 10), (50, 94, 50, 86), (16, 52, 8, 52), (92, 52, 84, 52)):
        _line(p, *a)


def _d_gas(p):                       # 燃气报警
    _circ(p, 50, 54, 24)
    flame = _path((50, 34), (58, 46), (54, 48), (60, 60), (50, 70), (40, 60),
                  (46, 48), (42, 46), (50, 34))
    p.drawPath(flame)
    _circ(p, 50, 62, 3, fill=True)


def _d_petfeeder(p):                 # 宠物喂食器
    _fillr(p, 22, 14, 56, 52, 10)
    _rc(p, 22, 14, 56, 52, 10)
    _line(p, 22, 34, 78, 34)
    _rc(p, 20, 70, 60, 18, 6)
    for x in (32, 40, 48):
        _circ(p, x, 24, 2, fill=True)


def _d_litter(p):                    # 猫砂盆
    _fillr(p, 16, 38, 68, 44, 10)
    _rc(p, 16, 38, 68, 44, 10)
    _line(p, 16, 56, 84, 56)
    _line(p, 26, 38, 22, 20)
    _line(p, 74, 38, 78, 20)
    _circ(p, 50, 48, 4, fill=True)


def _d_device(p):                    # 认不出品类的通用设备（不画成插座）
    _fillr(p, 18, 24, 64, 52, 9)
    _rc(p, 18, 24, 64, 52, 9)
    _circ(p, 50, 50, 9)
    _line(p, 32, 84, 68, 84)


def _d_charger(p):                   # 充电器
    _fillr(p, 28, 28, 44, 44, 9)
    _rc(p, 28, 28, 44, 44, 9)
    _line(p, 40, 16, 40, 28)
    _line(p, 60, 16, 60, 28)
    bolt = _path((52, 34), (42, 48), (50, 48), (44, 62))
    _fillp(p, bolt, 0.22)
    p.drawPath(bolt)
    _line(p, 34, 80, 66, 80)


def _d_door(p):                      # 大门
    _fillr(p, 24, 10, 52, 80, 4)
    _rc(p, 24, 10, 52, 80, 4)
    _rc(p, 32, 18, 36, 64, 2)
    _line(p, 32, 50, 68, 50)
    _circ(p, 60, 58, 3, fill=True)
    _line(p, 14, 90, 86, 90)


def _d_window(p):                    # 窗户
    _fillr(p, 16, 18, 68, 62, 4)
    _rc(p, 16, 18, 68, 62, 4)
    _line(p, 50, 18, 50, 80)
    _line(p, 16, 50, 84, 50)
    _line(p, 12, 86, 88, 86)
    _fillr(p, 22, 24, 22, 20, 2, 0.10)
    _fillr(p, 56, 24, 22, 20, 2, 0.10)


def _d_thermo(p):                    # 温湿度计（方屏）
    _fillr(p, 26, 12, 48, 76, 11)
    _rc(p, 26, 12, 48, 76, 11)
    _rc(p, 33, 22, 34, 30, 4)
    _fillr(p, 36, 25, 28, 24, 2, 0.12)
    _line(p, 42, 36, 42, 44)
    _circ(p, 42, 34, 2.2, fill=True)
    _line(p, 52, 34, 60, 34)
    _line(p, 52, 41, 60, 41)
    _circ(p, 42, 64, 2.4, fill=True)
    _circ(p, 52, 64, 2.4, fill=True)
    _circ(p, 62, 64, 2.4, fill=True)
    _circ(p, 50, 76, 2.6)


def _d_mosquito(p):                  # 电蚊香
    _fillr(p, 26, 24, 48, 32, 8)
    _rc(p, 26, 24, 48, 32, 8)
    for y in (32, 38, 44):
        _line(p, 34, y, 46, y)
    _fillr(p, 58, 36, 8, 8, 2, 0.22)
    _fillr(p, 34, 60, 32, 26, 7)
    _rc(p, 34, 60, 32, 26, 7)
    _line(p, 38, 74, 62, 74)
    _arc(p, 60, 14, 14, 12, 80, 190)
    _arc(p, 68, 24, 12, 10, 80, 190)


# ---- 补画原先回退到 qtawesome 的 9 个图标（去掉 qtawesome 依赖后仍要能画） ----
def _i_auto_mode(p):                 # 自动模式：环形箭头
    _arc(p, 24, 24, 52, 52, 60, 250)
    _poly(p, 72, 18, 80, 30, 66, 32)
    _arc(p, 34, 34, 32, 32, 240, 240)
    _poly(p, 28, 82, 20, 70, 34, 68)


def _i_battery(p):                   # 电池
    _rc(p, 16, 32, 62, 36, 8)
    _rc(p, 80, 42, 8, 16, 3)
    for x in (26, 40, 54):
        _line(p, x, 42, x, 58)


def _i_bulb(p):                      # 灯泡（亮）
    _circ(p, 50, 40, 20)
    _line(p, 42, 62, 42, 70)
    _line(p, 58, 62, 58, 70)
    _line(p, 42, 76, 58, 76)
    import math
    for i in range(4):
        a = math.radians(-90 + i * 45 - 45)
        _line(p, 50 + 28 * math.cos(a), 40 + 28 * math.sin(a),
              50 + 36 * math.cos(a), 40 + 36 * math.sin(a))


def _i_drop(p):                      # 水滴 + 百分比
    path = QPainterPath()
    path.moveTo(QPointF(50, 14))
    path.cubicTo(QPointF(50, 14), QPointF(76, 44), QPointF(76, 60))
    path.arcTo(QRectF(24, 44, 52, 52), 0, -180)
    path.cubicTo(QPointF(24, 44), QPointF(50, 14), QPointF(50, 14))
    path.closeSubpath()
    p.drawPath(path)
    _circ(p, 42, 56, 4)
    _circ(p, 58, 68, 4)
    _line(p, 60, 52, 40, 72)


def _i_exit(p):                      # 电源键（退出）
    _arc(p, 20, 22, 60, 60, 40, 280)
    _line(p, 50, 16, 50, 48)


def _i_snow(p):                      # 雪花
    import math
    for i in range(3):
        a = math.radians(i * 60)
        _line(p, 50 - 32 * math.cos(a), 50 - 32 * math.sin(a),
              50 + 32 * math.cos(a), 50 + 32 * math.sin(a))
    for i in range(6):
        a = math.radians(i * 60)
        tipx, tipy = 50 + 32 * math.cos(a), 50 + 32 * math.sin(a)
        for d in (24, -24):
            b = a + math.radians(d)
            _line(p, tipx, tipy, tipx - 11 * math.cos(b), tipy - 11 * math.sin(b))


def _i_sun_heat(p):                  # 制热太阳
    _circ(p, 50, 50, 16)
    import math
    for i in range(8):
        a = math.radians(i * 45)
        _line(p, 50 + 25 * math.cos(a), 50 + 25 * math.sin(a),
              50 + 35 * math.cos(a), 50 + 35 * math.sin(a))


def _i_tray(p):                      # 托盘：下箭头入槽
    _line(p, 50, 18, 50, 56)
    _poly(p, 36, 44, 50, 58, 64, 44)
    _poly(p, 20, 62, 20, 80, 80, 80, 80, 62)


def _i_wind(p):                      # 风
    _line(p, 16, 36, 62, 36)
    _arc(p, 52, 22, 28, 28, 90, -200)
    _line(p, 16, 54, 72, 54)
    _arc(p, 62, 40, 28, 28, 90, -200)
    _line(p, 24, 72, 52, 72)
    _arc(p, 44, 60, 24, 24, 90, -200)


_NAME_MAP = {
    "home": _home, "automation": _automation, "user": _user,
    "back": _back, "chevron": _chevron, "down": _down, "close": _close,
    "more": _more, "plus": _plus, "minus": _minus, "search": _search,
    "bell": _bell, "star": lambda p: _star(p, True), "star_off": _star_off,
    "edit": _edit, "check": _check, "cog": _cog, "info": _info,
    "shield": _shield, "wifi": _wifi, "refresh": _refresh, "update": _refresh,
    "power": _power, "timer": _timer, "calendar": _calendar, "leaf": _leaf,
    "eye": _eye, "lock": _lock, "lock_dev": _lock, "wallet": _wallet,
    "cart": _cart, "people": _people, "room": _room, "history": _history,
    "alert": _alert, "logout": _logout, "share": _share, "delete": _delete,
    "qrcode": _qrcode, "chart": _chart, "chart_bar": _chart, "map": _map,
    "arrow_right": _arrow_right, "help": _help, "sun": _sun, "moon": _moon,
    "microphone": _mic, "speaker": _speaker, "gift": _gift,
    "sensor": _thermometer, "temp": _thermometer, "humidity": _droplet,
    "water": _droplet, "pm25": _molecule,
    "light": _light, "light_on": _light_on,
    "humidifier": _humidifier, "fan": _fan, "ac": _ac, "vacuum": _vacuum,
    "purifier": _purifier, "curtain": _curtain, "plug": _plug,
    "kettle": _kettle, "tv": _tv, "cam": _cam,
    "scene_home": _scene_home, "scene_out": _scene_out,
    "scene_sleep": _scene_sleep, "scene_wake": _scene_wake,
    "scene_movie": _scene_movie, "scene_read": _scene_read,
    "scene_party": _scene_party, "scene_bath": _scene_bath,
    "check_circle": _check_circle,
    "play": _i_play, "pause": _i_pause,
    "skip_next": _i_skip_next, "skip_prev": _i_skip_prev,
    # ---- 设备图标 ----
    "dev_lamp": _d_lamp, "dev_ceiling": _d_ceiling, "dev_downlight": _d_downlight,
    "dev_strip": _d_strip, "dev_ac": _d_ac, "dev_fan": _d_fan,
    "dev_purifier": _d_purifier, "dev_humidifier": _d_humidifier,
    "dev_vacuum": _d_vacuum, "dev_speaker": _d_speaker,
    "dev_speaker_touch": _d_speaker_touch, "dev_lock": _d_lock,
    "dev_presence": _d_presence, "dev_gateway": _d_gateway, "dev_tv": _d_tv,
    "dev_monitor": _d_monitor, "dev_printer": _d_printer, "dev_scale": _d_scale,
    "dev_aroma": _d_aroma, "dev_switch": _d_switch, "dev_plug": _d_plug,
    "dev_charger": _d_charger, "dev_door": _d_door, "dev_window": _d_window,
    "dev_thermo": _d_thermo, "dev_mosquito": _d_mosquito,
    "dev_washer": _d_washer, "dev_router": _d_router,
    "dev_cooker": _d_cooker, "dev_amp": _d_amp,
    "dev_dryer": _d_dryer, "dev_dishwasher": _d_dishwasher, "dev_fridge": _d_fridge,
    "dev_waterpurifier": _d_waterpurifier, "dev_waterheater": _d_waterheater,
    "dev_hood": _d_hood, "dev_microwave": _d_microwave, "dev_oven": _d_oven,
    "dev_airfryer": _d_airfryer, "dev_induction": _d_induction, "dev_juicer": _d_juicer,
    "dev_dehumidifier": _d_dehumidifier, "dev_heater": _d_heater,
    "dev_freshair": _d_freshair, "dev_projector": _d_projector,
    "dev_doorbell": _d_doorbell, "dev_smoke": _d_smoke, "dev_gas": _d_gas,
    "dev_petfeeder": _d_petfeeder, "dev_litter": _d_litter, "dev_device": _d_device,
    # ---- 原 qtawesome 回退项 ----
    "auto_mode": _i_auto_mode, "battery": _i_battery, "bulb": _i_bulb,
    "drop": _i_drop, "exit": _i_exit, "snow": _i_snow,
    "sun_heat": _i_sun_heat, "tray": _i_tray, "wind": _i_wind,
}

# 设备图标线宽更细（8.5% → 5.0%），细节才看得清
_STROKE_W = {k: 0.050 for k in _NAME_MAP if k.startswith("dev_")}

_ICONS = _NAME_MAP


# ---------------------------------------------------------------- 名称路由
# 顺序有意义：靠前的规则更具体（"门锁" 必须在 "门" 之前，"灯带" 在 "灯" 之前）
_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("门锁", "智能锁"), "dev_lock"),
    (("门磁",), "dev_door"),
    (("大门", "房门", "入户"), "dev_door"),
    (("窗户", "窗"), "dev_window"),
    (("窗帘",), "curtain"),
    (("摄像头", "相机", "监控"), "cam"),
    (("灯带", "条形灯", "灯条"), "dev_strip"),
    (("台灯", "床头灯", "夜灯", "落地灯", "阅读灯"), "dev_lamp"),
    (("顶灯", "吸顶"), "dev_ceiling"),
    (("筒灯", "射灯", "轨道灯"), "dev_downlight"),
    (("灯",), "dev_lamp"),
    (("空调", "制冷", "暖风"), "dev_ac"),
    (("循环扇", "风扇", "电扇", "风扇灯"), "dev_fan"),
    (("净化",), "dev_purifier"),
    (("加湿",), "dev_humidifier"),
    (("扫地", "扫拖", "吸尘"), "dev_vacuum"),
    (("触屏音箱", "触屏"), "dev_speaker_touch"),
    (("音箱", "小爱", "sound", "play"), "dev_speaker"),
    (("人体", "存在"), "dev_presence"),
    (("温湿度", "温度计", "湿度计"), "dev_thermo"),
    (("传感器", "感应"), "dev_presence"),
    (("网关",), "dev_gateway"),
    (("电视", "投影"), "dev_tv"),
    (("电脑", "显示器", "笔记本"), "dev_monitor"),
    (("打印机",), "dev_printer"),
    (("体脂", "体重秤", "秤"), "dev_scale"),
    (("香氛", "香薰"), "dev_aroma"),
    (("蚊",), "dev_mosquito"),
    (("充电器", "充电", "电源适配"), "dev_charger"),
    (("洗衣机", "洗烘一体", "洗烘"), "dev_washer"),
    (("干衣机", "烘干机"), "dev_dryer"),
    (("洗碗机",), "dev_dishwasher"),
    (("冰箱",), "dev_fridge"),
    (("净水", "饮水机", "净饮"), "dev_waterpurifier"),
    (("热水器",), "dev_waterheater"),
    (("油烟机", "烟机", "抽油烟"), "dev_hood"),
    (("微波炉",), "dev_microwave"),
    (("烤箱", "蒸烤箱"), "dev_oven"),
    (("空气炸锅", "炸锅"), "dev_airfryer"),
    (("电磁炉", "电陶炉", "灶"), "dev_induction"),
    (("破壁机", "豆浆机", "榨汁机", "料理机"), "dev_juicer"),
    (("除湿机",), "dev_dehumidifier"),
    (("取暖器", "电暖器", "暖风机", "小太阳"), "dev_heater"),
    (("新风机", "新风"), "dev_freshair"),
    (("投影",), "dev_projector"),
    (("门铃",), "dev_doorbell"),
    (("烟雾", "烟感"), "dev_smoke"),
    (("燃气", "煤气"), "dev_gas"),
    (("喂食器", "宠物"), "dev_petfeeder"),
    (("猫砂",), "dev_litter"),
    (("路由器", "路由", "wifi", "无线 ap", "ap 面板"), "dev_router"),
    (("电饭煲", "饭煲", "电饭锅", "电压力锅", "压力锅"), "dev_cooker"),
    (("放大器", "功放", "音响", "功放机", "音箱功放"), "dev_amp"),
    (("开关", "面板"), "dev_switch"),
    (("水壶", "电热壶"), "kettle"),
    (("供电", "插排", "插座", "排插"), "dev_plug"),
)

# 名称没命中时按设备类型兜底
_KIND_ICON = {
    "light": "dev_lamp", "ac": "dev_ac", "fan": "dev_fan",
    "purifier": "dev_purifier", "humidifier": "dev_humidifier",
    "vacuum": "dev_vacuum", "sensor": "dev_thermo", "lock": "dev_lock",
    "speaker": "dev_speaker", "plug": "dev_plug", "curtain": "curtain",
    "cam": "cam", "kettle": "kettle",
}


# 名称没命中时按型号兜底：米家把洗衣机、路由器、电饭煲、功放这类设备一律
# 归成 plug（能开关、能进规格页），只看 kind 都会画成插座。型号里的品类段
# 比 name 可靠——name 是用户随手起的，可以叫「电脑」「老家1F」。
# 顺序有意义：具体词必须在宽泛词前面（waterheater 要在 heater 之前，
# microwave 要在 oven 之前，airfryer 要在 fryer 之前）。
_MODEL_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("dishwasher", "dish-washer"), "dev_dishwasher"),
    (("washer", "wash-machine", "washing"), "dev_washer"),
    (("dryer", "dry-machine"), "dev_dryer"),
    (("fridge", "refrigerator"), "dev_fridge"),
    (("waterpurif", "water-purif", "waterfilter"), "dev_waterpurifier"),
    (("waterheater", "water-heater", "waterboiler"), "dev_waterheater"),
    (("rangehood", "range-hood"), "dev_hood"),
    (("microwave",), "dev_microwave"),
    (("airfryer", "air-fryer"), "dev_airfryer"),
    (("oven",), "dev_oven"),
    (("induction", "cooktop", "cook-top"), "dev_induction"),
    (("juicer", "blender", "soymilk"), "dev_juicer"),
    (("dehumidifier", "dehumid"), "dev_dehumidifier"),
    (("freshair", "fresh-air", "ventilator"), "dev_freshair"),
    (("heater", "warmer"), "dev_heater"),
    (("projector",), "dev_projector"),
    (("doorbell",), "dev_doorbell"),
    (("smoke", "smokesensor"), "dev_smoke"),
    (("gassensor", "gas-sensor", "gasdetector", "gas-leak", "gasmeter"), "dev_gas"),
    (("petfeeder", "pet-feeder", "feeder"), "dev_petfeeder"),
    (("litter", "catbox", "cat-box"), "dev_litter"),
    (("hood",), "dev_hood"),
    (("router", "miwifi"), "dev_router"),
    (("cooker", "ricecooker", "rice-cooker", "pressure-cooker"), "dev_cooker"),
    (("amplifier", "amp.", "av-receiver"), "dev_amp"),
)

# plug 兜底时再分一层：同是 plug，墙壁开关不该画成插座，认不出的也不该画插座
_SWITCH_MODEL_WORDS = ("switch", "ctrl", "button", "panel")
_PLUG_MODEL_WORDS = ("plug", "outlet", "socket", "strip", "power", "meter")


def device_key(name: str, kind: str, model: str = "") -> str:
    """设备图标键：型号 → 名称 → 类型，依次兜底。

    只按 kind 兜底会把洗衣机、路由器、电饭煲、功放全画成插座：它们在米家
    云端都是 plug 类型。型号里的品类段能认出来，所以先看型号——name 是用户
    随手起的，可以叫「电脑」「老家1F」，靠它判断品类会把异地路由器认成别的家。

    plug 的兜底再分一层：型号里带 switch/ctrl 的是墙壁开关，带 plug/socket 的
    才是插座，其余认不出的给通用设备图标——任何设备都不该只因"认不出"就被
    画成插座。
    """
    ml = (model or "").lower()
    for words, key in _MODEL_RULES:
        if any(w in ml for w in words):
            return key
    low = (name or "").lower()
    for words, key in _RULES:
        if any(w in low for w in words):
            return key
    if kind == "plug":
        if any(w in ml for w in _SWITCH_MODEL_WORDS):
            return "dev_switch"
        if any(w in ml for w in _PLUG_MODEL_WORDS):
            return "dev_plug"
        return "dev_device"
    return _KIND_ICON.get(kind, "dev_device")


def available() -> set[str]:
    return set(_NAME_MAP)


# 图标键 → 中文品类名。副标题用：「客厅 · 洗衣机」而不是「客厅 · 插座」。
# 米家把洗衣机、电饭煲、路由器、功放一律标成 plug，官方类型段给不出品类，
# 只能靠型号和名称认——和图标走同一套规则，保证图标和文字不会互相矛盾。
_ICON_LABEL: dict[str, str] = {
    "dev_washer": "洗衣机", "dev_dryer": "干衣机", "dev_dishwasher": "洗碗机",
    "dev_fridge": "冰箱", "dev_waterpurifier": "净水器",
    "dev_waterheater": "热水器", "dev_hood": "油烟机",
    "dev_microwave": "微波炉", "dev_oven": "烤箱",
    "dev_airfryer": "空气炸锅", "dev_induction": "电磁炉",
    "dev_juicer": "破壁机", "dev_dehumidifier": "除湿机",
    "dev_heater": "取暖器", "dev_freshair": "新风机",
    "dev_projector": "投影仪", "dev_doorbell": "门铃",
    "dev_smoke": "烟雾报警器", "dev_gas": "燃气报警器",
    "dev_petfeeder": "喂食器", "dev_litter": "猫砂盆",
    "dev_router": "路由器", "dev_cooker": "电饭煲", "dev_amp": "功放",
    "dev_switch": "开关", "dev_plug": "插座", "dev_charger": "充电器",
    "dev_device": "设备",
}


def device_label(name: str, kind: str, model: str = "") -> str:
    """设备品类中文名；认不出品类时返回空串（调用方自己决定怎么兜底）。"""
    key = device_key(name, kind, model)
    return _ICON_LABEL.get(key, "")
