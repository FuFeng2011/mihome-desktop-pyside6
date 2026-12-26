"""开关类页面不该把厂商私有服务摆到明面上。

背景：`dlx.switch.md04k`（四路开关面板）的规格里有 31 个服务，其中 25 个是
`urn:dlx-spec:service:…` 私有命名空间——灵活模式、点动延时、继电器、默认状态、
背光模式、互锁、面板 MAC、面板接入、点动启用、灵动时长。这些东西是接线时的
出厂配置，手机米家从不显示。上一版把它们平铺成 40 多行，用户反馈「开关只需要
开关就行了啊，这一堆是啥」。

本测试锁定四件事：
1. `spec_controls()` 给每个服务带上 `vendor` 标记，标准服务为 False；
2. 私有服务渲染进页尾折叠的「高级设置」，默认收起，不进明面；
3. 开关服务的 `on` 之外的可写项（模式 / 接线方式）躲进「更多设置」，明面上
   只剩开关本身；
4. 真实规格（有 spec_cache.json 时）里标准服务与私有服务的数量对得上。
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

from app.cloud.bridge import CloudBridge  # noqa: E402
from app.core.models import Device, DeviceKind  # noqa: E402
from app.core.store import store as get_store  # noqa: E402
from app.pages import spec_device as SD  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(f"  {'OK  ' if ok else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    if not ok:
        failures.append(name)


def svc(siid, stype, props, desc="", vendor=False):
    return {"siid": siid, "desc": desc, "type": stype, "vendor": vendor,
            "props": props, "actions": []}


def prop(piid, ptype, fmt="bool", access=("read", "write", "notify"),
         desc="", lst=None, rng=None):
    return {"piid": piid, "desc": desc, "type": ptype, "format": fmt,
            "access": list(access), "range": rng, "list": lst, "unit": ""}


class FakeWin(QWidget):
    bridge = None

    def pop_page(self):
        pass


def labels_of(w):
    return [c.text() for c in w.findChildren(QLabel) if c.text()]


def find_fold(tops, head):
    for w in tops:
        labs = labels_of(w)
        if labs and labs[0].startswith(head):
            return w, labs
    return None, []


def main():
    app = QApplication.instance() or QApplication([])

    st = get_store()
    did = "test-vendor-switch"
    dev = Device(id=did, name="测试四路开关", room="客厅",
                 kind=DeviceKind.PLUG, online=True, favorite=False,
                 props={"model": "dlx.switch.md04k"})
    st.devices[did] = dev

    controls = [
        svc(2, "switch", [
            prop(1, "on", desc="Switch Status"),
            prop(2, "mode", "uint8", desc="Mode",
                 lst=[{"value": 0, "description": "有线与无线"},
                      {"value": 1, "description": "无线"}]),
            prop(5, "wiring-method", "uint8", ("read", "notify"),
                 desc="Wiring Method", lst=[{"value": 0, "description": "单火线"}]),
        ], desc="First Switch Service"),
        svc(3, "switch", [prop(1, "on", desc="Switch Status")],
            desc="Second Switch Service"),
        svc(12, "flexible-mode", [prop(1, "flexible-mode-a", desc="灵活模式甲")],
            desc="flexible-mode", vendor=True),
        svc(17, "switch-relay", [prop(1, "switch-relay", "uint8", desc="继电器模式")],
            desc="switch-relay", vendor=True),
        svc(31, "panel-add-enable", [prop(1, "panel-add-enable-a", desc="面板接入甲")],
            desc="panel-add-enable", vendor=True),
    ]

    page = SD.SpecDevicePage(FakeWin(), did)
    try:
        page._build(controls, "")
        body = page.scroll.body
        tops = [body.itemAt(i).widget() for i in range(body.count())]
        tops = [w for w in tops if w is not None]
        all_texts = [" / ".join(labels_of(w)) for w in tops]

        # 1) 私有服务全部进「高级设置」
        adv_w, adv_labs = find_fold(tops, "高级设置")
        check("私有服务收进高级设置", adv_w is not None, str(adv_labs[:1]))

        # 2) 明面（非折叠卡）不含私有项
        flat = " | ".join(t for t in all_texts if not t.startswith(("高级设置", "更多设置")))
        for bad in ("继电器模式", "面板接入", "灵活模式"):
            check(f"明面不含「{bad}」", bad not in flat, flat[:60])

        # 3) 两处折叠卡默认都收起
        for head in ("高级设置", "更多设置"):
            w, _ = find_fold(tops, head)
            hidden = False
            if w is not None:
                for c in w.findChildren(QWidget):
                    if c is not w and not c.isVisible() and c.layout() is not None \
                            and c.layout().count() >= 1:
                        hidden = True
            check(f"{head}默认收起", hidden, str(hidden))

        # 4) 明面只留开关：第一路的 on 被顶部英雄卡的电源键吃掉，所以明面
        #    只剩第二路的 1 个 MiSwitch；模式那排分段控件必须不在明面。
        plain = [w for w in tops
                 if not "".join(labels_of(w)[:1]).startswith(("高级设置", "更多设置"))]
        switches = sum(len(w.findChildren(SD.MiSwitch)) for w in plain)
        check("明面只剩 1 个开关（首路已被英雄卡占用）", switches == 1, f"switches={switches}")
        segs = sum(len(w.findChildren(SD.SegmentedControl)) for w in plain)
        check("明面没有模式分段控件", segs == 0, f"segs={segs}")
        more_w, more_labs = find_fold(tops, "更多设置")
        check("更多设置带项数", more_w is not None and "项" in (more_labs[0] if more_labs else ""),
              str(more_labs[:1]))
        check("模式进了更多设置", any("模式" in t for t in more_labs), str(more_labs[:6]))
        check("接线方式进了更多设置", any("接线方式" in t for t in more_labs), str(more_labs[:8]))
    finally:
        st.devices.pop(did, None)
        page.deleteLater()

    # 5) 真实规格：标准服务与私有服务的划分
    cache = Path(os.path.expanduser("~")) / ".mihome_desktop" / "spec_cache.json"
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))

        class _Client:
            def spec_for_model(self, model):
                return data.get(model)

        class _Bridge:
            def __init__(self):
                self._spec_ctl_cache = {}
                self.client = _Client()

        real = CloudBridge.spec_controls(_Bridge(), "dlx.switch.md04k")
        if real:
            std = [s for s in real if not s.get("vendor")]
            vend = [s for s in real if s.get("vendor")]
            # 31 个服务里 siid=1 是 device-information（被 siid<=1 跳过），
            # 剩下的 4 个标准 switch + 1 个 switch-sensor + 25 个私有。
            check("真实规格：标准服务 5 个", len(std) == 5, f"{len(std)}")
            check("真实规格：私有服务 25 个", len(vend) == 25, f"{len(vend)}")
            check("真实规格：标准服务只有 switch / switch-sensor",
                  all(s["type"] in ("switch", "switch-sensor") for s in std),
                  str([s["type"] for s in std]))
            check("真实规格：私有服务含 backlight-mode 与 switch-panel",
                  any(s["type"] == "backlight-mode" for s in vend) and
                  any(s["type"] == "switch-panel" for s in vend),
                  str(sorted({s["type"] for s in vend})[:6]))
    else:
        print("  --   跳过真实规格校验（无 spec_cache.json）")

    if failures:
        print(f"\n失败 {len(failures)} 项：{failures}")
        return 1
    print("\n全部通过：开关页只留开关；私有服务收进「高级设置」；模式收进「更多设置」")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
