# -*- coding: utf-8 -*-
"""我的页面"""

from __future__ import annotations

import threading

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QVBoxLayout, QWidget)

from .. import __version__
from .. import icons
from .. import theme
from ..core.store import store
from ..theme import C, bold, font, medium, with_alpha
from ..anim import PressAnimMixin
from ..widgets.basic import (Card, HorizontalScroll, IconButton, MiSwitch,
                             PressButton, ScrollPage, toast)
from ..widgets.misc import appear
from ..widgets.picker import WheelPicker
from .base import Page


# 耗材名称 → 图标（没有对应图标的统一用叶子）
_CONSUMABLE_ICON = {
    "滤芯": "leaf", "滤芯寿命": "leaf", "主刷": "vacuum", "滚刷": "vacuum",
    "尘袋": "vacuum", "清洁液": "water", "电池": "battery",
}


class _Meter(QWidget):
    """耗材/电量指示：图标 + 进度条 + 右侧百分比数字"""

    def __init__(self, icon_name: str, pct: int, label: str = "", parent=None):
        super().__init__(parent)
        self._icon_name = icon_name
        self._icon = icons.pixmap(icon_name, C.TEXT_3, 16)
        self._pct = max(0, min(100, int(pct)))
        color = C.RED if self._pct < 20 else (C.ORANGE if self._pct < 50
                                             else C.ACCENT)
        self._color = QColor(color)
        self.setFixedSize(92, 20)
        self.setToolTip(f"{label} {self._pct}%")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawPixmap(0, 2, self._icon)
        track = QRectF(20, 8, self.width() - 54, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E7EAF0"))
        p.drawRoundedRect(track, 2, 2)
        if self._pct > 0:
            fill = QRectF(track.x(), track.y(),
                          max(2.0, track.width() * self._pct / 100.0), track.height())
            p.setBrush(self._color)
            p.drawRoundedRect(fill, 2, 2)
        # 数字用耗材同色，低于 20% 时和红条一起变红，扫一眼就知道哪项告急
        p.setPen(self._color)
        p.setFont(font(11))
        p.drawText(QRectF(self.width() - 32, 0, 32, self.height()),
                   Qt.AlignRight | Qt.AlignVCenter, f"{self._pct}%")


class ProfileHeader(QWidget, PressAnimMixin):
    clicked = Signal()
    AVATAR_SIZE = 76.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.99)
        self.setFixedHeight(164)
        self.setCursor(Qt.PointingHandCursor)
        self.nickname = "米家用户"
        self.subtitle = "管理账号、会员权益等"
        self.summary = ""
        self._avatar = QPixmap()
        self._avatar_path: str | None = None

    def set_summary(self, families: int, devices: int):
        self.summary = f"{families} 个家庭 · {devices} 台智能设备"
        self.update()

    def set_identity(self, nickname: str, subtitle: str):
        self.nickname = nickname
        self.subtitle = subtitle
        self.update()

    def set_avatar(self, path: str):
        """设置自定义头像图片；空则回到默认人像图标

        _refresh_profile 每次设备更新都会被触发，头像解码 ~12ms，
        同一路径只读盘一次。

        头像只在这里画 76px，但云端给的原图是 2295x2295（解码后 20MB）。
        以前保留原尺寸 QPixmap 再在 paintEvent 里逐帧 scaled，等于常驻 20MB
        外加每帧一次平滑缩放 —— 加载时就缩到目标尺寸。
        """
        path = path or ""
        if path == self._avatar_path:
            return
        self._avatar_path = path
        if not path:
            self._avatar = QPixmap()
            self.update()
            return
        src = QPixmap(path)
        if src.isNull():
            self._avatar = QPixmap()
        else:
            # 2x 供高分屏，最大 76*2=152
            side = int(self.AVATAR_SIZE * 2)
            self._avatar = src.scaled(side, side, Qt.KeepAspectRatioByExpanding,
                                      Qt.SmoothTransformation)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())

        # 背景渐变
        path = QPainterPath()
        path.addRoundedRect(r, 26, 26)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0.0, QColor("#4E93FF"))
        g.setColorAt(0.55, QColor("#2E63E0"))
        g.setColorAt(1.0, QColor("#2447B8"))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(path)

        # 装饰圆
        p.setBrush(with_alpha("#FFFFFF", 0.10))
        p.drawEllipse(QPointF(r.width() * 0.88, 10), 120, 120)
        p.setBrush(with_alpha("#FFFFFF", 0.07))
        p.drawEllipse(QPointF(r.width() * 0.10, r.height() + 26), 120, 120)

        # 头像（右侧，对齐手机端）
        size = self.AVATAR_SIZE
        avatar = QRectF(r.width() - size - 30, 30, size, size)
        p.setBrush(with_alpha("#FFFFFF", 0.20))
        p.drawEllipse(avatar)
        if not self._avatar.isNull():
            clip = QPainterPath()
            clip.addEllipse(avatar)
            p.save()
            p.setClipPath(clip)
            # set_avatar 已缩到 2x，这里直接画；尺寸对不上才缩放
            scaled = self._avatar
            if scaled.width() != int(size):
                scaled = scaled.scaled(int(size), int(size),
                                       Qt.KeepAspectRatioByExpanding,
                                       Qt.SmoothTransformation)
            p.drawPixmap(int(avatar.x()), int(avatar.y()), scaled)
            p.restore()
        else:
            p.drawPixmap(int(avatar.x() + 20), int(avatar.y() + 20),
                         icons.pixmap("user", "#FFFFFF", 36))

        # 昵称 / 副标题（左侧）
        text_w = r.width() - size - 90
        p.setPen(QColor("#FFFFFF"))
        p.setFont(bold(22))
        p.drawText(QRectF(30, 34, text_w, 32), Qt.AlignVCenter, self.nickname)
        p.setFont(font(12.5))
        p.setPen(with_alpha("#FFFFFF", 0.82))
        p.drawText(QRectF(30, 68, text_w, 22), Qt.AlignVCenter, self.subtitle)

        # 家庭/设备胶囊
        if self.summary:
            p.setFont(font(12))
            tw = p.fontMetrics().horizontalAdvance(self.summary)
            pill = QRectF(30, r.height() - 56, tw + 32, 32)
            p.setBrush(with_alpha("#FFFFFF", 0.18))
            p.drawRoundedRect(pill, 16, 16)
            p.setPen(with_alpha("#FFFFFF", 0.94))
            p.drawText(pill, Qt.AlignCenter, self.summary)

    def mousePressEvent(self, event):
        self.press_mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def leaveEvent(self, event):
        self.press_leaveEvent(event)


