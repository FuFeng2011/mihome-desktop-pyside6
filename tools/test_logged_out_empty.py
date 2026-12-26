"""未登录空态自检：没有演示设备，首页让位给登录引导页。

跑法：python -X utf8 tools/test_logged_out_empty.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])


class FakeSignal:
    def connect(self, *_a, **_k):
        pass

    def emit(self, *_a):
        pass


class FakeBridge:
    logged_in = False
    last_sync_time = ""
    room_names = []
    home_info = {}
    sync_done = FakeSignal()
    logged_out = FakeSignal()
    sync_failed = FakeSignal()
    login_done = FakeSignal()
    retrying = FakeSignal()

    class client:
        user_id = ""
        service_token = ""
        ssecurity = ""

    def restore(self):
        return False

    def start(self):
        pass

    def sync_once(self):
        pass


def main():
    import inspect

    from app.core.store import Store

    # 1) Store 构造函数里不再补演示数据
    src = inspect.getsource(Store.__init__)
    assert "_build_mock()" not in src, "Store 仍在自动生成演示设备"

    # 2) 新首页存在
    from app.pages.login_required import LoginRequiredPage
    assert LoginRequiredPage is not None

    # 3) 未登录时第 0 个 Tab 指向登录引导页
    import main as app_main

    win = app_main.MainWindow()
    win.bridge = FakeBridge()
    win.cloud_ok = False
    idx = win._root_index(0)
    assert win.stack.root_pages[idx].__class__ is LoginRequiredPage, \
        win.stack.root_pages[idx].__class__.__name__

    # 4) 已登录时回到首页
    win.cloud_ok = True
    assert win.stack.root_pages[win._root_index(0)] is win.home_page

    # 5) 其它 Tab 不受影响
    assert win._root_index(1) == 1 and win._root_index(2) == 2

    # 6) 退出登录后设备清空且不留演示数据
    from app.cloud.bridge import CloudBridge
    logout_src = inspect.getsource(CloudBridge.logout)
    assert "reset_mock" not in logout_src, "退出登录仍在恢复演示设备"

    # 7) 登录引导页的两个按钮必须真的能拉起面板。上面那版把 _cloud_sheet
    #    整个换成打桩，掩盖了真实现里的 NameError（QLineEdit 没 import），
    #    所以这里必须走真实现，只断言面板被真的建出来。
    import main as app_main
    win2 = app_main.MainWindow()
    win2.bridge = FakeBridge()
    win2.cloud_ok = False
    win2.show()

    def spin(ms=400):
        from PySide6.QtCore import QEventLoop, QTimer
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    from PySide6.QtWidgets import QLineEdit
    win2._open_login_sheet("qr")
    spin()
    sheet = win2.findChildren(app_main.BottomSheet)[0]
    assert sheet._title == "扫码登录小米账号", sheet._title
    assert not sheet.findChildren(QLineEdit), "扫码面板里不该有账号密码输入框"
    win2.close_sheet()
    spin(200)

    win2._open_login_sheet("pwd")
    spin()
    sheet = win2.findChildren(app_main.BottomSheet)[0]
    assert sheet._title == "账号密码登录", sheet._title
    assert len(sheet.findChildren(QLineEdit)) == 2, "账号密码面板缺输入框"

    # 8) 冷启动首屏就必须是登录引导页（add_root 只会显示第一个加入的页，
    #    以前未登录时首屏仍是首页，要等切一次 Tab 才变）
    from app.pages.login_required import LoginRequiredPage
    win3 = app_main.MainWindow()
    win3.bridge = FakeBridge()
    win3.show()
    vis = [type(p).__name__ for p in win3.stack.root_pages if p.isVisible()]
    assert vis == ["LoginRequiredPage"], f"首屏不是登录页：{vis}"

    # 9) 登录成功后必须自动回到首页（以前停在登录引导页，要手动切 Tab 才刷新）
    win3._on_login(True, "登录成功", "")
    spin(150)
    assert win3.stack.root_pages[win3.stack.current_root] is win3.home_page, \
        "登录后没有回到首页"

    # 10) 退出登录要把环境缓存一起清掉，首页不能留着上个账号的曲线/Tab
    import inspect as _ins
    from app.cloud.bridge import CloudBridge as _CB
    _src = _ins.getsource(_CB.logout)
    for _name in ("cloud_env", "env_history", "device_history"):
        assert f"st.{_name}.clear()" in _src, f"logout 没清 {_name}"

    # 11) 没有设备时首页场景区不画环境/安防/照明空壳
    from app.pages.home import HomePage
    hp = win3.home_page
    hp.store.devices.clear()
    hp._tab = "场景"
    hp._build_scene_sections()
    spin()                      # deleteLater 要跑一次事件循环才会真正销毁旧控件
    labels = [w.text() for w in hp.scene_lay.parentWidget().findChildren(
        __import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel)
        if hasattr(w, "text") and w.text()]
    assert not any("暂无安防设备" == t or "灯全关着" in t for t in labels), labels

    # 12) 「我的」页按手机端重排：家庭卡片 + 成员头像组 + 两组入口
    pp = win3.profile_page
    assert pp._home_name.text(), "家庭卡片缺名称"
    assert pp._member_row is not None, "家庭卡片缺成员头像组"
    for label in ("设备耗材",):
        assert label in pp._row_values, f"我的页缺入口：{label}"
    # 桌面端做不到的入口必须删干净，不许留「需在手机端查看」的摆设
    for gone in ("语音控制", "家庭网络", "连接三方平台", "更多设置",
                 "商城中心", "小米服务", "中枢与网关", "全屋智能"):
        assert gone not in pp._row_values, f"我的页还留着用不了的入口：{gone}"
    assert not hasattr(pp, "_whole_home"), "全屋智能入口应已删除"
    psrc = inspect.getsource(type(pp))
    for word in ("需在手机端", "桌面端暂不可用"):
        assert word not in psrc, f"我的页还留着摆设文案：{word}"
    # 统计条已按手机端删掉，只剩「N 个家庭 · M 台智能设备」胶囊
    assert not hasattr(pp.header, "stats"), "头部还留着统计条"
    assert "个家庭" in pp.header.summary, pp.header.summary

    # 13) 副标题不许写做不到的事：已登录时不能挂「管理账号、会员权益等」
    assert "会员" not in inspect.getsource(type(pp)._refresh_profile), \
        "副标题还在承诺做不到的会员权益"
    # 点头部要真的能管账号（已登录 = 账号面板，未登录 = 登录面板）
    assert hasattr(pp, "_header_clicked"), "头部没接账号管理入口"
    hc = inspect.getsource(type(pp)._header_clicked)
    assert "_cloud_connected_sheet" in hc and "_cloud_sheet" in hc, hc

    print("test_logged_out_empty: 14 项通过")


if __name__ == "__main__":
    main()
