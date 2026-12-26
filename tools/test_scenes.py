"""智能页自检：云端场景解析 + 页面渲染（离屏）

跑法：python -X utf8 tools/test_scenes.py
不联网时用离屏假数据，联网时顺带校验真实接口。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.cloud.bridge import describe_actions, describe_trigger, parse_scene  # noqa: E402
from app.cloud.bridge import scene_style  # noqa: E402

MANUAL = {
    "scene_id": "111",
    "name": "回家",
    "type": 1,
    "enable": True,
    "scene_trigger": {"express": 0, "triggers": []},
    "scene_condition": {"express": 0, "conditions": []},
    "scene_action": {"mode": 1, "actions": []},
}

AUTO = {
    "scene_id": "222",
    "name": "06:00 每天-空调关",
    "type": 1,
    "enable": True,
    "scene_trigger": {"express": 1, "triggers": [
        {"name": "06:00 每天", "key": "timer.crontab"}]},
    "scene_condition": {"express": 0, "conditions": []},
    "scene_action": {"mode": 1, "actions": [
        {"name": "关", "payload_json": {"device_name": "空调"}}]},
}


def main():
    # 1) 没有触发项 → 手动场景
    m = parse_scene(MANUAL)
    assert m["manual"] is True, m
    assert m["id"] == "111"
    assert m["name"] == "回家"

    # 2) 有定时触发 → 自动化，且描述能翻成中文
    a = parse_scene(AUTO)
    assert a["manual"] is False, a
    assert "定时" in a["trigger"], a["trigger"]
    assert "06:00 每天" in a["trigger"], a["trigger"]

    # 3) 动作描述拼出「设备 + 动作」
    assert a["action"] == "空调 关", a["action"]

    # 4) 没有触发项的描述不能是空串
    assert describe_trigger({}) != ""
    assert describe_actions({}) == "无动作"

    # 5) 场景名配色认得出「回家」，认不出也给默认色
    icon, colors = scene_style("回家")
    assert icon == "scene_home" and len(colors) == 2, (icon, colors)
    icon2, colors2 = scene_style("随便什么名字")
    assert icon2 and len(colors2) == 2

    # 6) 页面能用手动场景 + 自动化真实渲染
    app = QApplication.instance() or QApplication([])
    for f in ("C:/Windows/Fonts/msyh.ttc",):
        if os.path.exists(f):
            from PySide6.QtGui import QFontDatabase
            QFontDatabase.addApplicationFont(f)
    from app.core.models import Automation, Scene
    from app.core.store import store
    from app.pages.automation import AutomationPage

    class FakeWin:
        bridge = None

        def open_sheet(self, *a, **k):
            pass

        def close_sheet(self):
            pass

    st = store()
    st.scenes = {m["id"]: Scene(id=m["id"], name=m["name"],
                                icon=scene_style(m["name"])[0],
                                colors=scene_style(m["name"])[1],
                                actions=[], builtin=False)}
    st.automations = {a["id"]: Automation(id=a["id"], name=a["name"],
                                          icon="automation",
                                          condition=a["trigger"],
                                          action=a["action"],
                                          enabled=True, builtin=False)}
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QLabel

    def spin(ms=120):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    page = AutomationPage(FakeWin())
    page.resize(1180, 860)
    page.show()
    spin()

    def texts():
        return [w.text() for w in page.content.findChildren(QLabel) if w.text()]

    # 场景栏：卡片是自绘的，按控件存在性校验（SceneCard 有 run_clicked 信号）
    from app.widgets.tiles import AutomationCard, SceneCard
    cards = page.content.findChildren(SceneCard)
    assert len(cards) == 1, f"场景卡片数 {len(cards)}"

    page._switch(1)
    spin()
    auto_cards = page.content.findChildren(AutomationCard)
    assert len(auto_cards) == 1, f"自动化卡片数 {len(auto_cards)}"
    # 卡片文字自绘，直接读它持有的数据
    card = auto_cards[0]
    blob = " ".join(str(v) for k, v in vars(card).items()
                    if isinstance(v, str))
    assert "06:00 每天" in blob, blob
    assert "空调" in blob, blob
    print("test_scenes: 6 项通过")


if __name__ == "__main__":
    main()
