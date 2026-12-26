"""冒烟：把「我的」页所有面板/弹层都构造一遍，抓 NameError 这类导入漏掉的崩溃。"""
import os
import sys
import tempfile
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from app.core.store import store  # noqa: E402
from app.pages.profile import ProfilePage  # noqa: E402
from app import diagnostics as _diag  # noqa: E402

# 「问题反馈文件」按钮会往桌面写报告；测试里改到临时目录，别污染真实桌面。
_diag.desktop_dir = lambda: Path(tempfile.mkdtemp(prefix="mihome_profile_diag_"))


class FakeWin:
    bridge = None
    cloud_ok = False

    def pop_page(self):
        pass

    def switch_tab(self, *_a):
        pass

    def toast(self, *_a):
        pass

    def set_cloud_status(self, *_a):
        pass

    def open_sheet(self, widget, *_a, **_k):
        widget.show()
        return widget


def spin(ms=60):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def main():
    store()
    win = FakeWin()
    page = ProfilePage(win)
    page.resize(1180, 900)
    page.show()
    spin()

    # 这些是「造控件」的构建器，不是面板：调用它们会把 self._home_count 之类的
    # 属性指向一个没人托管的临时 QLabel，Python 回收后 C++ 对象就没了，
    # 后续 _refresh_profile 一 setText 就 RuntimeError: already deleted。
    BUILDERS = {"_home_card", "_autostart_card"}
    import inspect
    ok, bad = 0, []
    # 只取真正的方法：Qt 信号也是 callable 的，调它会抛 "not callable"
    names = [n for n in dir(page)
             if n.startswith("_") and inspect.ismethod(getattr(page, n, None))]
    for name in names:
        if name in BUILDERS:
            continue
        fn = getattr(page, name)
        if name.startswith("__"):
            continue
        # 只调用无参面板方法，避免传错参数
        try:
            sig = inspect.signature(fn)
            required = [p for p in sig.parameters.values()
                        if p.default is p.empty
                        and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
            if required:
                continue
            fn()
            spin(30)
            ok += 1
        except Exception as exc:                      # noqa: BLE001
            bad.append((name, f"{type(exc).__name__}: {exc}"))
            traceback.print_exc()

    # 关掉可能还开着的弹层
    for w in QApplication.topLevelWidgets():
        try:
            w.close()
        except RuntimeError:
            pass

    print(f"无参面板方法: {ok} 个调用成功，{len(bad)} 个失败")
    for name, err in bad:
        print("  FAIL", name, err)
    assert not bad, "存在导入/运行时错误"


if __name__ == "__main__":
    main()