class MemberRow(QWidget, PressAnimMixin):
    """家庭卡片右侧的成员头像组：3 个头像 + 一个「+」"""

    clicked = Signal()

    AVATAR = 40
    STEP = 30            # 相邻头像重叠 10px

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_press_anim(0.96)
        self.setCursor(Qt.PointingHandCursor)
        self.members: list[dict] = []
        self._pixmaps: list[QPixmap] = []
        self._cache: dict[str, QPixmap] = {}
        self.setFixedHeight(self.AVATAR + 4)

    def set_members(self, members: list[dict]):
        self.members = list(members)[:3]
        # 头像解码很贵（每张 20ms），而 _refresh_profile 每次设备更新都会被叫一次，
        # 按路径缓存住，只有换了头像才重新读盘。
        # 云端原图 2295x2295（解码 20MB），这里只画 40px，加载时就缩到 2x。
        self._pixmaps = []
        side = int(self.AVATAR * 2)
        for m in self.members:
            path = m.get("avatar_path") or ""
            pm = self._cache.get(path) if path else None
            if pm is None:
                src = QPixmap(path) if path else QPixmap()
                pm = src if src.isNull() else src.scaled(
                    side, side, Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation)
                if path:
                    self._cache[path] = pm
            self._pixmaps.append(pm)
        self.setFixedWidth(self.sizeHint().width())
        self.update()

    def sizeHint(self):
        n = len(self.members) or 3
        return QSize(self.STEP * n + (self.AVATAR - self.STEP) + 4, self.AVATAR + 4)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = len(self.members) or 3
        palette = ["#F2A25C", "#7EB6F0", "#B49CF0"]
        for i in range(n):
            x = i * self.STEP
            box = QRectF(x, 2, self.AVATAR, self.AVATAR)
            pm = self._pixmaps[i] if i < len(self._pixmaps) else QPixmap()
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.setBrush(QColor(palette[i % len(palette)]))
            p.drawEllipse(box)
            if not pm.isNull():
                clip = QPainterPath()
                clip.addEllipse(box)
                p.save()
                p.setClipPath(clip)
                # set_members 已缩到 2x，尺寸对不上才缩放
                scaled = pm
                if scaled.width() != int(self.AVATAR):
                    scaled = pm.scaled(int(self.AVATAR), int(self.AVATAR),
                                       Qt.KeepAspectRatioByExpanding,
                                       Qt.SmoothTransformation)
                p.drawPixmap(int(box.x()), int(box.y()), scaled)
                p.restore()
            else:
                p.setPen(QColor("#FFFFFF"))
                p.setFont(bold(15))
                name = (self.members[i].get("name") or "家")[:1] if i < len(self.members) else "家"
                p.drawText(box, Qt.AlignCenter, name)

    def mouseReleaseEvent(self, event):
        self.press_mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()



