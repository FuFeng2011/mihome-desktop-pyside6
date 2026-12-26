"""关闭选项：首次运行问一次，选过就记住；设置里只有一行三态可改。

历史教训一：旧实现用 `setChecked(not ask)` 反推复选框状态，而 `close/ask`
早被写成 true，于是面板永远以空框出现；用户没勾就点按钮，又把 true 写回去，
自己把自己锁死在「勾了也不生效」的循环里。
历史教训二：改成「只有勾了才记住」之后，那个勾选框成了唯一的记忆开关。
绝大多数人会直接点按钮、不勾框，于是每次关闭都被再问一遍——换版本后第一次
关闭尤其显眼，看起来像是更新把设置冲掉了。实际上设置一直在，只是没被写进去。
现在选择本身就等于记住，设置页也只保留一行「关闭窗口时」，三态：每次询问 /
留在后台 / 直接退出。原来那两行（动作 + 是否询问）语义互相解释，用户会问
「这为啥有俩」。
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import tray  # noqa: E402

ok = 0


def check(name, cond):
    global ok
    assert cond, name
    ok += 1
    print(f"  ✓ {name}")


def reset():
    s = tray._settings()
    s.setValue(tray.CLOSE_ASK, True)
    s.setValue(tray.CLOSE_ACTION, "tray")
    s.sync()


def fresh():
    """模拟首次运行：两个键都不存在"""
    s = tray._settings()
    s.remove(tray.CLOSE_ASK)
    s.remove(tray.CLOSE_ACTION)
    s.sync()


def buttons(sheet):
    return [b for b in sheet.findChildren(QWidget) if type(b).__name__ == "PressButton"]


print("关闭选项")

# 0) 首次运行（两个键都没有）= 会弹窗
fresh()
check("首次运行会弹窗（should_ask 默认 True）", tray.should_ask() is True)
check("首次运行默认动作是留在后台", tray.remembered_action() == "tray")
check("首次运行设置行显示「每次询问」", tray.describe() == "每次询问")

sheet0 = tray.CloseChoiceSheet()
check("面板不再有「以后不再询问」勾选框", not hasattr(sheet0, "remember"))
check("面板有两个动作按钮", len(buttons(sheet0)) == 2)
sheet0.deleteLater()

# 1) 点按钮就记住，不需要额外勾选
fresh()
got = []
sheet1 = tray.CloseChoiceSheet()
sheet1.choice_made.connect(got.append)
buttons(sheet1)[1].clicked.emit()                    # 「退出」
check("点「退出」发出 choice_made", got == ["quit"])
check("点过就不再询问", tray.should_ask() is False)
check("动作记为直接退出", tray.remembered_action() == "quit")
check("设置行显示「直接退出」", tray.describe() == "直接退出")
sheet1.deleteLater()

# 2) 跨实例可读（换版本后新版启动时读到的就是它）
check("跨实例可读（新 QSettings 也是 False）",
      tray._settings().value(tray.CLOSE_ASK, True, type=bool) is False)

fresh()
sheet2 = tray.CloseChoiceSheet()
buttons(sheet2)[0].clicked.emit()                    # 「后台运行」
check("选后台运行后不再询问", tray.should_ask() is False)
check("动作记为留在后台", tray.remembered_action() == "tray")
check("设置行显示「留在后台」", tray.describe() == "留在后台")
sheet2.deleteLater()

# 3) 设置项：默认动作 / 是否询问
reset()
tray.set_action("quit")
check("set_action('quit') 生效", tray.remembered_action() == "quit")
tray.set_action("tray")
check("set_action('tray') 生效", tray.remembered_action() == "tray")
tray.set_action("bogus")
check("非法动作回落到留在后台", tray.remembered_action() == "tray")
tray.set_ask(False)
check("set_ask(False) 后不再询问", tray.should_ask() is False)
tray.set_ask(True)
check("set_ask(True) 后恢复询问", tray.should_ask() is True)
tray.set_ask(False)
check("describe 三态齐备", tray.describe() in ("留在后台", "直接退出"))
tray.set_ask(True)
check("恢复询问后 describe 回到每次询问", tray.describe() == "每次询问")

# 4) 设置页只有一行，旧行已移除
root = Path(__file__).resolve().parent.parent
src = (root / "app" / "pages" / "profile.py").read_text(encoding="utf-8")
check("通用设置里有「关闭窗口时」", '"关闭窗口时"' in src)
check("「关闭时询问」那一行已删除", '"关闭时询问", ""' not in src
      and "_close_ask" not in src)
check("面板用 tray 的设置方法", "tray_mod.set_action" in src and "tray_mod.set_ask" in src)
check("设置行用 tray.describe()", "tray_mod.describe()" in src)
check("面板提供「每次询问」选项", '"ask", "每次询问"' in src)


class FakeWin(QWidget):
    def push_page(self, *a, **k):
        pass

    def pop_page(self):
        pass

    def open_sheet(self, *a, **k):
        pass

    def close_sheet(self):
        pass


from app.pages.profile import ProfilePage  # noqa: E402

reset()
page = ProfilePage(FakeWin())
check("只渲染出一行关闭设置",
      "关闭窗口时" in page._row_values and "关闭时询问" not in page._row_values)
check("显示每次询问", page._row_values["关闭窗口时"].text() == "每次询问")

tray.set_ask(False)
tray.set_action("quit")
page._refresh_close_rows()
check("刷新后显示直接退出", page._row_values["关闭窗口时"].text() == "直接退出")

tray.set_action("tray")
page._refresh_close_rows()
check("刷新后显示留在后台", page._row_values["关闭窗口时"].text() == "留在后台")

reset()
print(f"全部 {ok} 项通过")
