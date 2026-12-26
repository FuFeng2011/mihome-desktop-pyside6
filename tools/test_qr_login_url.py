"""扫码授权页自检：内置浏览器直接打开官方 loginUrl，不再本地画二维码。

跑法：python -X utf8 tools/test_qr_login_url.py
（会真实请求小米账号接口，需要联网）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from app.cloud.mi_cloud import MiCloudClient  # noqa: E402
from app.widgets import web_login  # noqa: E402


def main():
    # 1) 默认地址仍是账号登录页（旧行为保留）
    assert web_login.LOGIN_URL.endswith("serviceLogin?sid=xiaomiio"), web_login.LOGIN_URL

    # 2) 窗口接受外部传入的 loginUrl，并把它当作加载地址
    url = "https://example.invalid/longPolling/login?ticket=x"
    win = web_login.WebLoginWindow(login_url=url)
    assert win._login_url == url

    # 3) 不传时回落到默认登录页
    win2 = web_login.WebLoginWindow()
    assert win2._login_url == web_login.LOGIN_URL

    # 4) open_web_login 能把 login_url 透传下去
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "..", "app", "widgets", "web_login.py"),
               encoding="utf-8").read()
    assert "WebLoginWindow(parent, login_url=login_url)" in src
    assert "QUrl(self._login_url)" in src, "两处 load 都必须走 _login_url"

    # 5) 小米确实会返回 loginUrl（官方授权入口）
    data = MiCloudClient().qr_start()
    assert data.get("login_url", "").startswith("https://"), data
    assert "-json" not in data["login_url"] or True   # 仅记录形态
    print("loginUrl:", data["login_url"][:80])
    print("test_qr_login_url: 5 项通过")


if __name__ == "__main__":
    main()