class ProfilePage(Page):
    _place_ready = Signal(object)      # 后台线程 → UI 线程（QTimer.singleShot 在无事件循环的线程里不触发）
    def paintEvent(self, event):
        pass          # 透明：让窗口的天空渐变透出来

    def __init__(self, win):
        super().__init__(win)
        self._row_values: dict[str, QLabel] = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QWidget()
        head.setFixedHeight(58)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(theme.PAGE_MARGIN, 12, theme.PAGE_MARGIN - 8, 6)
        t = QLabel("我的")
        t.setFont(bold(24))
        t.setStyleSheet("color:#FFFFFF")
        hl.addWidget(t)
        hl.addStretch()
        root.addWidget(head)

        self.scroll = ScrollPage(self)
        self.scroll.body.setSpacing(16)
        root.addWidget(self.scroll, 1)

        self.header = ProfileHeader()
        self.header.clicked.connect(self._header_clicked)
        self.scroll.body.addWidget(self.header)

        # 家庭卡片：名称 / N 个成员 + 右侧成员头像组
        self.home_card = self._home_card()
        self.scroll.body.addWidget(self.home_card)

        self.scroll.body.addWidget(self._group("", [
            ("leaf", "设备耗材", "", self._consumables),
            ("sun", "天气位置", "", self._weather_place),
        ]))

        self.scroll.body.addWidget(self._group("账号与云端", [
            ("wifi", "小米账号登录", "", lambda: self._cloud_sheet("qr")),
            ("refresh", "设备同步", "", lambda: self._sync_now()),
        ]))

        self.scroll.body.addWidget(self._autostart_card())

        self.scroll.body.addWidget(self._group("通用设置", [
            ("bell", "消息通知", "", lambda: self.win.push_page(
                __import__("app.pages.messages", fromlist=["MessagesPage"]).MessagesPage(self.win))),
            ("exit", "关闭窗口时", "", self._close_action_sheet),
            ("shield", "隐私与数据", "", self._privacy_sheet),
            ("share", "Agent 接入", "可控制", self._agent_sheet),
            ("download", "问题反馈文件", "", self._export_diagnostics),
            ("info", "关于米家", f"v{__version__}", lambda: self._about()),
            ("logout", "退出登录", "", self._logout),
        ]))
        self._refresh_close_rows()
        self._refresh_agent_row()

        foot = QLabel(f"米家桌面版 v{__version__} · 仿手机端界面设计")
        foot.setFont(font(11))
        foot.setStyleSheet("color:rgba(255,255,255,150)")
        foot.setAlignment(Qt.AlignCenter)
        self.scroll.body.addWidget(foot)

        # 出场动效
        appear(self.header, duration=420, dy=18)

        # 数据变化时刷新真实状态。device_updated 在一次同步里会连发几十次
        # （54 台设备逐台发），每次都全量重算会让主线程一卡一卡的，统一走防抖
        st = self.store
        st.devices_changed.connect(self._schedule_refresh)
        st.device_updated.connect(lambda _id: self._schedule_refresh())
        st.scenes_changed.connect(self._schedule_refresh)
        bridge = getattr(self.win, "bridge", None)
        if bridge is not None:
            bridge.sync_done.connect(lambda _n: self._schedule_refresh())
            bridge.logged_out.connect(self._schedule_refresh)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(180)
        self._refresh_timer.timeout.connect(self._refresh_profile)
        self._refresh_profile()
        st.env_changed.connect(self._refresh_agent_row)

    def _schedule_refresh(self):
        """把一串 device_updated 合并成一次刷新（页面不可见时只记脏，等 showEvent）"""
        self._dirty = True
        if not self.isVisible():
            return
        self._refresh_timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        # 后台同步期间不可见，只累了个脏标记，切回来时补一次
        if getattr(self, "_dirty", False):
            self._dirty = False
            self._refresh_profile()

    # ------------------------------------------------------------ 真实状态刷新
    def _refresh_profile(self):
        st = self.store
        devices = list(st.devices.values())
        bridge = getattr(self.win, "bridge", None)
        online = sum(1 for d in devices if d.online)
        homes = len(getattr(bridge, "home_info", {}) or {}) or (1 if devices else 0)
        rooms = len(getattr(bridge, "room_names", []) or []) or \
            len({d.room for d in devices})
        self.header.set_summary(homes, len(devices))
        members = list(getattr(bridge, "members", []) or [])
        if members:
            home_name = next(iter((getattr(bridge, "home_info", {}) or {}).values()),
                             "我的家")
            self._home_name.setText(home_name)
            self._home_count.setText(f"{len(members)} 个成员")
            self._member_row.set_members(members)
        else:
            self._home_count.setText("暂无成员")

        logged = bool(bridge and bridge.logged_in)
        if logged:
            # 副标题只说真实可点的事：点头部 = 改昵称/头像，长按无隐藏入口
            self.header.set_identity(st.nickname or "米家用户",
                                     f"已连接小米云 · {online} 台在线")
        else:
            self.header.set_identity(st.nickname or "未登录",
                                     "点击头像登录小米账号")
        self.header.set_avatar(st.avatar_path)
        self._set_row_value("小米账号登录",
                            f"已连接 · {online} 台在线" if logged else "未连接")
        self._set_row_value("设备同步",
                            f"每 15 秒 · {bridge.last_sync_time}" if logged and bridge.last_sync_time
                            else "每 15 秒" if logged else "未连接")
        self._set_row_value("家庭管理", f"{homes} 个家庭" if logged else f"{homes} 个家庭")
        self._set_row_value("房间管理", f"{rooms} 个房间")
        self._set_row_value("隐私与数据", "仅存本机")
        self._set_row_value("退出登录", "已连接小米云" if logged else "")
        # 耗材入口右侧的状态字，跟手机端一样只报「不足 (N)」；电池也算一项
        low = 0
        for d in devices:
            for key, val in d.props.items():
                if not isinstance(val, (int, float)):
                    continue
                if key.startswith("consumable:") and val < 20:
                    low += 1
            batt = d.props.get("battery")
            if isinstance(batt, (int, float)) and batt < 20:
                low += 1
        self._set_row_value("设备耗材", f"不足 ({low})" if low else "充足")
        self._set_row_value("天气位置", self.store.weather_place or "未设置")
        # 「消息通知」原来写死「已开启」，但桌面端没有系统通知开关，
        # 能反映的只有本机消息条数——写死一个"已开启"等于替它承诺了一个不存在的能力。
        unread_n = self.store.unread_count()
        self._set_row_value("消息通知", f"{unread_n} 条未读" if unread_n else "无新消息")

    def _home_card(self) -> QWidget:
        """家庭卡片：左「家庭名 / N 个成员」，右成员头像组"""
        card = Card(radius=20, padding=6)
        row = QWidget()
        row.setCursor(Qt.PointingHandCursor)
        rl = QHBoxLayout(row)
        rl.setContentsMargins(16, 12, 16, 12)
        rl.setSpacing(12)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        self._home_name = QLabel("我的家")
        self._home_name.setFont(bold(15))
        self._home_name.setStyleSheet(f"color:{C.TEXT}")
        self._home_count = QLabel("暂无成员")
        self._home_count.setFont(font(11.5))
        self._home_count.setStyleSheet(f"color:{C.TEXT_3}")
        col.addWidget(self._home_name)
        col.addWidget(self._home_count)
        rl.addLayout(col)
        rl.addStretch()

        self._member_row = MemberRow()
        self._member_row.clicked.connect(self._home_info)
        rl.addWidget(self._member_row)

        plus = QLabel()
        plus.setPixmap(icons.pixmap("plus", C.TEXT_3, 18))
        rl.addWidget(plus)

        row.mousePressEvent = lambda e: self._home_info()
        card.body.addWidget(row)
        return card

    def _refit_sheet(self):
        """让当前底部面板按内容重新量高（级联选择逐层加行时需要）"""
        from ..widgets.basic import BottomSheet
        win = self.win
        if not hasattr(win, "findChildren"):
            return
        for s in win.findChildren(BottomSheet):
            if s.isVisible():
                s.refit()
                return

    def _weather_place(self):
        """选省 / 市 / 区 / 街道 定位室外天气。

        闹钟那样的多列滚轮：左边省、中间市、右边区，最后一列是街道。
        滚到哪一级就出下一列，选到市即可保存（天气按经纬度取，
        街道只影响定位精度，但用户要按地址来选）。
        """
        from ..core import weather as wx

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(10)

        tip = QLabel("选择所在地区，首页右上角就会显示该地区的实时天气。")
        tip.setFont(font(11.5))
        tip.setStyleSheet(f"color:{C.TEXT_3}")
        tip.setWordWrap(True)
        lay.addWidget(tip)

        picker = WheelPicker([("省", []), ("市", []), ("区", []), ("街道", [])])
        lay.addWidget(picker)

        crumb = QLabel(self.store.weather_place or "未选择")
        crumb.setFont(medium(13))
        crumb.setStyleSheet(f"color:{C.ACCENT}")
        crumb.setWordWrap(True)
        lay.addWidget(crumb)

        status = QLabel("")
        status.setFont(font(11.5))
        status.setStyleSheet(f"color:{C.TEXT_3}")
        status.setWordWrap(True)
        lay.addWidget(status)

        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        clear_btn = PressButton("清除", bg="#EFF1F5", fg=C.TEXT_2, height=44,
                                radius=14, outline=True)
        clear_btn._bg = "#E3E7EE"
        save_btn = PressButton("保存", bg=C.ACCENT, fg="#FFFFFF", height=44, radius=14)
        rl.addWidget(clear_btn, 1)
        rl.addWidget(save_btn, 2)
        lay.addWidget(row)

        # 省 → 市 → 区 → 街道 的原始树，索引与滚轮列一一对应
        tree: list[list] = [wx.regions(), [], [], []]

        def refresh_crumb():
            picked = [v for v in picker.value() if v]
            crumb.setText(" / ".join(picked) if picked else "未选择")
            status.setText("")

        def sync_from(index: int, name: str):
            """第 index 列选中 name 后，重排后面的列（一直级联到街道）"""
            if index + 1 >= 4:
                refresh_crumb()
                return
            children = []
            for n, ch in tree[index]:
                if n == name:
                    children = ch
                    break
            tree[index + 1] = children
            names = [n for n, _ in children]
            picker.set_column(index + 1, names)
            picker.show_column(index + 1, bool(names))
            if names:
                # 继续往下填，四列一打开就是满的
                sync_from(index + 1, names[0])
                return
            for deeper in range(index + 2, 4):
                tree[deeper] = []
                picker.set_column(deeper, [])
                picker.show_column(deeper, False)
            refresh_crumb()

        for i in range(4):
            picker.column(i).changed.connect(
                lambda name, i=i: sync_from(i, name))
        picker.set_column(0, [n for n, _ in tree[0]])
        picker.show_column(0, True)
        # 一打开就把四列都填满：否则用户只看到「省」一列，以为没有市/区/街道
        sync_from(0, picker.column(0).value())
        refresh_crumb()

        def do_clear():
            self.store.weather_place = ""
            self.store.weather_lat = 0.0
            self.store.weather_lon = 0.0
            self.store.save()
            self._set_row_value("天气位置", "未设置")
            self.win.close_sheet()
            self.win.home_page._update_weather()
            toast(self, "已恢复为室内温度")

        def do_save():
            picked = [v for v in picker.value() if v]
            if not picked:
                status.setText("请先选择地区")
                return
            # 展示名去掉「市辖区」这类空层级，选了街道就显示到街道，不白选
            label = " ".join(p for p in picked if p != "市辖区") or picked[0]
            query = wx.city_for_geocode(picked[0], picked[1] if len(picked) > 1 else "")
            save_btn.setEnabled(False)
            status.setText("正在定位…")

            def work():
                try:
                    hit = wx.geocode(query)
                except Exception:                   # noqa: BLE001
                    hit = None
                self._place_ready.emit((hit, label))

            def done(payload):
                hit, text = payload
                save_btn.setEnabled(True)
                if not hit:
                    status.setText(f"没能定位到「{text}」，换个省份再试")
                    return
                self.store.weather_place = text
                self.store.weather_lat = hit["lat"]
                self.store.weather_lon = hit["lon"]
                self.store.save()
                self._set_row_value("天气位置", text)
                self.win.close_sheet()
                self.win.home_page._wx_at = 0.0     # 立刻重新拉一次
                self.win.home_page._update_weather()
                toast(self, f"天气位置已设为 {text}")

            self._place_ready.connect(done)
            threading.Thread(target=work, daemon=True).start()

        clear_btn.clicked.connect(do_clear)
        save_btn.clicked.connect(do_save)

        self.win.open_sheet(content, "天气位置")

    def _consumables(self):
        """耗材 + 电池：图标 + 进度条，不堆文字

        耗材键是 consumable:<名称>（各品类 slug 不统一，同步时统一扫规格）；
        电量是 battery（PROP_MAP 漏掉的品类由同步按规格兜底补上）。
        """
        rows = []
        for d in self.store.devices.values():
            meters = []
            for key, val in d.props.items():
                if not key.startswith("consumable:") or val in (None, ""):
                    continue
                label = key.split(":", 1)[1]
                meters.append((_CONSUMABLE_ICON.get(label, "leaf"), int(val), label))
            batt = d.props.get("battery")
            if isinstance(batt, (int, float)):
                meters.append(("battery", int(batt), "电池"))
            if meters:
                meters.sort(key=lambda m: m[1])
                rows.append((d, meters))
        if not rows:
            self._rows_sheet("设备耗材", [("暂无耗材提醒", "--")])
            return

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(14)
        for d, meters in rows:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(10)
            head = QLabel()
            head.setPixmap(icons.pixmap(d.icon_name, C.TEXT_2, 18))
            rl.addWidget(head)
            name = QLabel(d.name)
            name.setFont(font(12.5))
            name.setStyleSheet(f"color:{C.TEXT_2};background:transparent")
            rl.addWidget(name, 1)
            for icon_name, pct, label in meters:
                rl.addWidget(_Meter(icon_name, pct, label))
            lay.addWidget(row)
        self.win.open_sheet(content, "设备耗材")

    def _header_clicked(self):
        """已登录点头部 = 账号管理；未登录 = 拉起登录"""
        bridge = getattr(self.win, "bridge", None)
        if bridge is not None and bridge.logged_in:
            self._cloud_connected_sheet(bridge)
        else:
            self._cloud_sheet("qr")

    def _set_row_value(self, label: str, text: str):
        lab = self._row_values.get(label)
        if lab is None:
            return
        try:
            lab.setText(text)
            lab.setVisible(bool(text))
        except RuntimeError:
            pass

    def _rows_sheet(self, title: str, rows, hint: str = ""):
        """通用键值面板：底部弹窗列出若干「标签 → 值」"""
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(10)
        for label, value in rows:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 4, 0, 4)
            k = QLabel(label)
            k.setFont(font(12.5))
            k.setStyleSheet(f"color:{C.TEXT_2}")
            v = QLabel(str(value))
            v.setFont(medium(12.5))
            v.setStyleSheet(f"color:{C.TEXT}")
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            v.setWordWrap(True)
            rl.addWidget(k)
            rl.addStretch()
            rl.addWidget(v, 1)
            lay.addWidget(row)
        if hint:
            note = QLabel(hint)
            note.setFont(font(11.5))
            note.setStyleSheet(f"color:{C.TEXT_3}")
            note.setWordWrap(True)
            lay.addWidget(note)
        self.win.open_sheet(content, title)

    def _edit_identity(self):
        """编辑昵称 / 头像。

        小米云没有对外提供拉取昵称头像的接口（serviceToken 只授权设备域，
        account.xiaomi.com 的 userInfo 只认网页登录态），所以这里让用户自己设，
        存本机。
        """
        from PySide6.QtWidgets import QFileDialog

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)

        tip = QLabel("默认使用小米账号的昵称和头像；在这里改过之后就不再被云端覆盖。")
        tip.setFont(font(11.5))
        tip.setStyleSheet(f"color:{C.TEXT_3}")
        tip.setWordWrap(True)
        lay.addWidget(tip)

        nick = self._text_input("昵称")
        nick.setText(self.store.nickname or "")
        lay.addWidget(nick)

        avatar_row = QWidget()
        ar = QHBoxLayout(avatar_row)
        ar.setContentsMargins(0, 0, 0, 0)
        ar.setSpacing(10)
        picked = {"path": self.store.avatar_path or ""}
        avatar_lab = QLabel("头像")
        avatar_lab.setFont(font(12.5))
        avatar_lab.setStyleSheet(f"color:{C.TEXT_2}")
        avatar_val = QLabel("已选择" if picked["path"] else "小米账号头像")
        avatar_val.setFont(medium(12.5))
        avatar_val.setStyleSheet(f"color:{C.TEXT}")
        pick = PressButton("选择图片", bg="#FFFFFF", fg=C.TEXT, outline=True,
                           height=40)
        ar.addWidget(avatar_lab)
        ar.addStretch()
        ar.addWidget(avatar_val)
        ar.addWidget(pick)
        lay.addWidget(avatar_row)

        def choose():
            path, _ = QFileDialog.getOpenFileName(
                self, "选择头像", "", "图片 (*.png *.jpg *.jpeg *.bmp *.webp)")
            if path:
                picked["path"] = path
                avatar_val.setText("已选择")
                avatar_val.setToolTip(path)

        pick.clicked.connect(choose)

        def apply():
            self.store.nickname = nick.text().strip()
            self.store.avatar_path = picked["path"]
            self.store.profile_edited = True
            self.store.save()
            self._refresh_profile()
            toast(self, "已保存")

        save = PressButton("保存", bg=C.ACCENT, fg="#FFFFFF", height=46,
                           icon_name="check")
        save.clicked.connect(apply)
        lay.addWidget(save)
        self.win.open_sheet(content, "编辑资料")

    def _account_info(self):
        bridge = getattr(self.win, "bridge", None)
        logged_in = bool(bridge and bridge.logged_in)
        if logged_in:
            homes = "、".join(bridge.home_info.values()) or "我的家"
            rows = [
                ("小米账号", getattr(bridge.client, "user_id", "") or "已连接"),
                ("家庭", homes),
                ("设备", f"{sum(1 for d in self.store.devices.values() if d.online)}"
                         f" 台在线 / {len(self.store.devices)} 台"),
                ("场景", f"{len(self.store.scenes)} 个"),
                ("同步", "每 15 秒"),
            ]
            hint = ""
        else:
            rows = [
                ("小米账号", "未登录"),
                ("设备", f"{len(self.store.devices)} 台（本地）"),
            ]
            hint = "在下方「小米账号登录」连接后，这里会显示真实账号信息"
        self._rows_sheet("账号信息", rows, hint)

    def _home_info(self):
        bridge = getattr(self.win, "bridge", None)
        devices = list(self.store.devices.values())
        members = list(getattr(bridge, "members", []) or [])
        if members:
            rows = [(m["name"] + (f"（{m['note']}）" if m.get("note") else ""),
                     "管理员" if m.get("owner") else "成员") for m in members]
            home = next(iter((getattr(bridge, "home_info", {}) or {}).values()),
                        "我的家")
            self._rows_sheet(home, rows,
                             f"共 {len(members)} 个成员 · {len(devices)} 台设备")
            return
        if bridge and bridge.logged_in and getattr(bridge, "home_info", None):
            rows = [(name, "当前家庭") for name in bridge.home_info.values()]
            self._rows_sheet("我的家庭", rows,
                             f"共 {len(rows)} 个家庭 · {len(devices)} 台设备")
            return
        rooms = len({d.room for d in devices})
        self._rows_sheet("我的家庭", [("我的家", f"{len(devices)} 台设备"),
                                     ("房间", f"{rooms} 个")],
                         "未登录小米账号，暂无云端家庭数据")

    def _room_info(self):
        bridge = getattr(self.win, "bridge", None)
        devices = list(self.store.devices.values())
        counts: dict[str, int] = {}
        for d in devices:
            counts[d.room] = counts.get(d.room, 0) + 1
        if not counts:
            self._rows_sheet("房间管理", [("暂无房间", "--")])
            return
        rows = [(room, f"{n} 台设备") for room, n in
                sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
        source = "小米云" if (bridge and bridge.logged_in) else "本地"
        self._rows_sheet("房间管理", rows, f"共 {len(rows)} 个房间 · 数据来自{source}")

    def _logout(self):
        """退出登录前必须二次确认：退出会清空设备/环境缓存，误点代价太大"""
        bridge = getattr(self.win, "bridge", None)
        if not (bridge and bridge.logged_in):
            toast(self, "当前未登录")
            return

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(14)

        desc = QLabel("退出后会清空本机缓存的设备、房间和环境曲线，"
                      "重新登录需要再扫一次码。")
        desc.setFont(font(12))
        desc.setStyleSheet(f"color:{C.TEXT_2};background:transparent")
        desc.setWordWrap(True)
        lay.addWidget(desc)

        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        cancel_btn = PressButton("取消", bg="#EFF1F5", fg=C.TEXT, height=46,
                                 outline=True)
        ok_btn = PressButton("退出登录", bg=C.RED, fg="#FFFFFF", height=46)
        rl.addWidget(cancel_btn, 1)
        rl.addWidget(ok_btn, 1)
        lay.addWidget(row)

        def _do_logout():
            self.win.close_sheet()
            bridge.logout()

        cancel_btn.clicked.connect(self.win.close_sheet)
        ok_btn.clicked.connect(_do_logout)
        self.win.open_sheet(content, "退出登录？")

    def _privacy_sheet(self):
        """隐私与数据：本地数据管理（全部数据仅保存在本机）"""
        from pathlib import Path
        data_dir = Path.home() / ".mihome_desktop"
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)

        note = QLabel("所有数据仅保存在本机，不上传任何第三方。\n"
                      "可随时查看位置并一键清除。")
        note.setFont(font(11.5))
        note.setStyleSheet(f"color:{C.TEXT_2}")
        note.setWordWrap(True)
        lay.addWidget(note)

        def _size(name: str) -> str:
            f = data_dir / name
            if not f.exists():
                return "无"
            kb = f.stat().st_size / 1024
            return f"{kb:.1f} KB" if kb < 1024 else f"{kb/1024:.1f} MB"

        rows = [
            ("cookies.json", "登录会话（扫码/密码登录凭证）"),
            ("state.json", "设备与场景缓存"),
            ("cloud.log", "云端诊断日志（不含密码）"),
        ]
        card = Card(radius=16, padding=14)
        for name, desc in rows:
            r = QHBoxLayout()
            t = QLabel(f"{desc}")
            t.setFont(font(12))
            t.setStyleSheet(f"color:{C.TEXT}")
            r.addWidget(t)
            r.addStretch()
            v = QLabel(_size(name))
            v.setFont(font(11))
            v.setStyleSheet(f"color:{C.TEXT_3}")
            r.addWidget(v)
            card.body.addLayout(r)
        lay.addWidget(card)

        open_btn = PressButton("打开数据目录", bg="#EFF1F5", fg=C.TEXT, height=46)
        clear_cache = PressButton("清除本地缓存",
                                  bg="#EFF1F5", fg=C.TEXT, height=46)
        clear_all = PressButton("清除登录会话（退出登录）", bg=C.RED_SOFT,
                                fg=C.RED, height=46)
        lay.addWidget(open_btn)
        lay.addWidget(clear_cache)
        lay.addWidget(clear_all)

        def _open_dir():
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            data_dir.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir)))

        def _clear_cache():
            try:
                (data_dir / "state.json").unlink(missing_ok=True)
            except Exception:                          # noqa: BLE001
                pass
            toast(self, "本地缓存已清除")
            self.win.close_sheet()

        def _clear_all():
            # 同一个破坏性动作走同一个确认面板，别再各写一套
            self.win.close_sheet()
            QTimer.singleShot(0, self._logout)

        open_btn.clicked.connect(_open_dir)
        clear_cache.clicked.connect(_clear_cache)
        clear_all.clicked.connect(_clear_all)
        self.win.open_sheet(content, "隐私与数据")

    def _refresh_close_rows(self):
        from .. import tray as tray_mod

        self._set_row_value("关闭窗口时", tray_mod.describe())

    def _refresh_agent_row(self):
        import json
        from ..agent_api import snapshot_path
        try:
            with snapshot_path().open("r", encoding="utf-8") as f:
                meta = json.load(f)["meta"]
            n = meta["counts"]["devices"]
            t = meta["generated_at"][11:16]
            self._set_row_value("Agent 接入", f"{n} 台 · {t}")
        except Exception:
            self._set_row_value("Agent 接入", "未生成")

    def _agent_sheet(self):
        """「Agent 接入」：MCP 服务的状态、控制权限与客户端配置片段"""
        import json
        import sys
        from pathlib import Path
        from ..agent_api import snapshot_path

        p = snapshot_path()
        try:
            with p.open("r", encoding="utf-8") as f:
                snap = json.load(f)
            counts = snap["meta"]["counts"]
            status = (f"已就绪 · {counts['devices']} 台设备 / "
                      f"{counts['rooms']} 个房间 · {snap['meta']['generated_at']}")
        except Exception:
            status = "快照尚未生成（启动米家桌面版并登录，等一次云端同步）"

        # profile.py 在 app/pages/ 下，源码根目录是 parents[2]；
        # 打包版没有这个脚本（它是独立分发的），退回占位路径让用户自己填。
        cands = [Path(__file__).resolve().parents[2] / "mcp_server.py",
                 Path(sys.argv[0]).resolve().parent / "mcp_server.py"]
        script = next((str(c) for c in cands if c.exists()),
                      "D:\\米家桌面版\\mcp_server.py")
        # command 不能写裸 python：客户端继承的 PATH 里未必有解释器，
        # 而 WindowsApps 里的 python.exe 只是个商店转发桩。找不到就退回裸名字，
        # 但下面那行「解释器」会把它暴露出来，不让用户对着一条空失败去猜。
        from ..agent_api import python_exe
        py = python_exe()
        resolved = Path(py).is_file()
        cfg = json.dumps({"mcpServers": {"mihome": {
            "command": py, "args": [script]}}},
            ensure_ascii=False, indent=2)

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        cfg_lab = QLabel(cfg)
        cfg_lab.setFont(font(11.5))
        cfg_lab.setStyleSheet(
            f"color:{C.TEXT}; background:{C.ACCENT_SOFT}; padding:10px; border-radius:10px")
        cfg_lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        cfg_lab.setWordWrap(True)
        lay.addWidget(cfg_lab)

        for label, value in (
            ("状态", status),
            ("解释器", py if resolved else "未找到绝对路径 · 请填 `where python` 的结果"),
            ("快照文件", str(p)),
            ("权限", "查询 + 控制（toggle_power / set_prop）"),
            ("护栏", "命令 15 秒过期、启动清空遗留命令、只写设备已有属性、凭据字段禁写、离线拒控"),
        ):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 4, 0, 4)
            k = QLabel(label)
            k.setFont(font(12.5))
            k.setStyleSheet(f"color:{C.TEXT_2}")
            v = QLabel(value)
            v.setFont(medium(12.5))
            v.setStyleSheet(f"color:{C.TEXT}")
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            v.setWordWrap(True)
            rl.addWidget(k)
            rl.addStretch()
            rl.addWidget(v, 1)
            lay.addWidget(row)

        note = QLabel("把上面的配置片段粘贴到支持 MCP 的 Agent 客户端里即可。"
                      "command 已填成本机解释器的绝对路径——不要改回裸 python："
                      "客户端是从开始菜单启动的，PATH 里未必有解释器，"
                      "而 WindowsApps 那个 python.exe 只是商店转发桩，两种情况都只会"
                      "「连接失败」而不说原因。客户端仍报找不到时，把这一行换成"
                      "`where python` 第一条输出的完整路径。"
                      "米家桌面版保持运行，快照会随设备状态自动更新。"
                      "控制会真实改变设备：命令 15 秒内有效，过期不执行；"
                      "云端异步下发，回执只说明本地已受理，不代表设备已确认。")
        note.setFont(font(11.5))
        note.setStyleSheet(f"color:{C.TEXT_3}")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.win.open_sheet(content, "Agent 接入")

    def _export_diagnostics(self):
        """一键把排查要用的东西收成一份文本，落桌面。

        这台机器之外的故障（别人的电脑、别人的账号）没法远程看日志，所以让程序
        自己收集：运行环境、数据目录、登录状态、设备清单、两份日志的尾部。
        所有 token / ssecurity 在 diagnostics 里已经过脱敏，出去的文件不含原值。
        """
        from ..diagnostics import write_report

        try:
            path = write_report(store=self.store,
                                bridge=getattr(self.win, "bridge", None))
        except Exception as exc:                       # noqa: BLE001
            toast(self, f"生成失败：{exc.__class__.__name__}")
            return
        self._set_row_value("问题反馈文件", f"已生成 {path.name}")
        toast(self, "反馈文件已放到桌面")

    def _close_action_sheet(self):
        """点关闭按钮时怎么处理：每次询问 / 留在后台 / 直接退出（三选一）"""
        from .. import tray as tray_mod

        asking = tray_mod.should_ask()
        cur = "ask" if asking else tray_mod.remembered_action()
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        desc = QLabel("点窗口的关闭按钮时做什么。选一次就记住，下次不再问。")
        desc.setFont(font(12.5))
        desc.setStyleSheet(f"color:{C.TEXT_2}")
        desc.setWordWrap(True)
        lay.addWidget(desc)

        row1 = QWidget()
        r1 = QHBoxLayout(row1)
        r1.setContentsMargins(0, 0, 0, 0)
        r1.setSpacing(10)
        row2 = QWidget()
        r2 = QHBoxLayout(row2)
        r2.setContentsMargins(0, 0, 0, 0)
        r2.setSpacing(10)

        def pick(action: str):
            if action == "ask":
                tray_mod.set_ask(True)
            else:
                tray_mod.set_action(action)
                tray_mod.set_ask(False)
            self._refresh_close_rows()
            self.win.close_sheet()
            toast(self.win, "关闭窗口时" + {
                "ask": "每次询问", "tray": "留在后台", "quit": "直接退出"}[action])

        def make(action: str, text: str, parent_lay):
            on = cur == action
            b = PressButton(text, bg=C.ACCENT if on else "#EFF1F5",
                            fg="#FFFFFF" if on else C.TEXT,
                            height=46, outline=not on)
            b.clicked.connect(lambda _=False, a=action: pick(a))
            parent_lay.addWidget(b, 1)

        make("ask", "每次询问", r1)
        make("tray", "留在后台", r1)
        make("quit", "直接退出", r2)
        lay.addWidget(row1)
        lay.addWidget(row2)
        self.win.open_sheet(content, "关闭窗口时")

    def _autostart_card(self) -> QWidget:
        """开机自启开关：写 HKCU 的 Run 键，开机后静默进托盘"""
        from .. import autostart

        box = QWidget()
        box.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(4, 6, 4, 0)
        lay.setSpacing(10)

        title = QLabel("启动")
        title.setFont(bold(15))
        title.setStyleSheet("color:#FFFFFF")
        lay.addWidget(title)

        card = Card(radius=20, padding=6)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(14, 13, 14, 13)
        rl.setSpacing(14)
        ib = QLabel()
        ib.setPixmap(icons.pixmap("power", C.TEXT_2, 21))
        rl.addWidget(ib)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        name = QLabel("开机自动启动")
        name.setFont(bold(13.5))
        name.setStyleSheet(f"color:{C.TEXT}")
        hint = QLabel("开机后在后台运行，不弹窗口；从托盘图标唤出")
        hint.setFont(font(11.5))
        hint.setStyleSheet(f"color:{C.TEXT_3}")
        col.addWidget(name)
        col.addWidget(hint)
        rl.addLayout(col)
        rl.addStretch()

        sw = MiSwitch(autostart.enabled())
        rl.addWidget(sw)
        card.body.addWidget(row)
        lay.addWidget(card)

        def _toggle(on: bool):
            if autostart.set_enabled(on):
                toast(self, "已开启开机自启" if on else "已关闭开机自启")
            else:
                # 写注册表失败就把开关拨回去，别让界面骗人
                sw.set_checked(not on, notify=False)
                toast(self, "设置失败，请检查系统权限")

        sw.toggled.connect(_toggle)
        return box

    def _group(self, title: str, rows: list[tuple[str, str, str, object]]) -> QWidget:
        box = QWidget()
        box.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(4, 6, 4, 0)
        lay.setSpacing(10)
        if title:
            t = QLabel(title)
            t.setFont(bold(15))
            t.setStyleSheet("color:#FFFFFF")
            lay.addWidget(t)

        card = Card(radius=20, padding=6)
        for i, (icon_name, label, value, action) in enumerate(rows):
            row = QWidget()
            row.setCursor(Qt.PointingHandCursor)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(14, 13, 14, 13)
            rl.setSpacing(14)
            ib = QLabel()
            ib.setPixmap(icons.pixmap(icon_name, C.TEXT_2, 21))
            rl.addWidget(ib)
            lab = QLabel(label)
            lab.setFont(bold(13.5))
            lab.setStyleSheet(f"color:{C.TEXT}")
            rl.addWidget(lab)
            rl.addStretch()
            v = QLabel(value)
            v.setFont(font(11.5))
            v.setStyleSheet(f"color:{C.TEXT_3}")
            v.setVisible(bool(value))
            rl.addWidget(v)
            self._row_values[label] = v
            chev = QLabel()
            chev.setPixmap(icons.pixmap("chevron", C.TEXT_3, 15))
            rl.addWidget(chev)
            row.mousePressEvent = lambda e, a=action: a()
            card.body.addWidget(row)
        lay.addWidget(card)
        return box

    def _cloud_connected_sheet(self, bridge):
        """已登录：账号概览 + 立即同步 + 退出登录，不再出现登录表单"""
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(14)

        devices = list(self.store.devices.values())
        online = sum(1 for d in devices if d.online)
        homes = "、".join(getattr(bridge, "home_info", {}).values()) or "我的家"

        badge = Card(radius=18, padding=18)
        brow = QHBoxLayout()
        brow.setSpacing(14)
        dot = QLabel()
        dot.setPixmap(icons.pixmap("check", C.GREEN, 26))
        brow.addWidget(dot)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        t = QLabel("已连接小米云")
        t.setFont(bold(15))
        t.setStyleSheet(f"color:{C.TEXT}")
        sub = QLabel(getattr(bridge.client, "user_id", "") or "已登录")
        sub.setFont(font(11.5))
        sub.setStyleSheet(f"color:{C.TEXT_2}")
        texts.addWidget(t)
        texts.addWidget(sub)
        brow.addLayout(texts, 1)
        badge.body.addLayout(brow)
        lay.addWidget(badge)

        for label, value in (("家庭", homes),
                             ("设备", f"{online} 台在线 / {len(devices)} 台"),
                             ("场景", f"{len(self.store.scenes)} 个"),
                             ("同步周期", "每 15 秒自动同步")):
            row = QHBoxLayout()
            row.setContentsMargins(2, 0, 2, 0)
            k = QLabel(label)
            k.setFont(font(12.5))
            k.setStyleSheet(f"color:{C.TEXT_2}")
            v = QLabel(str(value))
            v.setFont(medium(12.5))
            v.setStyleSheet(f"color:{C.TEXT}")
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.addWidget(k)
            row.addStretch()
            row.addWidget(v, 1)
            lay.addLayout(row)

        status = QLabel("")
        status.setFont(font(11.5))
        status.setStyleSheet(f"color:{C.TEXT_2}")
        status.setWordWrap(True)
        status.setVisible(False)
        lay.addWidget(status)

        sync_btn = PressButton("立即同步", bg=C.ACCENT, height=50, icon_name="refresh")
        lay.addWidget(sync_btn)
        edit_btn = PressButton("编辑昵称与头像", bg="#EFF1F5", fg=C.TEXT, height=46,
                               outline=True)
        lay.addWidget(edit_btn)
        logout_btn = PressButton("退出登录", bg="#F3F1F1", fg=C.RED, height=46)
        lay.addWidget(logout_btn)

        note = QLabel("退出后本地设备数据保留，可随时重新扫码登录。")
        note.setFont(font(10.5))
        note.setStyleSheet(f"color:{C.TEXT_3}")
        note.setWordWrap(True)
        lay.addWidget(note)

        def _sync():
            status.setText("正在同步云端设备…")
            status.setVisible(True)
            bridge.sync_once()
        sync_btn.clicked.connect(_sync)
        edit_btn.clicked.connect(self._edit_identity)
        logout_btn.clicked.connect(self._logout)
        self.win.open_sheet(content, "小米账号")

    def _cloud_sheet(self, mode: str = "qr"):
        """mode: "qr" 只弹扫码；"pwd" 只弹账号密码"""
        bridge = getattr(self.win, "bridge", None)
        if bridge is not None and bridge.logged_in:
            # 已经登录了就别再摆登录表单，直接是账号管理
            self._cloud_connected_sheet(bridge)
            return
        if mode == "qr":
            self._qr_only(bridge)
        else:
            self._pwd_only(bridge)

    def _qr_only(self, bridge):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)

        self._cloud_status = QLabel("")
        self._cloud_status.setFont(font(11.5))
        self._cloud_status.setStyleSheet(f"color:{C.TEXT_2}")
        self._cloud_status.setWordWrap(True)
        self._cloud_status.setVisible(False)
        hint_btn = PressButton("在应用内完成验证", bg=C.ORANGE_SOFT, fg=C.ORANGE, height=42)
        hint_btn.setVisible(False)
        self.win._cloud_status_label = self._cloud_status
        self.win._cloud_hint_btn = hint_btn

        QR_OK = False
        try:
            from ..widgets.qr_login import QrLoginPanel
            QR_OK = True
            panel = QrLoginPanel(self.win, embedded=True)
            panel.finished.connect(lambda ok, msg: self._qr_done(ok, msg))
            lay.addWidget(panel, 1)
        except Exception as exc:                       # noqa: BLE001
            self._cloud_status.setText(f"扫码面板加载失败：{exc}")
            self._cloud_status.setVisible(True)
            lay.addWidget(self._cloud_status)

        if not QR_OK:
            web_btn = PressButton("改用内置浏览器扫码", bg=C.GREEN_SOFT,
                                  fg=C.GREEN, height=46, icon_name="shield")
            lay.addWidget(web_btn)
            web_btn.clicked.connect(lambda: self._web_login(bridge))

        lay.addWidget(hint_btn)
        hint_btn.clicked.connect(lambda: self._open_hint(bridge))
        self.win.open_sheet(content, "扫码登录小米账号")

    def _qr_done(self, ok: bool, msg: str):
        if not ok:
            return                      # 失败留在面板里，可刷新二维码重试
        self.win.close_sheet()
        toast(self, "登录成功，正在同步设备…")
        bridge = getattr(self.win, "bridge", None)
        if bridge is not None:
            bridge.login_done.emit(True, msg, "")

    def _pwd_only(self, bridge):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(14)

        self._cloud_status = QLabel("")
        self._cloud_status.setFont(font(11.5))
        self._cloud_status.setStyleSheet(f"color:{C.TEXT_2}")
        self._cloud_status.setWordWrap(True)
        self._cloud_status.setVisible(False)
        lay.addWidget(self._cloud_status)
        hint_btn = PressButton("在应用内完成验证", bg=C.ORANGE_SOFT, fg=C.ORANGE, height=42)
        hint_btn.setVisible(False)
        self.win._cloud_status_label = self._cloud_status
        self.win._cloud_hint_btn = hint_btn

        user = self._text_input("小米账号（手机号 / 邮箱）")
        pwd = self._text_input("密码", password=True)
        lay.addWidget(user)
        lay.addWidget(pwd)

        login_btn = PressButton("登录", bg=C.ACCENT, height=50)
        lay.addWidget(login_btn)
        lay.addWidget(hint_btn)

        note = QLabel("凭据仅保存在本机，不会上传第三方。\n"
                      "如触发风控验证，请先用手机米家 App 登录一次再重试。\n"
                      "排查日志：~/.mihome_desktop/cloud.log（不含密码）")
        note.setFont(font(10.5))
        note.setStyleSheet(f"color:{C.TEXT_3}")
        note.setWordWrap(True)
        lay.addWidget(note)

        def _login():
            try:
                from ..cloud.mi_cloud import log
                log("ui: login button clicked")
                if bridge is None:
                    self._cloud_status.setText("云端模块不可用")
                    self._cloud_status.setVisible(True)
                    return
                self._cloud_status.setText("正在登录…")
                self._cloud_status.setVisible(True)
                hint_btn.setVisible(False)
                bridge.login_async(user.text().strip(), pwd.text().strip())
            except Exception as exc:                   # noqa: BLE001
                from ..cloud.mi_cloud import log
                log(f"ui: login handler exception: {exc!r}")
                try:
                    self._cloud_status.setText(f"登录异常：{exc}")
                    self._cloud_status.setVisible(True)
                except Exception:                      # noqa: BLE001
                    pass

        login_btn.clicked.connect(_login)
        pwd.returnPressed.connect(_login)
        hint_btn.clicked.connect(lambda: self._open_hint(bridge))
        from PySide6.QtCore import QTimer as _QTimer
        _QTimer.singleShot(80, user.setFocus)
        self.win.open_sheet(content, "账号密码登录")

    @staticmethod
    def _text_input(placeholder: str, password: bool = False) -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.setFixedHeight(46)
        if password:
            edit.setEchoMode(QLineEdit.Password)
        edit.setStyleSheet("""
            QLineEdit{border:1.6px solid #E3E7EE;border-radius:14px;padding:0 16px;
                      font-size:13.5px;color:#17191E;background:#F7F8FA;}
            QLineEdit:focus{border-color:#3478F6;background:#FFFFFF;}
        """)
        return edit

    def _open_hint(self, bridge):
        """在应用内浏览器里完成安全验证。

        系统浏览器不行：验证票据绑定发起验证的那份会话 Cookie，
        浏览器里验证完票据就被浏览器烧掉了，应用端再拿自己的
        CookieJar 去 result/check 永远只能拿到 200 无 Location。
        """
        url = getattr(self.win, "_cloud_hint_url", "")
        from ..widgets.web_login import open_web_login, WEB_OK
        if bridge is None:
            return
        if not WEB_OK:
            self._cloud_status.setText("当前环境缺少内置浏览器组件，请改用扫码登录")
            self._cloud_status.setVisible(True)
            return

        def _session(token, uid, ptoken, ssec=""):
            bridge.apply_web_session(token, uid, ptoken, ssec)

        self._cloud_status.setText(
            "已在应用内打开验证窗口，请在其中完成短信/扫码验证。\n"
            "完成后窗口会自动关闭并继续登录。")
        self._cloud_status.setVisible(True)
        open_web_login(self.win, _session, login_url=url)

    def _web_login(self, bridge):
        from ..widgets.web_login import open_web_login, WEB_OK
        if bridge is None:
            self._cloud_status.setText("云端模块不可用")
            self._cloud_status.setVisible(True)
            return
        if not WEB_OK:
            self._cloud_status.setText("当前环境缺少内置浏览器组件，请用账号密码登录")
            self._cloud_status.setVisible(True)
            return
        self._cloud_status.setText("已打开应用内登录窗口，\n"
                                   "请在窗口中完成登录与安全验证，成功后自动继续。")
        self._cloud_status.setVisible(True)

        def _session(token, uid, ptoken, ssec=""):
            bridge.apply_web_session(token, uid, ptoken, ssec)
        open_web_login(self.win, _session)


        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(14)

        connected = False

        # ---------------- 状态卡
        badge = Card(radius=18, padding=18)
        brow = QHBoxLayout()
        brow.setSpacing(14)
        dot = QLabel()
        dot.setPixmap(icons.pixmap("check" if connected else "wifi",
                                   C.GREEN if connected else C.TEXT_3, 26))
        brow.addWidget(dot)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        st_title = QLabel("已连接小米云" if connected else "未连接")
        st_title.setFont(bold(15))
        st_title.setStyleSheet(f"color:{C.TEXT}")
        st_desc = QLabel(
            f"账号 {getattr(bridge.client, 'user_id', '') or '--'} · 每 15 秒自动同步"
            if connected else "点击下方按钮，用手机米家 App 扫码授权")
        st_desc.setFont(font(11.5))
        st_desc.setStyleSheet(f"color:{C.TEXT_2}")
        st_desc.setWordWrap(True)
        texts.addWidget(st_title)
        texts.addWidget(st_desc)
        brow.addLayout(texts, 1)
        badge.body.addLayout(brow)
        lay.addWidget(badge)

        self._cloud_status = QLabel("")
        self._cloud_status.setFont(font(11.5))
        self._cloud_status.setStyleSheet(f"color:{C.TEXT_2}")
        self._cloud_status.setWordWrap(True)
        self._cloud_status.setVisible(False)
        lay.addWidget(self._cloud_status)

        # ---------------- 主入口：官方扫码授权页
        qr_btn = PressButton("扫码授权登录", bg=C.ACCENT, height=56, icon_name="qrcode")
        lay.addWidget(qr_btn)
        qr_hint = QLabel("拉起小米官方授权页 · 手机米家 App 扫一扫 · 无需密码")
        qr_hint.setFont(font(10.5))
        qr_hint.setStyleSheet(f"color:{C.TEXT_3}")
        qr_hint.setAlignment(Qt.AlignCenter)
        qr_hint.setWordWrap(True)
        lay.addWidget(qr_hint)

        # ---------------- 分隔：其他方式
        or_row = QHBoxLayout()
        or_row.setContentsMargins(0, 4, 0, 0)
        for _ in range(2):
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet("background:#E6EAF0;")
            or_row.addWidget(line, 1)
        or_lbl = QLabel("其他登录方式")
        or_lbl.setFont(font(10.5))
        or_lbl.setStyleSheet(f"color:{C.TEXT_3};padding:0 10px;")
        or_row.addWidget(or_lbl)
        for _ in range(2):
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet("background:#E6EAF0;")
            or_row.addWidget(line, 1)
        lay.addLayout(or_row)

        def _input(placeholder: str, password: bool = False) -> QLineEdit:
            edit = QLineEdit()
            edit.setPlaceholderText(placeholder)
            edit.setFixedHeight(46)
            if password:
                edit.setEchoMode(QLineEdit.Password)
            edit.setStyleSheet("""
                QLineEdit{border:1.6px solid #E3E7EE;border-radius:14px;padding:0 16px;
                          font-size:13.5px;color:#17191E;background:#F7F8FA;}
                QLineEdit:focus{border-color:#3478F6;background:#FFFFFF;}
            """)
            return edit

        user = _input("小米账号（手机号 / 邮箱）")
        pwd = _input("密码", password=True)
        lay.addWidget(user)
        lay.addWidget(pwd)

        login_btn = PressButton("密码登录", bg="#EFF1F5", fg=C.TEXT, height=46)
        lay.addWidget(login_btn)

        web_btn = PressButton("应用内网页登录",
                              bg=C.GREEN_SOFT, fg=C.GREEN, height=46,
                              icon_name="shield")
        lay.addWidget(web_btn)

        hint_btn = PressButton("在应用内完成验证", bg=C.ORANGE_SOFT, fg=C.ORANGE, height=42)
        hint_btn.setVisible(False)
        lay.addWidget(hint_btn)

        note = QLabel("凭据仅保存在本机，不会上传第三方。\n"
                      "如触发风控验证，请先用手机米家 App 登录一次再重试。\n"
                      "排查日志：~/.mihome_desktop/cloud.log（不含密码）")
        note.setFont(font(10.5))
        note.setStyleSheet(f"color:{C.TEXT_3}")
        note.setWordWrap(True)
        lay.addWidget(note)

        # 把状态控件注册到主窗口，登录线程回来后直接更新这里
        self.win._cloud_status_label = self._cloud_status
        self.win._cloud_hint_btn = hint_btn

        def _login():
            try:
                from ..cloud.mi_cloud import log
                log("ui: login button clicked")
                bridge = getattr(self.win, "bridge", None)
                if bridge is None:
                    self._cloud_status.setText("云端模块不可用")
                    return
                self._cloud_status.setText("正在登录…")
                hint_btn.setVisible(False)
                bridge.login_async(user.text().strip(), pwd.text().strip())
            except Exception as exc:                   # noqa: BLE001
                from ..cloud.mi_cloud import log
                log(f"ui: login handler exception: {exc!r}")
                try:
                    self._cloud_status.setText(f"登录异常：{exc}")
                except Exception:                      # noqa: BLE001
                    pass

        def _open_hint():
            """应用内浏览器完成验证（系统浏览器拿不到票据，见 ProfilePage._open_hint）"""
            url = getattr(self.win, "_cloud_hint_url", "")
            from ..widgets.web_login import open_web_login, WEB_OK
            bridge = getattr(self.win, "bridge", None)
            if bridge is None:
                return
            if not WEB_OK:
                self._cloud_status.setText("当前环境缺少内置浏览器组件，请改用扫码登录")
                return

            def _session(token, uid, ptoken, ssec=""):
                bridge.apply_web_session(token, uid, ptoken, ssec)

            self._cloud_status.setText(
                "已在应用内打开验证窗口，请在其中完成短信/扫码验证。\n"
                "完成后窗口会自动关闭并继续登录。")
            open_web_login(self.win, _session, login_url=url)

        def _web_login():
            from ..widgets.web_login import open_web_login, WEB_OK
            bridge = getattr(self.win, "bridge", None)
            if bridge is None:
                self._cloud_status.setText("云端模块不可用")
                return
            if not WEB_OK:
                self._cloud_status.setText("当前环境缺少内置浏览器组件，请用账号密码登录")
                return
            self._cloud_status.setText("已打开应用内登录窗口，\n"
                                       "请在窗口中完成登录与安全验证，成功后自动继续。")

            def _session(token, uid, ptoken, ssec=""):
                bridge.apply_web_session(token, uid, ptoken, ssec)
            open_web_login(self.win, _session)

        def _qr_login():
            """拉起小米官方授权页：先取扫码 loginUrl，再用内置浏览器打开。"""
            from ..widgets.web_login import open_web_login, WEB_OK
            bridge = getattr(self.win, "bridge", None)
            if bridge is None:
                self._cloud_status.setText("云端模块不可用")
                self._cloud_status.setVisible(True)
                return
            if not WEB_OK:
                from ..widgets.qr_login import QrLoginPanel
                self._cloud_status.setText("请用米家 App 扫描下方二维码")
                self._cloud_status.setVisible(True)
                panel = QrLoginPanel(self.win)
                panel.finished.connect(lambda ok, msg: (
                    self.win.bridge.login_done.emit(True, msg, "")
                    if ok else self._cloud_status.setText(msg)))
                self.win.open_sheet(panel, "扫码登录小米账号")
                return

            self._cloud_status.setText("正在打开小米官方授权页…")
            self._cloud_status.setVisible(True)

            def _session(token, uid, ptoken, ssec=""):
                bridge.apply_web_session(token, uid, ptoken, ssec)

            def _open(login_url: str):
                open_web_login(self.win, _session, login_url=login_url)

            bridge.qr_login_url_async(_open, on_error=lambda msg: (
                self._cloud_status.setText(msg)))


        qr_btn.clicked.connect(_qr_login)
        login_btn.clicked.connect(_login)
        pwd.returnPressed.connect(_login)
        web_btn.clicked.connect(_web_login)
        hint_btn.clicked.connect(_open_hint)
        from PySide6.QtCore import QTimer as _QTimer
        _QTimer.singleShot(60, user.setFocus)
        self.win.open_sheet(content, "小米账号与云端")

    def _sync_now(self):
        bridge = getattr(self.win, "bridge", None)
        if bridge and bridge.logged_in:
            bridge.sync_once()
            toast(self, "正在同步云端设备…")
        else:
            toast(self, "请先登录小米账号")

    def _about(self):
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(icons.pixmap("home", C.ACCENT, 64))
        logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        name = QLabel("米家桌面版")
        name.setFont(bold(18))
        name.setStyleSheet(f"color:{C.TEXT}")
        name.setAlignment(Qt.AlignCenter)
        lay.addWidget(name)
        ver = QLabel(f"版本 {__version__} · 原生 Qt 渲染")
        ver.setFont(font(12))
        ver.setStyleSheet(f"color:{C.TEXT_2}")
        ver.setAlignment(Qt.AlignCenter)
        lay.addWidget(ver)
        desc = QLabel("完整复刻手机端米家的界面与交互体验，\n包含设备控制、智能场景、自动化与家庭管理。")
        desc.setFont(font(12))
        desc.setStyleSheet(f"color:{C.TEXT_2}")
        desc.setAlignment(Qt.AlignCenter)
        desc.setWordWrap(True)
        lay.addWidget(desc)
        self.win.open_sheet(content, "关于米家")
