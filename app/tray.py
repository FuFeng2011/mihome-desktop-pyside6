# -*- coding: utf-8 -*-
"""系统托盘与关闭行为

关闭窗口时不直接退出：弹窗让用户选「最小化到托盘」还是「退出」，
选择可以记住（存 QSettings）。托盘图标常驻，单击显示/隐藏，右键给菜单。
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QSettings, QTimer, Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel,
                               QMenu, QSystemTrayIcon, QVBoxLayout, QWidget)

from . import icons
from .anim import EASE_OUT, tween
from .core.models import POWERABLE_KINDS
from .theme import C, bold, font
from .widgets.basic import PressButton

ORG = "MiHomeDesktop"
APP = "MiHomeDesktop"

CLOSE_ASK = "close/ask"            # True=每次询问，False=直接按 close/action 处理
CLOSE_ACTION = "close/action"      # "tray" 或 "quit"


def _settings() -> QSettings:
    return QSettings(ORG, APP)


_MENU_QSS = f"""
    QMenu{{background:#FFFFFF;border:1px solid rgba(0,0,0,0.08);
           border-radius:12px;padding:6px;}}
    QMenu::item{{padding:8px 26px 8px 12px;border-radius:8px;
                 color:{C.TEXT};font-size:13px;}}
    QMenu::item:selected{{background:rgba(52,120,246,0.10);}}
    QMenu::item:disabled{{color:{C.TEXT_3};}}
    QMenu::item:checked{{color:{C.ACCENT};font-weight:600;}}
    QMenu::indicator{{width:14px;height:14px;margin-left:6px;
                      border-radius:7px;}}
    QMenu::indicator:checked{{background:{C.ACCENT};}}
    QMenu::indicator:unchecked{{background:#E4E7EC;}}
    QMenu::separator{{height:1px;background:rgba(0,0,0,0.07);
                      margin:6px 8px;}}
"""


class TaskbarWatchdog(QWidget):
    """监听 Explorer 广播的 TaskbarCreated，重挂托盘图标。

    Explorer 崩溃/重启后，所有已有托盘图标句柄都失效，Qt 不会自动重新注册，
    图标就永久消失（只在重启 explorer 后复现）。这里建一个隐藏的原生窗口收
    这条广播消息，收到后把图标 hide→show 一遍即可重新注册。
    """

    def __init__(self, tray):
        super().__init__(None)
        self._tray = tray
        self._msg_id = 0
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32
            self._msg_id = u.RegisterWindowMessageW("TaskbarCreated")
            self._hwnd = int(self.winId())
            # 用 SetWindowLongPtr 换掉窗口过程会踩到 Qt 的绘制/事件循环，
            # 改用 QWidget 的原生事件钩子——但 QWidget 拿不到广播消息，
            # 所以这里挂一个 Qt 侧的原生事件过滤器窗口。
            self._proc = wintypes.WNDPROC(self._wndproc)
            GWLP_WNDPROC = -4
            u.SetWindowLongPtrW.restype = ctypes.c_void_p
            u.SetWindowLongPtrW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
            u.CallWindowProcW.restype = ctypes.c_void_p
            u.CallWindowProcW.argtypes = (ctypes.c_void_p, ctypes.c_void_p,
                                          wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            u.DefWindowProcW.restype = ctypes.c_void_p
            u.DefWindowProcW.argtypes = (ctypes.c_void_p, wintypes.UINT,
                                         wintypes.WPARAM, wintypes.LPARAM)
            self._old_proc = u.SetWindowLongPtrW(
                ctypes.c_void_p(self._hwnd), GWLP_WNDPROC,
                ctypes.cast(self._proc, ctypes.c_void_p))
        except Exception:                              # noqa: BLE001
            self._msg_id = 0

    def _wndproc(self, hwnd, msg, wparam, lparam):
        import ctypes
        u = ctypes.windll.user32
        try:
            if self._msg_id and msg == self._msg_id:
                QTimer.singleShot(0, self._reattach)
        except Exception:                              # noqa: BLE001
            pass
        return u.CallWindowProcW(ctypes.c_void_p(self._old_proc),
                                 ctypes.c_void_p(int(hwnd)), msg, wparam, lparam)

    def _reattach(self):
        try:
            self._tray.hide()
            self._tray.show()
        except Exception:                              # noqa: BLE001
            pass


class TrayIcon(QSystemTrayIcon):
    """托盘图标：单击切换窗口显隐，右键出菜单"""

    toggle_requested = Signal()
    show_requested = Signal()
    room_requested = Signal(str)
    sync_requested = Signal()
    settings_requested = Signal()
    quit_requested = Signal()

    def __init__(self, win, parent=None):
        # 父对象留 None：挂到主窗口上时，Windows 会把这个托盘图标绑到主窗口的
        # 顶层句柄，Explorer 有时不认（实测同一台机器上无父对象的探针能显示、
        # 有父对象的米家看不到）。退出时由 quit_app() 显式 hide()，不需要 Qt 托管。
        super().__init__(None)
        self._win = win
        self.setIcon(win.windowIcon())
        self.setToolTip("米家桌面版")
        self.activated.connect(self._on_activated)
        self.setContextMenu(self._build_menu())
        self._watchdog = TaskbarWatchdog(self)

    def _build_menu(self) -> QMenu:
        menu = QMenu()
        menu.setStyleSheet(_MENU_QSS)
        self._fill(menu)
        # 房间会随云端同步增删，右键展开时重填一遍，避免拿到旧列表
        menu.aboutToShow.connect(lambda m=menu: self._prepare(m))
        return menu

    def _prepare(self, menu: QMenu):
        self._fill(menu)
        self._popup_fade(menu)

    @staticmethod
    def _popup_fade(menu: QMenu):
        """菜单弹出淡入：QMenu 是顶层 popup，只能走 windowOpacity。

        带兜底：130ms 后无论动画是否跑完都强制回到不透明，
        绝不让菜单卡在半透明或全透明。
        """
        try:
            menu.setWindowOpacity(0.0)
            tween(0.0, 1.0, 130, EASE_OUT,
                  on_update=menu.setWindowOpacity, parent=menu)

            def _ensure():
                try:
                    if menu.windowOpacity() < 0.99:
                        menu.setWindowOpacity(1.0)
                except RuntimeError:
                    pass
            QTimer.singleShot(260, _ensure)
        except RuntimeError:
            pass

    def _fill(self, menu: QMenu):
        """菜单内容：显示主界面 | 房间… | 立即同步 | 设置 | 退出"""
        menu.clear()

        act_show = menu.addAction("显示主界面")
        act_show.triggered.connect(self.show_requested.emit)

        menu.addSeparator()
        if not self._logged_in():
            # 会话过期时 state.json 里的缓存设备还在，但根本没有 token 能下发，
            # 列出来点了也是白点 → 直接说未登录，别拿缓存冒充在线
            off = menu.addAction("未登录")
            off.setEnabled(False)
        else:
            rooms = self._rooms()
            if rooms:
                for name in rooms:
                    self._fill_room(menu.addMenu(name), name)
            else:
                empty = menu.addAction("暂无设备")
                empty.setEnabled(False)

        menu.addSeparator()
        act_sync = menu.addAction("立即同步")
        act_sync.triggered.connect(self.sync_requested.emit)

        menu.addSeparator()
        act_settings = menu.addAction("设置")
        act_settings.triggered.connect(self.settings_requested.emit)

        menu.addSeparator()
        act_quit = menu.addAction("退出")
        act_quit.triggered.connect(self.quit_requested.emit)

    def _fill_room(self, sub: QMenu, room: str):
        """房间子菜单：查看房间 + 可直接开关的设备（开/关视觉不同）"""
        sub.setStyleSheet(_MENU_QSS)
        sub.aboutToShow.connect(lambda m=sub: self._popup_fade(m))
        act_open = sub.addAction(f"查看{room}")
        act_open.triggered.connect(
            lambda _checked=False, r=room: self.room_requested.emit(r))

        devices = self._room_devices(room)
        sub.addSeparator()
        if not devices:
            empty = sub.addAction("暂无可控设备")
            empty.setEnabled(False)
            return
        for d in devices:
            on = d.powered
            act = sub.addAction(d.name)
            act.setCheckable(True)
            act.setChecked(on)
            act.setIcon(icons.icon(d.icon_name, d.tint if on else C.TEXT_3, 16))
            if not d.online:
                act.setEnabled(False)
                act.setText(f"{d.name}（离线）")
                continue
            # 先 setChecked 再连信号，否则初始化就会触发一次开关
            act.toggled.connect(
                lambda checked, did=d.id: self._toggle(did, checked))

    def _toggle(self, device_id: str, on: bool):
        try:
            d = self._win.store.device(device_id)
            if d is not None and bool(d.powered) != bool(on):
                self._win.store.toggle_power(device_id)
        except Exception:                              # noqa: BLE001
            pass

    def _room_devices(self, room: str) -> list:
        """房间里能点开关的设备；传感器/门锁这类只读的不列"""
        try:
            store = self._win.store
            ds = [d for d in store.devices_by_room(room) if d.kind in POWERABLE_KINDS]
            return store.sort_key(ds)
        except Exception:                              # noqa: BLE001
            return []

    def _logged_in(self) -> bool:
        """有没有可用的云端会话

        Store 会把 state.json 里的设备无条件读回内存，会话过期时这些缓存还在，
        但它们一个控制指令都发不出去。托盘照着 Store 列房间，就会出现
        「主窗显示登录引导页、托盘却有六个房间」的自相矛盾。
        """
        bridge = getattr(self._win, "bridge", None)
        if bridge is None:
            return True                    # 没有云功能（开发/演示）：本地数据即全部
        try:
            return bool(bridge.logged_in)
        except Exception:                              # noqa: BLE001
            return True

    def _rooms(self) -> list[str]:
        """当前有设备的房间"""
        try:
            return list(self._win.store.rooms_with_devices())
        except Exception:                              # noqa: BLE001
            return []

    def refresh_menu(self):
        """重建菜单（设备/房间变化后调用）"""
        self.setContextMenu(self._build_menu())

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.toggle_requested.emit()

    def show_message(self, title: str, text: str):
        if QSystemTrayIcon.supportsMessages():
            self.showMessage(title, text, self.icon(), 4000)


# ---------------------------------------------------------------- 关闭询问面板
class CloseChoiceSheet(QWidget):
    """关闭时问一次：继续后台运行（隐藏到托盘） / 退出"""

    choice_made = Signal(str)       # "tray" / "quit"

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)

        title = QLabel("关闭米家桌面版？")
        title.setFont(bold(15))
        title.setStyleSheet(f"color:{C.TEXT}")
        lay.addWidget(title)

        desc = QLabel("关闭后可以留在后台，设备状态继续每 15 秒同步一次。")
        desc.setFont(font(12))
        desc.setStyleSheet(f"color:{C.TEXT_2}")
        desc.setWordWrap(True)
        lay.addWidget(desc)

        hint = QLabel("在托盘图标上单击或右键，可以随时唤回窗口或退出。"
                      "Win11 默认把图标收进右下角「^」里。")
        hint.setFont(font(11))
        hint.setStyleSheet(f"color:{C.TEXT_3}")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        note = QLabel("选过一次就记住了，下次关闭不再询问。"
                      "想改回每次询问，在「我的 → 通用设置 → 关闭窗口时」里选。")
        note.setFont(font(11))
        note.setStyleSheet(f"color:{C.TEXT_3}")
        note.setWordWrap(True)
        lay.addWidget(note)

        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        tray_btn = PressButton("后台运行", bg=C.ACCENT, fg="#FFFFFF",
                               height=46, icon_name="tray")
        quit_btn = PressButton("退出", bg="#FFFFFF", fg="#D9534F",
                               outline=True, height=46, icon_name="exit")
        rl.addWidget(tray_btn, 1)
        rl.addWidget(quit_btn, 1)
        lay.addWidget(row)

        def commit(action: str):
            # 选过就记住：动作与「不再询问」一起写盘。
            # 以前只在勾了「以后不再询问」时才写 CLOSE_ASK，等于这个勾选框是
            # 唯一的记忆开关；用户每次点「后台运行」都被再问一遍，尤其在换版本
            # 之后第一次关闭时格外显眼。选择本身就是意图，不需要再确认一次。
            s = _settings()
            s.setValue(CLOSE_ACTION, action)
            s.setValue(CLOSE_ASK, False)
            s.sync()
            self.choice_made.emit(action)

        tray_btn.clicked.connect(lambda: commit("tray"))
        quit_btn.clicked.connect(lambda: commit("quit"))


def should_ask() -> bool:
    return _settings().value(CLOSE_ASK, True, type=bool)


def describe() -> str:
    """设置里那一行该显示什么：三态合一，别拆成两行让人对着看。"""
    if should_ask():
        return "每次询问"
    return "留在后台" if remembered_action() == "tray" else "直接退出"


def set_ask(ask: bool) -> None:
    """「我的 → 通用设置 → 关闭时询问」用：改回每次询问"""
    s = _settings()
    s.setValue(CLOSE_ASK, bool(ask))
    s.sync()


def set_action(action: str) -> None:
    """「我的 → 通用设置 → 关闭窗口时」用：设定不问之后默认做什么"""
    s = _settings()
    s.setValue(CLOSE_ACTION, action if action in ("tray", "quit") else "tray")
    s.sync()


def remembered_action() -> str:
    action = str(_settings().value(CLOSE_ACTION, "tray"))
    return action if action in ("tray", "quit") else "tray"


def ask_user(win) -> None:
    """弹出关闭选择。win 需提供 open_sheet(content, title)"""
    sheet = CloseChoiceSheet()
    win.open_sheet(sheet, "关闭")
    sheet.choice_made.connect(lambda action: _apply_close(win, action))
    win._close_sheet = sheet


def _apply_close(win, action: str):
    try:
        win.close_sheet()
    except Exception:                                  # noqa: BLE001
        pass
    apply_action(win, action)


def apply_action(win, action: str):
    if action == "quit":
        quit_app(win)
    else:
        hide_to_tray(win)


def hide_to_tray(win):
    win.hide()
    tray = getattr(win, "tray", None)
    if tray is None or not tray.isVisible():
        return
    # 只在第一次这么提示，之后用户已经知道它在哪了
    s = _settings()
    if s.value("tray/hinted", False, type=bool):
        return
    s.setValue("tray/hinted", True)
    s.sync()
    tray.show_message(
        "米家桌面版仍在后台运行",
        "设备状态继续每 15 秒同步。图标可能在右下角「^」折叠区里，"
        "点开即可唤回窗口。")


def quit_app(win):
    """退出：停掉轮询与定时器，避免残留线程"""
    try:
        bridge = getattr(win, "bridge", None)
        if bridge is not None:
            bridge.stop()
    except Exception:                                  # noqa: BLE001
        pass
    tray = getattr(win, "tray", None)
    if tray is not None:
        tray.hide()
    QApplication.instance().quit()
