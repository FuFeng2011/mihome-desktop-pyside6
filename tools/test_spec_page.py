"""规格驱动页自检：厂商数据块不许变成滑杆，界面不许露英文。

自检：python tools\\test_spec_page.py
"""
import json
import os
import re
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from app.cloud.bridge import CloudBridge  # noqa: E402
from app.core.store import store  # noqa: E402
from app.pages.spec_device import (KPI_TYPES, SKIP_SERVICES,  # noqa: E402
                                   SpecDevicePage, _has_cjk, service_title,
                                   ui_action, ui_prop)

CACHE = os.path.expanduser("~/.mihome_desktop/spec_cache.json")
SPECS = json.load(open(CACHE, encoding="utf-8"))

UNIT_ONLY = {"W", "V", "mA", "kWh", "°C", "%", "lx", "K"}


class SpecClient:
    def spec_for_model(self, model):
        return SPECS.get(model)


class StubBridge:
    _spec_ctl_cache = {}
    client = SpecClient()


def controls_for(model: str):
    return CloudBridge.spec_controls(StubBridge(), model)


def visible_props(model: str) -> set[str]:
    """页面真正会渲染的属性类型集合（服务级 + 属性级过滤都算上）"""
    return {p["type"] for s in controls_for(model)
            if s["type"] not in SKIP_SERVICES
            for p in s["props"] if ui_prop(p)}


class FakeWin:
    """真页面需要一个能 pop 的窗口对象；bridge=None 让他不去联网"""
    bridge = None

    def pop_page(self):
        pass


def render(device, controls):
    page = SpecDevicePage(FakeWin(), device.id)   # 加载规格的单发定时器不会跑（无事件循环）
    SpecDevicePage._build(page, controls)
    return page


def texts_of(page) -> list[str]:
    out = []
    body = page.scroll.body
    for i in range(body.count()):
        w = body.itemAt(i).widget()
        if w is not None:
            out.extend(lab.text() for lab in w.findChildren(QLabel))
    return out


def is_english_junk(text: str) -> bool:
    t = (text or "").strip()
    if not t or _has_cjk(t) or t in UNIT_ONLY:
        return False
    if re.fullmatch(r"[-\d.,:/\s°%]*", t):
        return False
    if re.fullmatch(r"[-\d.,\s]*(W|V|mA|kWh|lx|K|°C|%|px)\s*", t):
        return False
    return True


def main():
    assert QApplication.instance() or QApplication([])
    st = store()
    by_model: dict[str, object] = {}
    for d in st.devices.values():
        m = d.props.get("model")
        if m and m in SPECS and m not in by_model:
            by_model[m] = d
    print(f"检查 {len(by_model)} 个型号的规格页渲染")

    bad_texts: list[tuple[str, str, str]] = []
    blob_rows: list[tuple[str, str]] = []
    for model, dev in by_model.items():
        controls = controls_for(model)
        page = render(dev, controls)
        props = {f"{s['siid']}.{p['piid']}": p
                 for s in controls for p in s["props"]}
        for key, _w, kind in page._controls:
            prop = props.get(key)
            if not prop or kind == "text":
                continue                    # 只读状态行显示原值不算错
            rng = prop.get("range")
            if rng and len(rng) >= 2 and float(rng[1]) >= 2 ** 31:
                blob_rows.append((model, key, kind))
        # 主开关/占比数据在顶部，不在 _controls 里；这里只查渲染出的行
        for text in texts_of(page):
            if text.strip() == dev.name:      # 设备名是云端数据，不是界面文案
                continue
            if is_english_junk(text):
                bad_texts.append((model, dev.name, text))
            assert not re.fullmatch(r"设置 \d+", text.strip()), \
                f"{model} 仍有占位标题：{text}"

    assert not bad_texts, "界面仍有英文：" + repr(bad_texts[:10])
    assert not blob_rows, "数据块被渲染成控件：" + repr(blob_rows[:10])

    # 属性过滤的定点断言
    allowed = visible_props("cddz.plug.pc04m")
    assert allowed == {"on"}, allowed
    assert not any(ui_action(a) for s in controls_for("cddz.plug.pc04m")
                   for a in s["actions"]), "Toggle 不该渲染"

    giot = visible_props("giot.plug.v8icm")
    assert {"on", "power-consumption", "electric-power", "voltage",
            "electric-current"} <= giot, giot
    assert not ({"rec-one", "set-parameter-one", "local-timing",
                 "time-zone"} & giot), giot

    bull = visible_props("bull.switch.gts311")
    assert {"on", "mode", "anti-flicker", "press-duration"} <= bull, bull
    assert "setload" not in bull and "switch-status" not in bull, bull

    gw = visible_props("lumi.gateway.v3")
    assert {"guard-mode", "alarm", "volume", "illumination"} <= gw, gw

    # 服务名不能整组消失
    for model in ("giot.plug.v8icm", "bull.switch.gts311", "lumi.gateway.v3"):
        titles = [service_title(s) for s in controls_for(model)]
        assert any(titles), f"{model} 没有任何可显示的服务名：{titles}"

    # 用电数据块
    dev = by_model.get("giot.plug.v8icm")
    if dev:
        page = render(dev, controls_for("giot.plug.v8icm"))
        assert set(page._kpi_refs) == set(KPI_TYPES), page._kpi_refs
        assert set(page._kpi_labels) == set(KPI_TYPES), page._kpi_labels

    print("OK")


if __name__ == "__main__":
    main()
