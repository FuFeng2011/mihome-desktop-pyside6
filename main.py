# -*- coding: utf-8 -*-
"""米家桌面版 · 主入口

原生 Qt(PySide6) 渲染 + 自绘控件 + 逐帧动效，非网页打包。
运行：python main.py          （需登录小米账号，无内置演示数据）
     python main.py --shots   （渲染界面截图到 shots/，用于视觉验收）
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit,
                               QToolTip, QWidget)

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import icons
from app.anim import tween
from app.theme import C, bold, font, medium, mix, with_alpha
from app.core.store import store
from app.widgets.basic import BottomSheet, Toast, toast

CONTENT_TOP = 44          # 标题栏高度
TAB_HEIGHT = 74           # 底部标签栏高度

ERROR_LOG = Path.home() / ".mihome_desktop" / "app_error.log"


def install_error_logger():
    """无控制台 EXE 必备：所有未捕获异常（含 Qt 槽/线程）落盘"""
    import traceback
    import threading

    def _write(prefix, exc_tuple):
        try:
            ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
            with ERROR_LOG.open("a", encoding="utf-8") as f:
                f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {prefix}\n")
                traceback.print_exception(*exc_tuple, file=f)
        except Exception:                              # noqa: BLE001
            pass

    def hook(exc_type, exc, tb):
        _write("UNCAUGHT", (exc_type, exc, tb))
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = hook
    threading.excepthook = lambda args: _write(
        "THREAD", (args.exc_type, args.exc_value, args.exc_traceback))



# ================================================================ 窗口按钮
class WinButton(QWidget):
    clicked = Signal()

    def __init__(self, glyph: str, parent=None, danger: bool = False):
        super().__init__(parent)
        self._glyph = glyph
        self._hover = 0.0
        self._danger = danger
        self.on_dark = False        # 首页渐变底上的白色窗口按钮
        self.setFixedSize(46, CONTENT_TOP)

    def enterEvent(self, event):
        tween(self._hover, 1.0, 150, on_update=self._set_h, parent=self)

    def leaveEvent(self, event):
        tween(self._hover, 0.0, 180, on_update=self._set_h, parent=self)

    def _set_h(self, v):
        self._hover = float(v)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._hover > 0.01:
            if self.on_dark and not self._danger:
                bg = with_alpha("#FFFFFF", 0.22 * self._hover)
            else:
                bg = "#FF5F57" if self._danger else with_alpha("#1B2130", 0.10 * self._hover)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(bg) if isinstance(bg, str) else bg)
            # 圆角胶囊：贴边的方块在浅色标题栏上太扎眼
            pad_x, pad_y = 4.0, 9.0
            p.drawRoundedRect(QRectF(pad_x, pad_y,
                                     self.width() - pad_x * 2,
                                     self.height() - pad_y * 2), 9, 9)
        if self._danger and self._hover > 0.5:
            pen_color = QColor("#FFFFFF")
        elif self.on_dark:
            pen_color = with_alpha("#FFFFFF", 0.92)
        else:
            pen_color = QColor(C.TEXT_2)
        p.setPen(QPen(pen_color, 1.5))
        cx, cy = self.width() / 2, self.height() / 2
        if self._glyph == "min":
            p.drawLine(cx - 6, cy, cx + 6, cy)
        elif self._glyph == "max":
            p.drawRect(cx - 6, cy - 6, 12, 12)
        elif self._glyph == "restore":
            p.drawRect(cx - 6, cy - 3, 10, 10)
            p.drawLine(cx - 3, cy - 6, cx + 7, cy - 6)
        else:
            p.drawLine(cx - 6, cy - 6, cx + 6, cy + 6)
            p.drawLine(cx + 6, cy - 6, cx - 6, cy + 6)

    def mousePressEvent(self, event):
        self.clicked.emit()


# ================================================================ 底部标签
class TabButton(QWidget):
    clicked = Signal(int)

    def __init__(self, index: int, icon_name: str, label: str, parent=None):
        super().__init__(parent)
        self._index = index
        self._icon = icon_name
        self._label = label
        self._t = 0.0        # 0 未选中 → 1 选中
        self._home = False   # 首页渐变模式（白色图标风格）
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(96)

    def set_home_mode(self, on: bool):
        self._home = on
        self.update()

    def set_active(self, active: bool, animate: bool = True):
        target = 1.0 if active else 0.0
        if animate:
            tween(self._t, target, 300, on_update=self._set_t, parent=self)
        else:
            self._set_t(target)

    def _set_t(self, v):
        self._t = float(v)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self._t
        cx = self.width() / 2

        if self._home:
            # 首页模式：渐变底 + 白色图标（选中实心白 / 未选中半透明白）
            if active > 0.02:
                pill = QRectF(cx - 52, 8, 104, 40)
                p.setPen(Qt.NoPen)
                p.setBrush(with_alpha("#FFFFFF", 0.20 * active))
                p.drawRoundedRect(pill, 20, 20)
            icon_color = with_alpha("#FFFFFF", 0.62 + 0.38 * active).name()
            p.drawPixmap(int(cx - 11), int(11), icons.pixmap(self._icon, icon_color, 22))
            p.setPen(with_alpha("#FFFFFF", 0.62 + 0.38 * active))
            p.setFont(bold(11) if active > 0.5 else medium(11))
            p.drawText(QRectF(0, 36, self.width(), 22), Qt.AlignCenter, self._label)
            return

        # 胶囊底
        if active > 0.02:
            pill = QRectF(cx - 52, 8, 104, 40)
            p.setPen(Qt.NoPen)
            p.setBrush(with_alpha(C.ACCENT, 0.10 * active))
            p.drawRoundedRect(pill, 20, 20)

        icon_color = mix(C.TEXT_3, C.ACCENT, active).name()
        p.drawPixmap(int(cx - 11), int(11), icons.pixmap(self._icon, icon_color, 22))
        p.setPen(QColor(mix(C.TEXT_3, C.ACCENT, active)))
        p.setFont(bold(11) if active > 0.5 else medium(11))
        p.drawText(QRectF(0, 36, self.width(), 22), Qt.AlignCenter, self._label)

    def mousePressEvent(self, event):
        self.clicked.emit(self._index)


class TabBar(QWidget):
    tabChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(TAB_HEIGHT)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addStretch()
        self.buttons: list[TabButton] = []
        for i, (icon_name, label) in enumerate((("home", "首页"),
                                                ("automation", "智能"),
                                                ("user", "我的"))):
            btn = TabButton(i, icon_name, label)
            btn.clicked.connect(self._on_click)
            lay.addWidget(btn)
            self.buttons.append(btn)
        lay.addStretch()
        self.buttons[0].set_active(True, animate=False)

    def _on_click(self, index: int):
        self.set_current(index)
        self.tabChanged.emit(index)

    def set_current(self, index: int, animate: bool = True):
        for i, btn in enumerate(self.buttons):
            btn.set_active(i == index, animate=animate)

    def set_home_mode(self, on: bool):
        self._home = on
        for btn in self.buttons:
            btn.set_home_mode(on)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if getattr(self, "_home", False):
            # 首页模式：半透明白条压在渐变上
            p.setBrush(with_alpha("#FFFFFF", 0.12))
            p.drawRect(QRectF(0, 0, self.width(), self.height()))
            p.setPen(QPen(with_alpha("#FFFFFF", 0.22), 1))
            p.drawLine(0, 0, self.width(), 0)
            return
        p.setBrush(QColor("#FFFFFF"))
        p.drawRect(QRectF(0, 0, self.width(), self.height()))
        p.setPen(QPen(QColor(C.DIVIDER), 1))
        p.drawLine(0, 0, self.width(), 0)


# ================================================================ 页面容器
class PageStack(QWidget):
    """根页面切换（交叉淡入）+ 子页面压栈（右侧滑入）"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.root_pages: list[QWidget] = []
        self.stack: list[QWidget] = []
        self.current_root = 0

    def add_root(self, page: QWidget):
        page.setParent(self)
        page.hide()
        self.root_pages.append(page)
        if len(self.root_pages) == 1:
            page.show()
            page.setGeometry(self.rect())

    def show_only(self, index: int):
        """首屏用：无动画直接只显示某一根页"""
        self.current_root = index
        for i, page in enumerate(self.root_pages):
            page.setGeometry(self.rect())
            page.setVisible(i == index)
        self.root_pages[index].raise_()

    def switch_root(self, index: int):
        if index == self.current_root and not self.stack:
            return
        old = self.root_pages[self.current_root]
        new = self.root_pages[index]
        direction = 1 if index >= self.current_root else -1
        self.current_root = index
        new.setGeometry(self.rect())
        new.show()
        new.raise_()

        # 根页不能叠着放：AutomationPage 等页面的 paintEvent 是 pass（透明，
        # 靠主窗口的渐变当背景），叠在旧页上会直接透出旧页内容 → 重影。
        # 旧页立刻隐藏，主窗口自己画的渐变补位，新页从侧边滑进来。
        old.hide()
        old.move(0, old.y())
        dist = int(self.width() * 0.06) * direction
        new.move(dist, new.y())          # 先落位，否则首帧停在 x=0 再跳过去
        self._slide(new, dist, 0, 240)

    def push(self, page: QWidget):
        # 不隐藏下层页面：让旧页留在底下当背景。
        # 旧版推入时把下层全 hide，滑入动画的第一帧是纯白底（截图 push_000ms
        # 整屏空白），页面的淡入就变成了「白屏淡出」。
        page.setParent(self)
        page.setGeometry(self.rect())
        page.show()
        page.raise_()
        self.stack.append(page)
        # 视差：下层页向左让 3%，新页从右侧 9% 滑到位。全程不透明，
        # 因为整页 opacity 淡入会把下层内容透出来（截图 push_080ms 能看见
        # 底下首页的「登录小米账号」），位移 + 视差既没有重影又有纵深感。
        w = self.width()
        under = self.stack[-2] if len(self.stack) > 1 else self.root_pages[self.current_root]
        ux = under.x()
        self._parallax(under, ux, ux - w * 0.03, 240)
        start = int(w * 0.09)
        page.move(start, page.y())          # 先落位，否则首帧停在 x=0 再跳过去
        self._slide(page, start, 0, 280)

    def pop(self) -> bool:
        if not self.stack:
            return False
        page = self.stack.pop()

        # 返回瞬间先掐掉所有可能「单独冒出来」的小东西：原生 tooltip、
        # 控件 hover 态、焦点下拉框。它们不随页面一起滑走，留一帧就是
        # 用户看到的「返回时还弹了个小浮层」。滑出中的页面也不再收鼠标。
        QToolTip.hideText()
        fw = QApplication.focusWidget()
        if fw is not None and (fw is page or page.isAncestorOf(fw)):
            fw.clearFocus()
        page.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        # 先显示下层页面（上一个子页或根页），作为滑出动画的背景
        if self.stack:
            prev = self.stack[-1]
        else:
            prev = self.root_pages[self.current_root]
        prev.show()
        prev.raise_()
        page.raise_()

        # 下层从 -3% 回到 0，与新页滑出同步，形成「退回上一层」的层次
        prev.move(int(-self.width() * 0.03), prev.y())
        self._parallax(prev, prev.x(), 0, 350)

        def _cleanup():
            page.deleteLater()

        # 整页滑到窗口右侧外再销毁。原来只滑 7% 就 deleteLater：页面还盖着
        # 93% 的屏幕，被删那一帧等于「一整块白色方形凭空消失」，看起来就是
        # 「页面先变成方形、再弹走」。滑到 width 时页面已完全在可视区外，
        # 删除无人看得见；过程中下层页始终铺满，不会露出主窗口的渐变。
        self._slide(page, page.x(), self.width(), 350, on_finished=_cleanup)
        return True

    @staticmethod
    def _slide(widget: QWidget, a: float, b: float, duration: int, on_finished=None):
        """整页水平滑动，a/b 是绝对 x。不碰 opacity —— 整页半透明会透出下层变成重影。

        调用方必须在 tween 前先把 widget.move 到 a：QVariantAnimation 启动后要等
        下一个 tick 才发第一个值，否则第一帧会停在旧位置、再突然跳过去。
        """
        def move(v):
            widget.move(int(v), widget.y())

        tween(a, b, duration, QEasingCurve.OutQuint, on_update=move,
              parent=widget, on_finished=on_finished)

    @staticmethod
    def _parallax(widget: QWidget, a: float, b: float, duration: int):
        """下层页的视差位移（绝对 x），幅度 1/3，制造纵深。"""
        def move(v):
            widget.move(int(v), widget.y())
        tween(a, b, duration, QEasingCurve.OutQuint, on_update=move, parent=widget)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for page in self.root_pages + self.stack:
            page.setGeometry(self.rect())


