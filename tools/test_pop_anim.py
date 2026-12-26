# -*- coding: utf-8 -*-
"""返回动画回归：被弹出的页必须整页滑到窗口右侧之外，再销毁。

旧实现只滑 width*0.07 就 deleteLater，动画结束时页面还盖着 93% 屏幕，
下一帧整块白色矩形凭空消失 —— 用户看到的「页面变成方形再弹走」。

这里锁住：
1. 滑出过程中页面的 x 真的到达了 stack 宽度（完全离开可视区）；
2. 动画结束后页面已被 deleteLater 销毁，不会留在 stack 里；
3. pop 起点同时掐掉 tooltip / 焦点 / 鼠标命中，避免「返回瞬间还单独
   弹出一个小东西」——那类浮层不随页面滑走。
4. push 的入场起点仍是 width*0.09。
运行：python tools/test_pop_anim.py
"""

import os
import sys
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit, QToolTip, QWidget  # noqa: E402

import main as M  # noqa: E402
from app.anim import SPEED  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

failures = []


def check(name, ok, detail=""):
    if not ok:
        failures.append(f"{name} {detail}")


W, H = 1000, 600

stack = M.PageStack()
stack.resize(W, H)

root_page = QWidget()
stack.add_root(root_page)

page = QWidget()
stack.push(page)

# 一个假焦点控件：模拟「返回瞬间页面里还有控件持焦」。
# pop 必须让它 clearFocus，否则焦点下拉/高亮会留一帧成独立小浮层。
class FocusProbe(QLineEdit):
    cleared = 0

    def clearFocus(self):
        FocusProbe.cleared += 1
        super().clearFocus()


probe = FocusProbe(page)

seen = []


def sample():
    try:
        seen.append(page.x())
    except RuntimeError:      # 已 deleteLater
        pass


sampler = QTimer()
sampler.timeout.connect(sample)
sampler.start(8)

hide_calls = []
with patch.object(QToolTip, "hideText",
                  side_effect=lambda: hide_calls.append(1)), \
     patch.object(QApplication, "focusWidget", return_value=probe):
    stack.pop()

check("返回时隐藏 tooltip", bool(hide_calls), "QToolTip.hideText 未被调用")
check("返回时清理焦点", FocusProbe.cleared == 1,
      f"clearFocus 调用 {FocusProbe.cleared} 次")
check("滑出页不再收鼠标",
      page.testAttribute(Qt.WA_TransparentForMouseEvents),
      "WA_TransparentForMouseEvents 未设置")

# 动画时长 350ms，tween 内部再乘 SPEED；留足余量再收尾
budget = int(350 * SPEED) + 400

loop = QEventLoop()
QTimer.singleShot(budget, loop.quit)
loop.exec()
sampler.stop()

# 采样器 8ms 一拍，抓不到最后一帧的 1000，差 1~2px 仍算完全离场
check("滑出距离", seen and max(seen) >= W - 2,
      f"最大 x={max(seen) if seen else None}，期望 >= {W - 2}")

try:
    page.x()
    deleted = False
except RuntimeError:
    deleted = True
check("销毁", deleted, "动画结束后页面仍存活")
check("栈已空", not stack.stack, f"stack={stack.stack}")

# push 的入场位移保持原样，别被顺手改掉
page2 = QWidget()
stack.push(page2)
check("推入起点", page2.x() == int(W * 0.09), f"x={page2.x()}")

if failures:
    print("失败项：")
    for f in failures:
        print("  ✗", f)
    sys.exit(1)
print("全部通过：整页滑出再销毁；tooltip/焦点/鼠标命中已清理；推入起点不变")
