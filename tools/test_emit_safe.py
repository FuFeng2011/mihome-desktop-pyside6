# -*- coding: utf-8 -*-
"""后台线程 emit 安全性：对象销毁后不能再把 App 崩掉或刷日志。

`pull_device_full` / `fetch_metric_history` / `fetch_metric_props` 都在
`threading.Thread` 里 emit 信号。窗口或页面被 deleteLater 之后，
PySide6 会抛 `RuntimeError: Signal source has been deleted`，而工作线程
没有事件循环可以接住它，异常直接进 `threading.excepthook` 写进
app_error.log（用户看到的就是一份越来越大的错误日志）。

这里断言 `app.cloud.bridge.safe_emit` 存在、被这三条链路用上，并且
真的能吞掉 RuntimeError。
"""
import inspect
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

failures = []


def check(name, ok, detail=""):
    print(("  ok  " if ok else "  FAIL ") + name + ("" if ok else "  -> " + str(detail)))
    if not ok:
        failures.append(name)


def main():
    from app.cloud.bridge import CloudBridge, safe_emit

    # 1) 正常对象：信号照常送达
    got = []
    b = CloudBridge()
    b.sync_done.connect(lambda n: got.append(n))
    safe_emit(b.sync_done, 54)
    check("正常 emit 能把参数送到接收方", got == [54], got)

    # 2) 已销毁的 QObject：必须静默吞掉，不能抛出去
    from PySide6.QtCore import QObject, Signal
    import shiboken6

    class Src(QObject):
        sig = Signal(str)

    obj = Src()
    throwaway = safe_emit  # 只是让 linter 别抱怨
    shiboken6.delete(obj)
    try:
        safe_emit(obj.sig, "x")
        ok = True
        err = ""
    except RuntimeError as exc:                     # noqa: BLE001
        ok = False
        err = exc
    check("对象已销毁时 safe_emit 不抛异常", ok, err)
    check("shiboken6 确实让对象非法（否则上一条没测到东西）",
          not shiboken6.isValid(obj), "对象仍有效")

    # 3) 三条后台线程链路都改用了 safe_emit
    for fn_name in ("pull_device_full", "fetch_metric_history", "fetch_metric_props"):
        src = inspect.getsource(getattr(CloudBridge, fn_name))
        check(f"{fn_name} 用 safe_emit 而不是裸 emit",
              "safe_emit(" in src and ".emit(" not in src.replace("safe_emit(", ""),
              src.count(".emit("))

    # 4) safe_emit 的 docstring 写清了为什么必须吞
    doc = safe_emit.__doc__ or ""
    check("safe_emit 有解释性 docstring", "Signal source has been deleted" in doc, doc[:60])

    print()
    if failures:
        print("test_emit_safe 失败 %d 项：%s" % (len(failures), failures))
        return 1
    print("test_emit_safe: 7 项通过（后台线程 emit 不再把销毁的对象当活对象）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
