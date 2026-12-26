# -*- coding: utf-8 -*-
"""应用内登录：内置浏览器打开小米官方登录页，完成登录/安全验证后捕获会话凭证

优点：官方页面原生支持短信/扫码/人机验证，任何账号策略都能走通；
     凭证从会话 Cookie 直接获取（含 HttpOnly），不依赖逆向协议细节。
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from .. import theme
from ..theme import C, bold, font
from ..cloud.mi_cloud import log

LOGIN_URL = "https://account.xiaomi.com/pass/serviceLogin?sid=xiaomiio"

# 页面注入脚本：截获登录接口响应中的 ssecurity（SPA 收到后只存在内存里）
_CAPTURE_JS = """
(function() {
    try {
        function save(obj) {
            try {
                var s = JSON.stringify(obj);
                if (s && s.indexOf('ssecurity') >= 0) {
                    var m = s.match(/"ssecurity"\\s*:\\s*"([^"]+)"/);
                    if (m && m[1] && m[1].length > 4) {
                        localStorage.setItem('__mi_ssecurity', m[1]);
                        try { sessionStorage.setItem('__mi_ssecurity', m[1]); } catch (e) {}
                    }
                }
            } catch (e) {}
        }
        var of = window.fetch;
        if (of) {
            window.fetch = function() {
                return of.apply(this, arguments).then(function(resp) {
                    try {
                        var c = resp.clone();
                        c.json().then(save).catch(function(){});
                    } catch (e) {}
                    return resp;
                });
            };
        }
        var ox = XMLHttpRequest.prototype.open;
        var os = XMLHttpRequest.prototype.send;
        XMLHttpRequest.prototype.open = function() { return ox.apply(this, arguments); };
        XMLHttpRequest.prototype.send = function() {
            var self = this;
            self.addEventListener('load', function() {
                try {
                    var t = self.responseText;
                    if (t && t.indexOf('ssecurity') >= 0) {
                        save(JSON.parse(t));
                    }
                } catch (e) {}
            });
            return os.apply(this, arguments);
        };
    } catch (e) {}
})();
"""

try:
    from PySide6.QtWebEngineCore import (QWebEngineCookieStore, QWebEnginePage,
                                         QWebEngineProfile)
    from PySide6.QtWebEngineWidgets import QWebEngineView
    WEB_OK = True
except Exception:                                  # noqa: BLE001
    WEB_OK = False


class WebLoginWindow(QWidget):
    """独立登录窗口"""
    sessionAcquired = Signal(str, str, str, str)  # serviceToken, userId, passToken, ssecurity
    closed = Signal()

    def __init__(self, parent=None, login_url: str = ""):
        super().__init__(parent, Qt.Window | Qt.WindowCloseButtonHint)
        self.setWindowTitle("登录小米账号 · 支持安全验证")
        self._login_url = login_url or LOGIN_URL
        self.resize(520, 760)
        self.setMinimumSize(440, 620)
        self.setStyleSheet("background:#F1F3F6;")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QWidget()
        head.setFixedHeight(96)
        head.setStyleSheet("background:#FFFFFF;")
        hl = QVBoxLayout(head)
        hl.setContentsMargins(24, 16, 24, 12)
        hl.setSpacing(4)
        t = QLabel("登录小米账号")
        t.setFont(bold(18))
        t.setStyleSheet(f"color:{C.TEXT}")
        self.status = QLabel("请在下方页面完成登录；如账号开启了安全验证，"
                             "按页面提示完成即可，登录成功后本窗口自动关闭")
        self.status.setFont(font(11.5))
        self.status.setStyleSheet(f"color:{C.TEXT_2}")
        self.status.setWordWrap(True)
        hl.addWidget(t)
        hl.addWidget(self.status)
        root.addWidget(head)

        self._cookies: dict[tuple[str, str], str] = {}
        self._done = False

        if WEB_OK:
            # 每次使用全新隔离会话（不落盘、无残留 Cookie），避免旧令牌造成"假登录成功"
            self.profile = QWebEngineProfile(self)
            self.view = QWebEngineView(self)
            self.page = QWebEnginePage(self.profile, self.view)
            self.view.setPage(self.page)
            root.addWidget(self.view, 1)

            # 注入响应捕获脚本（每个文档创建时执行）
            from PySide6.QtWebEngineCore import QWebEngineScript
            script = QWebEngineScript()
            script.setName("mi-ssecurity-capture")
            script.setSourceCode(_CAPTURE_JS)
            script.setInjectionPoint(QWebEngineScript.DocumentCreation)
            script.setWorldId(QWebEngineScript.MainWorld)
            script.setRunsOnSubFrames(True)
            self.profile.scripts().insert(script)

            self.profile.cookieStore().cookieAdded.connect(self._on_cookie)
            self.view.urlChanged.connect(self._on_url)
            self.view.load(QUrl(self._login_url))
            log("web-login: window opened")
        else:
            tip = QLabel("当前环境缺少 WebEngine 组件，无法使用应用内登录。\n"
                         "请改用账号密码登录。")
            tip.setFont(font(12))
            tip.setStyleSheet(f"color:{C.RED}")
            tip.setAlignment(Qt.AlignCenter)
            root.addWidget(tip, 1)

        foot = QWidget()
        foot.setFixedHeight(60)
        foot.setStyleSheet("background:#FFFFFF;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(24, 10, 24, 10)
        retry = QPushButton("刷新页面")
        retry.setFixedHeight(38)
        retry.setStyleSheet("""
            QPushButton{background:#EFF1F5;border:none;border-radius:12px;
                        padding:0 18px;font-size:12.5px;color:#17191E;}
            QPushButton:hover{background:#E4E8EE;}
        """)
        retry.clicked.connect(self._reload)
        cancel = QPushButton("关闭")
        cancel.setFixedHeight(38)
        cancel.setStyleSheet("""
            QPushButton{background:#EFF1F5;border:none;border-radius:12px;
                        padding:0 18px;font-size:12.5px;color:#79808A;}
            QPushButton:hover{background:#E4E8EE;}
        """)
        cancel.clicked.connect(self.close)
        fl.addWidget(retry)
        fl.addStretch()
        fl.addWidget(cancel)
        root.addWidget(foot)

    # ------------------------------------------------------------ 浏览器事件
    def _reload(self):
        if WEB_OK:
            self.view.load(QUrl(self._login_url))

    def _on_url(self, url: QUrl):
        u = url.toString()
        if url.host() == "sts.api.io.mi.com":
            self.status.setText("登录成功，正在获取会话凭证…")
            log(f"web-login: hit sts url {u[:90]}")
            # sts 响应体可能包含 ssecurity，尽力捕获
            self.view.page().toPlainText(self._on_sts_text)

    def _on_sts_text(self, text: str):
        import re
        m = re.search(r"ssecurity[\"'\s:=]+([A-Za-z0-9+/=]{8,})", text or "")
        if m:
            self._ssecurity = m.group(1)
            log("web-login: ssecurity captured from sts body")
        self._try_finish()

    def _on_cookie(self, cookie):
        try:
            name = bytes(cookie.name()).decode("utf-8", "ignore")
            value = bytes(cookie.value()).decode("utf-8", "ignore")
            domain = cookie.domain() or ""
        except Exception:                              # noqa: BLE001
            return
        self._cookies[(domain, name)] = value
        if name == "serviceToken" and "io.mi.com" in domain and value:
            self._try_finish()

    def _try_finish(self):
        if self._done or getattr(self, "_finishing", False):
            return
        token = ""
        user_id = ""
        pass_token = ""
        for (domain, name), value in self._cookies.items():
            if name == "serviceToken" and "io.mi.com" in domain:
                token = value
            elif name == "userId" and "io.mi.com" in domain:
                user_id = value
            elif name == "passToken":
                pass_token = value
        if not token:
            return
        self._finishing = True
        self._poll_count = 0
        self._pending = (token, user_id, pass_token)
        self._poll_ssecurity()

    def _poll_ssecurity(self):
        """等待注入脚本捕获的 ssecurity（localStorage/sessionStorage），最多约 15 秒"""
        if self._done:
            return
        token, user_id, pass_token = getattr(self, "_pending", ("", "", ""))

        def got(text):
            if self._done:
                return
            ssec = (text or "").strip().strip('"')
            if ssec:
                self._ssecurity = ssec
                self._emit_session(token, user_id, pass_token)
                return
            if getattr(self, "_ssecurity", ""):
                self._emit_session(token, user_id, pass_token)
                return
            self._poll_count = getattr(self, "_poll_count", 0) + 1
            if self._poll_count <= 6:
                # 抓 ssecurity 只是锦上添花：抓不到还有 passToken 兜底，
                # 别让用户干等（原来 25 次 = 15 秒）
                self.status.setText(f"已登录，正在获取安全密钥…（{self._poll_count}/6）")
                QTimer.singleShot(500, self._poll_ssecurity)
            else:
                log("web-login: ssecurity capture timed out, fallback to passToken")
                self.status.setText("已登录，正在补全会话…")
                self._emit_session(token, user_id, pass_token)

        try:
            self.view.page().runJavaScript(
                "localStorage.getItem('__mi_ssecurity') || "
                "sessionStorage.getItem('__mi_ssecurity') || ''", got)
        except Exception:                              # noqa: BLE001
            self._emit_session(token, user_id, pass_token)

    def _emit_session(self, token, user_id, pass_token):
        if self._done:
            return
        self._done = True
        self.status.setText("登录成功，正在同步设备…")
        ssec = getattr(self, "_ssecurity", "")
        log(f"web-login: session captured, userId={user_id}, "
            f"ssecurity={'ok' if ssec else 'missing'}")
        self.sessionAcquired.emit(token, user_id, pass_token, ssec)
        QTimer.singleShot(600, self.close)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)


def open_web_login(parent: QWidget, on_session,
                   login_url: str = "") -> WebLoginWindow | None:
    """打开应用内登录窗口；on_session(serviceToken, userId, passToken)

    login_url 传入 qr_start 返回的 loginUrl 时，页面直接是官方扫码授权页。
    """
    if not WEB_OK:
        log("web-login: WebEngine unavailable")
        return None
    win = WebLoginWindow(parent, login_url=login_url)
    win.sessionAcquired.connect(on_session)
    win.setAttribute(Qt.WA_DeleteOnClose, False)
    win.show()
    win.raise_()
    win.activateWindow()
    return win
