"""自检：按钮底色不能用 QColor 解析不了的颜色（会被静默当成黑色）

跑法：python -X utf8 tools/test_button_colors.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app.widgets.basic import PressButton  # noqa: E402


def main():
    # 1) QColor 解析不了 rgba() 字符串 —— 这就是「立即同步」变黑的根因
    assert not QColor("rgba(255,255,255,0.92)").isValid()
    assert QColor("#FFFFFF").isValid()

    # 2) 白底按钮画出来必须是白的
    b = PressButton("立即同步", bg="#FFFFFF", fg="#17191E", height=44,
                    icon_name="refresh")
    assert b._bg == "#FFFFFF", b._bg
    assert QColor(b._bg).lightness() > 200

    # 3) 描边按钮的描边色也要能解析
    o = PressButton("账号密码登录", bg="#FFFFFF", fg="#FFFFFF", height=48,
                    outline=True)
    assert QColor(o._bg).isValid()
    assert QColor(o._bg).lightness() > 200

    # 4) 整个 app 里不许再把 rgba() 传给 PressButton 的 bg
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
    bad = []
    for dirpath, _d, files in os.walk(root):
        if "__pycache__" in dirpath:
            continue
        for f in files:
            if not f.endswith(".py"):
                continue
            path = os.path.join(dirpath, f)
            src = open(path, encoding="utf-8").read()
            for i, line in enumerate(src.split("\n"), 1):
                if "bg=" in line and "rgba(" in line:
                    bad.append(f"{os.path.relpath(path, root)}:{i}")
    assert not bad, "QColor 解析不了 rgba()，会变黑：" + ", ".join(bad)

    # 5) 标题栏窗口按钮的 hover 底必须是圆角胶囊，不能铺满整块矩形
    #    （贴边方块在浅色标题栏上很突兀 —— 用户 2026-10-29 报的）
    from PySide6.QtGui import QColor as _QC
    import main as _main

    btn = _main.WinButton("close", danger=True)
    btn._set_h(1.0)                      # 直接跳到 hover 完成态
    btn.resize(46, 44)
    img = btn.grab().toImage()
    corner = _QC(img.pixel(1, 1))        # 左上角（胶囊圆角外）
    inside = _QC(img.pixel(10, 22))      # 胶囊内、X 字形左侧
    assert inside.red() > 200 and inside.green() < 150, \
        f"hover 底没画出来：{inside.name()}"
    assert corner != inside, \
        f"hover 底铺成了直角矩形（角落也是 {corner.name()}）"

    print("test_button_colors: 5 项通过")


if __name__ == "__main__":
    main()
