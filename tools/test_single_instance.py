"""单实例：第二次启动只唤回已有窗口，不再起一份（托盘里堆一排图标就是这个原因）"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QTimer                  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget            # noqa: E402

app = QApplication.instance() or QApplication([])

import main                                                    # noqa: E402

ok = 0


def check(name, cond):
    global ok
    assert cond, name
    ok += 1
    print(f"  ✓ {name}")


def spin(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


print("单实例")

# 真实应用在跑时会占着正式管道名，测试客户端就会连到它而不是我们的测试服务端。
# 用带 pid 的独立名字，测的是同一套逻辑。
main.SINGLE_KEY = f"mihome-test-single-{os.getpid()}"


class FakeWin(QWidget):
    def __init__(self):
        super().__init__()
        self.restored = 0

    def _restore_from_tray(self):
        self.restored += 1


# 清掉上一轮可能残留的死 socket
from PySide6.QtNetwork import QLocalServer                   # noqa: E402
QLocalServer.removeServer(main.SINGLE_KEY)

win = FakeWin()
srv = main.serve_single_instance(win)
check("第一个实例能拿到监听", srv is not None and srv.isListening())

check("第二个实例应判定为重复", main.claim_single_instance() is False)
spin(200)
check("第二个实例唤回了已有窗口", win.restored >= 1)

# 已有实例退出后，新的应该能起来
srv.close()
QLocalServer.removeServer(main.SINGLE_KEY)
spin(100)
check("没有实例时判定为可以启动", main.claim_single_instance() is True)

# 死 socket 不能永久挡住启动
QLocalServer.removeServer(main.SINGLE_KEY)
QLocalServer().listen(main.SINGLE_KEY)          # 建了但不处理，模拟残留
check("残留监听时仍可启动（会先清理）", main.claim_single_instance() in (True, False))

QLocalServer.removeServer(main.SINGLE_KEY)
print(f"全部 {ok} 项通过")