# ================================================================ 主窗口
class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.store = store()
        self.setWindowTitle("米家桌面版")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowIcon(self._make_icon())
        self.resize(1280, 850)
        self._apply_min_size()

        self._maximized = False

        # ---------------- 标题栏
        self.home_active = True       # 首页激活：整窗走天空渐变
        self.cloud_ok = False         # 是否已连接小米云
        self.titlebar = QWidget(self)
        self.titlebar.setFixedHeight(CONTENT_TOP)
        tl = QHBoxLayout(self.titlebar)
        tl.setContentsMargins(16, 0, 0, 0)
        tl.setSpacing(10)
        self.logo_label = QLabel()
        self.logo_label.setPixmap(icons.pixmap("home", C.ACCENT, 20))
        tl.addWidget(self.logo_label)
        self.title_name = QLabel("米家桌面版")
        self.title_name.setFont(bold(14))
        self.title_name.setStyleSheet(f"color:{C.TEXT}")
        tl.addWidget(self.title_name)
        self.title_sub = QLabel("MI HOME for Desktop")
        self.title_sub.setFont(font(10))
        self.title_sub.setStyleSheet(f"color:{C.TEXT_3}")
        tl.addWidget(self.title_sub)
        tl.addStretch()

        self.cloud_chip = QLabel("未登录")
        self.cloud_chip.setFont(medium(10.5))
        tl.addWidget(self.cloud_chip)

        self.btn_min = WinButton("min")
        self.btn_max = WinButton("max")
        self.btn_close = WinButton("close", danger=True)
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max)
        self.btn_close.clicked.connect(self.close)
        tl.addWidget(self.btn_min)
        tl.addWidget(self.btn_max)
        tl.addWidget(self.btn_close)

        # 云状态 chip 即标题栏这一只：登录/同步状态都写它（勿再创建新对象顶替）
        self.cloud_chip.hide()

        # ---------------- 页面
        self.body = QWidget(self)
        self.stack = PageStack(self.body)

        from app.pages.home import HomePage
        from app.pages.automation import AutomationPage
        from app.pages.profile import ProfilePage
        from app.pages.login_required import LoginRequiredPage
        self.home_page = HomePage(self)
        self.automation_page = AutomationPage(self)
        self.profile_page = ProfilePage(self)
        self.login_page = LoginRequiredPage(self)
        # 未登录时首页让位给登录引导页（手机米家同款空态）
        self.login_page.login_requested.connect(self._open_login_sheet)
        for page in (self.home_page, self.automation_page, self.profile_page):
            self.stack.add_root(page)
        self.stack.add_root(self.login_page)

        self.tabbar = TabBar(self.body)
        self.tabbar.tabChanged.connect(self._on_tab)

        # ---------------- 云桥（可选真实数据源）
        self._init_cloud()

        self._layout()
        # add_root 只显示第一个加入的页（home），未登录时首屏必须切到登录引导页，
        # 否则要等用户切一次 Tab 才正确
        if not self.cloud_ok:
            self.stack.show_only(self._root_index(0))
        self._update_chrome()
        self._init_tray()
        self._init_agent_snapshot()

    # ------------------------------------------------------------ 托盘 / 关闭
    def _init_tray(self):
        from app import tray as tray_mod
        self.tray = tray_mod.TrayIcon(self, self)
        self.tray.toggle_requested.connect(self._toggle_from_tray)
        self.tray.show_requested.connect(self._restore_from_tray)
        self.tray.room_requested.connect(self._tray_room)
        self.tray.sync_requested.connect(self._tray_sync)
        self.tray.settings_requested.connect(self._tray_settings)
        self.tray.quit_requested.connect(lambda: tray_mod.quit_app(self))
        self.tray.show()
        self._quitting = False

    # ------------------------------------------------------------ Agent 通道
    def _init_agent_snapshot(self):
        """把内存状态发布成 JSON，并消费独立 MCP server 投进来的控制命令。

        快照：信号驱动 + 180ms 防抖，一次云同步会连发几十条 device_updated，
        4 秒一轮的模拟采样也会触发，合并成一次写盘即可。
        控制：200ms 轮询命令目录；开机先清空遗留命令，绝不重放。
        """
        self._agent_snap_error = ""
        self._agent_snap_timer = QTimer(self)
        self._agent_snap_timer.setSingleShot(True)
        self._agent_snap_timer.setInterval(180)
        self._agent_snap_timer.timeout.connect(self._publish_agent_snapshot)

        st = self.store
        for sig in (st.devices_changed, st.device_updated, st.scenes_changed,
                    st.automations_changed, st.messages_changed, st.env_changed):
            sig.connect(lambda *a: self._agent_snap_timer.start())
        bridge = getattr(self, "bridge", None)
        if bridge is not None:
            bridge.sync_done.connect(lambda *a: self._agent_snap_timer.start())
            bridge.logged_out.connect(lambda *a: self._agent_snap_timer.start())
        QTimer.singleShot(0, self._publish_agent_snapshot)

        from app import agent_api as A
        A.purge_stale_commands()      # 关机期间堆积的命令一律作废，防重放
        A.purge_stale_results()
        self._agent_cmd_timer = QTimer(self)
        self._agent_cmd_timer.setInterval(A.POLL_INTERVAL)
        self._agent_cmd_timer.timeout.connect(self._poll_agent_commands)
        self._agent_cmd_timer.start()

    def _poll_agent_commands(self):
        """主线程消费命令：拿到就删文件（崩溃也不会重复开灯），再执行、写回执。"""
        from app import agent_api as A
        try:
            paths = sorted(A.commands_dir().glob("*.json"))
        except OSError:
            return
        for p in paths:
            try:
                cmd = A.read_command(p)
                cid = str(cmd.get("id") or p.stem)
            except Exception:
                try:
                    p.unlink()
                except OSError:
                    pass
                continue
            try:
                p.unlink()
            except OSError:
                pass
            try:
                A.write_result(cid, self._run_agent_command(A, cmd))
            except Exception as e:
                try:
                    A.write_result(cid, {
                        "ok": False, "changed": False,
                        "message": f"执行异常：{type(e).__name__}: {e}"})
                except Exception:
                    pass

    def _run_agent_command(self, A, cmd):
        err = A.check_command(cmd, self.store)
        if err:
            return {"ok": False, "changed": False, "message": err}
        bridge = getattr(self, "bridge", None)
        if bridge is None or self.store.control_hook is None:
            return {"ok": False, "changed": False,
                    "message": "未连接小米云，控制指令无法下发，已拒绝（不会只改本地状态）"}
        return A.apply_command(cmd, self.store)

    def _publish_agent_snapshot(self):
        from app.agent_api import build_snapshot, snapshot_path, write_snapshot
        try:
            bridge = getattr(self, "bridge", None)
            data = build_snapshot(self.store, {
                "logged_in": bool(bridge is not None and bridge.logged_in),
                "cloud_ok": bool(self.cloud_ok),
            })
            write_snapshot(snapshot_path(), data)
            self._agent_snap_error = ""
        except Exception as e:              # 快照是旁路功能，绝不能拖垮主窗口
            self._agent_snap_error = f"{type(e).__name__}: {e}"

    def _toggle_from_tray(self):
        from app import tray as tray_mod
        if self.isVisible() and not self.isMinimized():
            tray_mod.hide_to_tray(self)
        else:
            self._restore_from_tray()

    def _restore_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _tray_room(self, room: str):
        """托盘右键选了房间：开窗口 → 切首页 → 选中该房间标签"""
        self._restore_from_tray()
        self.switch_tab(0)
        try:
            self.home_page.tabs.select(room)
        except Exception:                              # noqa: BLE001
            pass

    def _tray_sync(self):
        from app.widgets.basic import toast
        if self.bridge is not None and self.bridge.logged_in:
            self.bridge.sync_once()
            toast(self, "正在同步设备状态")
        else:
            toast(self, "请先登录小米账号")

    def _tray_settings(self):
        self._restore_from_tray()
        self.switch_tab(2)          # 「我的」页

    def closeEvent(self, event):
        from app import tray as tray_mod
        if getattr(self, "_quitting", False):
            super().closeEvent(event)
            return
        event.ignore()
        if tray_mod.should_ask():
            tray_mod.ask_user(self)
            return
        action = tray_mod.remembered_action()
        if action == "quit":
            self._quitting = True
        tray_mod.apply_action(self, action)


    # ------------------------------------------------------------ 视觉基调（首页=天空渐变）
    def _update_chrome(self):
        """根据「是否在首页且无子页」切换整窗视觉（渐变/浅色 + 标题栏/标签栏配色）"""
        self.home_active = not self.stack.stack   # 任一顶级页都用天空渐变
        self.update()
        home = self.home_active
        self.title_name.setStyleSheet(f"color:{'#FFFFFF' if home else C.TEXT}")
        self.title_sub.setStyleSheet(f"color:{'#FFFFFF' if home else C.TEXT_3};")
        self.logo_label.setPixmap(icons.pixmap(
            "home", "#FFFFFF" if home else C.ACCENT, 20))
        for b in (self.btn_min, self.btn_max, self.btn_close):
            b.on_dark = home
            b.update()
        self._style_cloud_chip()
        self.tabbar.set_home_mode(home)

    def _style_cloud_chip(self):
        if self.cloud_ok and self.home_active:
            self.cloud_chip.setStyleSheet(
                "color:#2E7D4F;background:rgba(255,255,255,0.75);"
                "border-radius:10px;padding:5px 12px;")
        elif self.home_active:
            self.cloud_chip.setStyleSheet(
                "color:rgba(255,255,255,0.92);background:rgba(255,255,255,0.18);"
                "border-radius:10px;padding:5px 12px;")
        elif self.cloud_ok:
            self.cloud_chip.setStyleSheet(f"""
                color:{C.GREEN};background:{C.GREEN_SOFT};border-radius:10px;
                padding:5px 12px;
            """)
        else:
            self.cloud_chip.setStyleSheet(f"""
                color:{C.TEXT_2};background:#EFF1F5;border-radius:10px;
                padding:5px 12px;
            """)

    # ------------------------------------------------------------ 云
    def _init_cloud(self):
        try:
            from app.cloud.bridge import CloudBridge
            self.bridge = CloudBridge(self)
            self.bridge.login_done.connect(self._on_login)
            self.bridge.retrying.connect(self._on_retrying)
            self.bridge.sync_done.connect(self._on_sync_done)
            self.bridge.sync_failed.connect(lambda e: self.cloud_chip.setText(
                f"云端同步失败 · {e[:28]}"))
            self.bridge.logged_out.connect(self._on_logout)
            self.store.control_hook = self.bridge.send_control
            if self.bridge.restore():
                # 会话已恢复：token 在手就算已登录，别等首次同步跑完再切首页。
                # 以前 cloud_ok 只在 sync_done 里置 True，而 sync_done 在 _pull_props
                # （实测 15s）之后才发，于是每次启动都要先看十几秒登录引导页。
                self.cloud_ok = True
                self.cloud_chip.setText("正在连接小米云…")
                self._style_cloud_chip()
                self.bridge.start()
            elif any(d.props.get("did") for d in self.store.devices.values()):
                # 本地存有云端设备但会话失效 → 如实提示重新登录
                self.cloud_chip.setText("云端会话过期 · 请重新登录")
                self._style_cloud_chip()
        except Exception:
            self.bridge = None

    def _on_sync_done(self, n: int):
        self.cloud_ok = True
        self.cloud_chip.setText(f"已连接小米云 · {n} 台设备")
        self._style_cloud_chip()
        self._land_on_home()

    def _on_login(self, ok: bool, message: str, hint_url: str = ""):
        if ok:
            self.cloud_ok = True
            self.cloud_chip.setText("已连接小米云")
            self._style_cloud_chip()
            if self.bridge:
                self.bridge.start()
            # 登录成功立刻回首页（设备解压前是空网格），别让用户干等着手动切 Tab
            self._land_on_home()
            # 登录面板用完就收，别让用户对着一张已经成功的表单发呆
            QTimer.singleShot(0, self.close_sheet)
        self.set_cloud_status(message)
        self._cloud_hint_url = hint_url
        hint_btn = getattr(self, "_cloud_hint_btn", None)
        if hint_btn is not None:
            try:
                hint_btn.setVisible(bool(hint_url))
            except RuntimeError:
                self._cloud_hint_btn = None
        toast(self, message.splitlines()[0])

    def _land_on_home(self):
        """登录后离开登录引导页 → 切到首页

        只在当前停在登录引导页时才动手。以前只判 stack 为空，于是每 15 秒
        一次的云端轮询发 sync_done 就把正在看「智能」「我的」的用户拽回首页。
        """
        if not self.cloud_ok:
            return
        if self.stack.stack:
            return                          # 用户正在看设备详情，别抢他的页面
        cur = self.stack.root_pages[self.stack.current_root]
        if cur is not self.login_page:
            return                          # 已经在别的 Tab 上了，别抢
        self.stack.switch_root(self._root_index(0))
        self._update_chrome()
        self.home_page.refresh()

    def set_cloud_status(self, text: str):
        """更新云登录面板里的状态文本（面板不存在时安全忽略）"""
        lab = getattr(self, "_cloud_status_label", None)
        if lab is None:
            return
        try:
            lab.setText(text)
        except RuntimeError:
            self._cloud_status_label = None

    def _on_retrying(self, n: int, total: int):
        self.set_cloud_status(
            f"验证后自动重试登录中…（第 {n}/{total} 次）\n"
            "完成浏览器验证后这里会自动继续，无需手动操作。")

    def _on_logout(self):
        self.cloud_ok = False
        self.cloud_chip.setText("未登录")
        self._style_cloud_chip()
        # 设备/环境缓存已清空，首页要重建，否则还挂着上个账号的 Tab 和曲线
        self.home_page.refresh()
        # 退出后设备已清空 → 首页立刻回到登录引导页
        if not self.stack.stack:
            self.stack.switch_root(self._root_index(0))
        self._update_chrome()
        toast(self, "已退出登录")

    # ------------------------------------------------------------ 布局
    def _layout(self):
        w, h = self.width(), self.height()
        self.titlebar.setGeometry(0, 0, w, CONTENT_TOP)
        body_h = h - CONTENT_TOP - 10
        self.body.setGeometry(10, CONTENT_TOP, w - 20, body_h)
        self.stack.setGeometry(0, 0, self.body.width(),
                               self.body.height() - TAB_HEIGHT)
        self.tabbar.setGeometry(0, self.body.height() - TAB_HEIGHT,
                                self.body.width(), TAB_HEIGHT)

    def _apply_min_size(self):
        """最小尺寸跟着屏幕走。

        原来写死 1040×700：竖屏显示器逻辑宽只有 711，窗口永远缩不到屏内，
        Aero 贴边（拖边/ Win+方向键 分屏）直接失效，右边控件也点不到。
        取屏幕可用尺寸的一半，让「贴左半屏」这类分屏也放得下。
        """
        scr = self.screen() or QApplication.primaryScreen()
        if scr is None:
            self.setMinimumSize(420, 480)
            return
        avail = scr.availableGeometry()
        # 420 是标题栏（标题 + 云状态 + 三个窗口按钮）的自然最小宽，再窄会裁掉按钮
        w = max(420, min(1040, avail.width() // 2))
        h = max(480, min(700, avail.height() // 2))
        self.setMinimumSize(w, h)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout()
        self._maximized = self.isMaximized()
        self.btn_max._glyph = "restore" if self._maximized else "max"
        self.btn_max.update()

    # ------------------------------------------------------------ 键盘 / 鼠标手势
    def go_back(self) -> bool:
        """逐层返回：先关弹层，再回上一页。返回是否消费了本次操作"""
        sheets = [s for s in self.findChildren(BottomSheet)
                  if not getattr(s, "_closing", False)]
        if sheets:
            self.close_sheet()
            return True
        if self.stack.stack:
            self.pop_page()
            return True
        return False

    def keyPressEvent(self, event):
        key = event.key()
        mods = event.modifiers()
        if key == Qt.Key_Escape:
            if self.go_back():
                return
            event.accept()
            return
        if mods == Qt.ControlModifier:
            if key in (Qt.Key_1, Qt.Key_2, Qt.Key_3):
                self.switch_tab(key - Qt.Key_1)
                return
            if key == Qt.Key_F:
                self.switch_tab(0)
                self.home_page._open_search()
                return
        super().keyPressEvent(event)

    # ------------------------------------------------------------ 原生贴边（仿任务管理器）
    def showEvent(self, event):
        super().showEvent(event)
        self._apply_native_frame()

    def _apply_native_frame(self):
        """无边框窗补回 WS_THICKFRAME / WS_MAXIMIZEBOX。

        Windows 只对「可调大小的顶层窗口」开放 Aero 贴边（拖到边缘分屏、Win+方向键、
        下拉标题栏还原、双击标题栏最大化）。Qt 的 FramelessWindowHint 会把这些位全清掉，
        所以这里手工补回；边框本身由 WM_NCCALCSIZE 归零隐藏。
        """
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes
            u = ctypes.windll.user32
            u.GetWindowLongPtrW.restype = ctypes.c_longlong
            u.GetWindowLongPtrW.argtypes = (ctypes.c_void_p, ctypes.c_int)
            u.SetWindowLongPtrW.restype = ctypes.c_longlong
            u.SetWindowLongPtrW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_longlong)
            u.SetWindowPos.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint)
            hwnd = ctypes.c_void_p(int(self.winId()))
            GWL_STYLE = -16
            want = 0x00040000 | 0x00010000 | 0x00020000 | 0x00080000
            style = u.GetWindowLongPtrW(hwnd, GWL_STYLE)
            if (style & want) != want:
                u.SetWindowLongPtrW(hwnd, GWL_STYLE, style | want)
                u.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
        except Exception:                              # noqa: BLE001
            pass

    # ------------------------------------------------------------ 原生命中测试（Aero 贴边停靠）
    def _in_title_buttons(self, global_pt) -> bool:
        for b in (self.btn_min, self.btn_max, self.btn_close):
            top_left = b.mapToGlobal(b.rect().topLeft())
            if QRect(top_left, b.size()).contains(global_pt):
                return True
        return False

    def nativeEvent(self, eventType, message):
        """Windows 原生命中测试：标题栏=HTCAPTION（原生拖动+Aero贴边停靠+双击最大化），
        窗口边缘=原生缩放。贴边停靠必须走原生消息，Qt 的 startSystemMove 不支持。"""
        try:
            # QWidget 传的是 str，QWindow 传的是 bytes；对 str 调 bytes() 会抛 TypeError，
            # 被下面的 except 吞掉 → 原生命中测试从未生效（贴边停靠因此失效）
            is_win = (eventType == "windows_generic_MSG"
                      or eventType == b"windows_generic_MSG")
            if not is_win:
                return False, 0
            import ctypes

            class MSG(ctypes.Structure):
                _fields_ = [
                    ("hwnd", ctypes.c_void_p),
                    ("message", ctypes.c_uint),
                    ("wParam", ctypes.c_size_t),
                    ("lParam", ctypes.c_longlong),
                    ("time", ctypes.c_uint),
                    ("pt_x", ctypes.c_long),
                    ("pt_y", ctypes.c_long),
                ]

            msg = MSG.from_address(int(message))

            # 客户区铺满整窗：WS_THICKFRAME 带来的系统边框不占位（最大化时裁回工作区，
            # 否则窗口会被系统撑出屏幕、盖住任务栏）
            if msg.message == 0x0083:                  # WM_NCCALCSIZE
                # 客户区 = 窗口矩形：正常态得到无边框，最大化时窗口矩形正好是工作区
                # （任务栏不被盖住，已实测 2560x1392），不需要再裁
                return True, 0

            WM_NCHITTEST = 0x0084
            if msg.message != WM_NCHITTEST or msg.wParam != 0:
                return False, 0

            # lParam = 屏幕坐标（物理像素）→ Qt 逻辑坐标
            px = ctypes.c_short(msg.lParam & 0xFFFF).value
            py = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
            ratio = self.devicePixelRatioF()
            if ratio and abs(ratio - 1.0) > 1e-6:
                px, py = int(px / ratio), int(py / ratio)
            gp = QPoint(px, py)
            local = self.mapFromGlobal(gp)
            x, y = local.x(), local.y()

            # 命中区常量
            HTCLIENT, HTCAPTION = 1, 2
            HTLEFT, HTRIGHT, HTTOP, HTBOTTOM = 10, 11, 12, 13
            HTTL, HTTR, HTBL, HTBR = 14, 15, 16, 17

            if self._in_title_buttons(gp):
                return True, HTCLIENT

            if self.isMaximized():
                if 0 <= y <= CONTENT_TOP:
                    return True, HTCAPTION
                return True, HTCLIENT

            m = 8
            if x <= m and y <= m:
                return True, HTTL
            if x >= self.width() - m and y <= m:
                return True, HTTR
            if x <= m and y >= self.height() - m:
                return True, HTBL
            if x >= self.width() - m and y >= self.height() - m:
                return True, HTBR
            if x <= m:
                return True, HTLEFT
            if x >= self.width() - m:
                return True, HTRIGHT
            if y <= m:
                return True, HTTOP
            if y >= self.height() - m:
                return True, HTBOTTOM
            # 标题栏空白 → 原生移动 + Aero 贴边停靠 + 双击最大化
            if 0 <= y <= CONTENT_TOP:
                return True, HTCAPTION
            return True, HTCLIENT
        except Exception:                              # noqa: BLE001
            return False, 0

    def mousePressEvent(self, event):
        # 鼠标侧键（返回键）与 ESC 同语义；拖动/缩放走原生 WM_NCHITTEST，不再自己实现
        if event.button() == Qt.BackButton:
            self.go_back()
            return

    def _toggle_max(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        radius = 0.0 if self.isMaximized() else 16.0
        path = QPainterPath()
        path.addRoundedRect(r, radius, radius)
        p.setPen(QPen(QColor(25, 35, 60, 26), 1))
        if getattr(self, "home_active", False):
            from app.theme import home_gradient
            p.setBrush(home_gradient(r))
        else:
            p.setBrush(QColor(C.BG))
        p.drawPath(path)

    @staticmethod
    def _make_icon() -> QIcon:
        """窗口/任务栏/托盘图标：用 assets/mi_home_rounded.png（官方图标 + 大圆角）

        必须补 16/24/32 这些小尺寸。只给一张 512×512 的图时，Windows 托盘
        拿不到合适尺寸，图标会被 Explorer 静默丢掉（实测：同一台机器上
        多尺寸 QIcon 的托盘图标能显示，单尺寸的看不到）。
        """
        base = (Path(getattr(sys, "_MEIPASS", "")) if getattr(sys, "frozen", False)
                else Path(__file__).resolve().parent)
        src = Path(__file__).resolve().parent
        for name in ("mi_home_rounded.png", "mi_home_512.png"):
            for root in (base, src):
                cand = root / "assets" / name
                if cand.exists():
                    big = QPixmap(str(cand))
                    if big.isNull():
                        break
                    icon = QIcon()
                    for size in (16, 24, 32, 48, 64, 128, 256):
                        icon.addPixmap(big.scaled(size, size, Qt.KeepAspectRatio,
                                                  Qt.SmoothTransformation))
                    return icon
        # 兜底：assets 没打进包时 QIcon(str(...)) 会返回空图标，而空图标的
        # QSystemTrayIcon 根本不会调 Shell_NotifyIcon（托盘直接消失）。
        # 用图标库里画出来的图兜底，保证托盘永远有图。
        fallback = icons.pixmap("home", C.ACCENT, 256)
        if fallback is not None and not fallback.isNull():
            icon = QIcon()
            for size in (16, 24, 32, 48, 64, 128, 256):
                icon.addPixmap(fallback.scaled(size, size, Qt.KeepAspectRatio,
                                               Qt.SmoothTransformation))
            return icon
        return QIcon(str(src / "assets" / "app.ico"))

    # ------------------------------------------------------------ 导航 API
    def _open_login_sheet(self, mode: str = "qr"):
        """空态页的登录按钮 → 扫码 / 账号密码 各自的登录面板"""
        self.profile_page._cloud_sheet(mode)

    def _root_index(self, index: int) -> int:
        """未登录时首页让位给登录引导页（仍是第 0 个 Tab）"""
        if index == 0 and not self.cloud_ok:
            return len(self.stack.root_pages) - 1
        return index

    def _on_tab(self, index: int):
        while self.stack.stack:
            self.stack.pop()
        self.stack.switch_root(self._root_index(index))
        self._update_chrome()

    def switch_tab(self, index: int):
        while self.stack.stack:
            self.stack.pop()
        self.tabbar.set_current(index)
        self.stack.switch_root(self._root_index(index))
        self._update_chrome()

    def push_page(self, page):
        self.stack.push(page)
        tween(self.tabbar.y(), self.body.height(), 280,
              easing=QEasingCurve.OutCubic,
              on_update=lambda v: self.tabbar.move(self.tabbar.x(), int(v)),
              parent=self)
        self._update_chrome()
        if hasattr(page, "on_enter"):
            page.on_enter()

    def pop_page(self):
        if self.stack.pop():
            tween(self.tabbar.y(), self.body.height() - TAB_HEIGHT, 220,
                  easing=QEasingCurve.OutCubic,
                  on_update=lambda v: self.tabbar.move(self.tabbar.x(), int(v)),
                  parent=self)
            self._update_chrome()

    def push_device(self, device_id: str):
        from app.pages.device_base import open_device_page
        open_device_page(self, device_id)

    # ------------------------------------------------------------ 浮层 API
    def show_toast(self, message: str):
        Toast(self, message)

    def open_sheet(self, content: QWidget, title: str = "") -> BottomSheet:
        return BottomSheet(self, content, title)

    def close_sheet(self):
        for child in self.findChildren(BottomSheet):
            child.close_sheet()


# ================================================================ 截图验收
def capture_shots(win: MainWindow, out_dir: str = "shots"):
    base = (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parent)
    out = base / out_dir
    out.mkdir(exist_ok=True)
    steps: list[tuple[str, object]] = [
        ("01_home", lambda: win.switch_tab(0)),
        ("02_automation", lambda: win.switch_tab(1)),
        ("03_profile", lambda: win.switch_tab(2)),
    ]
    from app.core.models import DeviceKind
    from app.pages.device_base import device_page_class
    wanted = [DeviceKind.LIGHT, DeviceKind.AC, DeviceKind.VACUUM,
              DeviceKind.PURIFIER, DeviceKind.HUMIDIFIER, DeviceKind.FAN,
              DeviceKind.CURTAIN, DeviceKind.PLUG, DeviceKind.SENSOR,
              DeviceKind.LOCK]
    for kind in wanted:
        dev = next((d for d in win.store.devices.values() if d.kind == kind), None)
        if dev is None:
            continue
        page_cls = device_page_class(kind)

        def make(cls=page_cls, dev_id=dev.id):
            def _open():
                win.push_page(cls(win, dev_id))
            return _open
        steps.append((f"10_device_{kind.value}", make()))

    def run_step(i: int):
        if i >= len(steps):
            QApplication.instance().quit()
            return
        name, action = steps[i]
        if name.startswith("10_"):
            win.pop_page()
        action()
        QTimer.singleShot(1500, lambda n=name: win.grab().save(str(out / f"{n}.png")))
        QTimer.singleShot(1900, lambda: run_step(i + 1))

    run_step(0)


def debug_login_flow(win: MainWindow):
    """--debug-login：打开登录面板、记录事件流与按钮命中矩形，供真实点击测试"""
    import json

    EVENT_LOG = Path.home() / ".mihome_desktop" / "app_event.log"

    def log_event(text: str):
        try:
            with EVENT_LOG.open("a", encoding="utf-8") as f:
                f.write(f"[{time.strftime('%H:%M:%S')}] {text}\n")
        except Exception:                              # noqa: BLE001
            pass

    from PySide6.QtCore import QEvent, QObject

    class EventSpy(QObject):
        def eventFilter(self, obj, event):
            t = event.type()
            name = obj.__class__.__name__
            if t == QEvent.MouseButtonPress or t == QEvent.MouseButtonRelease:
                label = getattr(obj, "_text", getattr(obj, "_name", ""))
                log_event(f"{name}({label}) {'PRESS' if t == QEvent.MouseButtonPress else 'RELEASE'}")
            return False

    spy = EventSpy(win)
    QApplication.instance().installEventFilter(spy)

    win.move(40, 40)
    win.raise_()
    win.activateWindow()

    QTimer.singleShot(1200, lambda: win.profile_page._cloud_sheet())

    def _dump():
        edits = win.findChildren(QLineEdit)
        if edits:
            edits[0].setText("13800000000")
            edits[1].setText("WrongPass123")
        info = {"window_pos": [win.x(), win.y(), win.width(), win.height()]}
        for b in win.findChildren(QWidget):
            if b.__class__.__name__ == "PressButton":
                g = b.mapToGlobal(b.rect().topLeft())
                info[getattr(b, "_text", "?")] = {"x": g.x(), "y": g.y(),
                                                  "w": b.width(), "h": b.height()}
        info["status_before"] = win._cloud_status_label.text() if getattr(
            win, "_cloud_status_label", None) else "(none)"
        Path.home().joinpath(".mihome_desktop", "debug_geom.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    QTimer.singleShot(1800, _dump)

    def _result():
        res = {"status_after": win._cloud_status_label.text() if getattr(
            win, "_cloud_status_label", None) else "(none)"}
        Path.home().joinpath(".mihome_desktop", "debug_result.json").write_text(
            json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        QApplication.instance().quit()
    QTimer.singleShot(11000, _result)


SINGLE_KEY = "mihome-desktop-single-instance"


def claim_single_instance() -> bool:
    """能连上已有实例，说明它已经在跑：通知它显形，自己退出"""
    sock = QLocalSocket()
    sock.connectToServer(SINGLE_KEY)
    if sock.waitForConnected(500):
        sock.write(b"show\n")
        sock.waitForBytesWritten(500)
        sock.disconnectFromServer()
        return False
    # 上次崩溃留下的死 socket 会挡住新实例
    QLocalServer.removeServer(SINGLE_KEY)
    return True


def serve_single_instance(win) -> QLocalServer | None:
    """监听后续启动：收到就把窗口唤回来，而不是再起一份"""
    srv = QLocalServer(win)
    if not srv.listen(SINGLE_KEY):
        return None

    def _on_conn():
        conn = srv.nextPendingConnection()
        if conn is None:
            return
        conn.disconnected.connect(conn.deleteLater)
        QTimer.singleShot(0, win._restore_from_tray)

    srv.newConnection.connect(_on_conn)
    return srv


def main():
    install_error_logger()
    from app.cloud.mi_cloud import log as _clog
    _clog(f"app start, frozen={getattr(sys, 'frozen', False)}, argv={sys.argv[1:]}")
    # QtWebEngine 需在 QApplication 创建前导入（应用内登录用）
    try:
        import PySide6.QtWebEngineWidgets  # noqa: F401
    except Exception as exc:                          # noqa: BLE001
        _clog(f"QtWebEngine import failed: {exc!r}")
    app = QApplication(sys.argv)
    # 关窗只是隐藏到托盘，不能因为最后一个窗口消失就退出
    app.setQuitOnLastWindowClosed(False)
    app.setFont(font(12))
    app.setStyleSheet("""
        QWidget{font-family:'Microsoft YaHei UI';}
        QToolTip{background:#20242B;color:white;border:none;padding:6px 10px;
                 border-radius:8px;font-size:12px;}
    """)
    # 单实例：第二次启动只把已有窗口唤回来，不再起一份。
    # 多开会让托盘里堆出好几个一模一样的图标，还会抢同一个 QSettings。
    if not claim_single_instance():
        _clog("another instance is running, handing over and exiting")
        return
    win = MainWindow()
    serve_single_instance(win)
    # 开机自启：直接进托盘，不弹窗口打扰用户。
    # 托盘不可用时必须退回来显示窗口，否则用户既看不到也没法唤出。
    tray_ok = getattr(win, "tray", None) is not None and win.tray.isVisible()
    if "--autostart" in sys.argv and tray_ok:
        _clog("autostart: starting hidden in tray")
    else:
        win.show()
    if "--shots" in sys.argv:
        QTimer.singleShot(900, lambda: capture_shots(win))
    if "--debug-login" in sys.argv:
        debug_login_flow(win)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()


