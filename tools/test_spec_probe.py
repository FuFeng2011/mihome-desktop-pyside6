"""「不下发数据的功能就不要显示」——规格页先探测再渲染。

背景：路由器 `xiaomi.router.ra80` 的 43 个坐标云端全部回 `-704002000`，
`rd03` 回 `-704030013`，部分网关子设备回 `-704040003`。照规格渲染的结果
是一整页「--」加一堆按了没反应的开关，用户连着问了三次「这还是啥也没有」。
现在打开规格页先问一次云端「哪些坐标真的会回值」，只渲染回了值的；一个
都不回就整页换成说明文案。

本测试锁定五件事：
1. 探测没跑完时不预过滤（不能把「还没问」当成「读不到」）；
2. 探测结果里「问过但没回值」的坐标被剔除，「问过且回值」的保留，
   探测覆盖不到的坐标保持显示；
3. 一个坐标都不回值时整页走错误分支，而不是铺满「--」；
4. 探测拿到的真实值会写回设备，顶部卡片状态因此有内容；
5. `bridge.probe_device()` 只缓存成功的结果（网络失败下轮要重试），
   并且 `_readable_coords(limit=0)` 返回全部坐标而不是前 20 个。
"""
import os
import sys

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
    """控件自身与内部所有 QLabel 的文字（QLabel.findChildren 不含自己）"""
    out = [w.text()] if isinstance(w, QLabel) and w.text() else []
    out += [c.text() for c in w.findChildren(QLabel) if c.text()]
    return out


def tops_of(page):
    body = page.scroll.body
    out = [body.itemAt(i).widget() for i in range(body.count())]
    return [w for w in out if w is not None]


def main():
    QApplication.instance() or QApplication([])
    st = get_store()

    # ---- 1) 探测未跑完：不预过滤 ----
    did = "test-probe-1"
    st.devices[did] = Device(id=did, name="探测前设备", room="客厅",
                             kind=DeviceKind.PLUG, online=True, favorite=False,
                             props={"model": "test.probe.v1"})
    page = SD.SpecDevicePage(FakeWin(), did)
    check("探测未跑时不过滤任何坐标",
          page._is_live(2, 1) and page._is_live(9, 9), "")
    check("探测未跑时不算「全都不回值」", page._nothing_live() is False, "")
    page.deleteLater()
    st.devices.pop(did, None)

    # ---- 2) 探测结果：问过没回值的剔除，问过回值的保留，没问过的保留 ----
    did = "test-probe-2"
    st.devices[did] = Device(id=did, name="探测后设备", room="客厅",
                             kind=DeviceKind.PLUG, online=True, favorite=False,
                             props={"model": "test.probe.v2"})
    page = SD.SpecDevicePage(FakeWin(), did)
    page._on_probe_ready({
        "values": {"2.1": True, "2.2": 3},
        "attempted": ["2.1", "2.2", "2.3", "3.1"],
        "total": 4,
        "failed": False,
    })
    check("问过且回值：保留 2.1", page._is_live(2, 1) is True, "")
    check("问过且回值：保留 2.2", page._is_live(2, 2) is True, "")
    check("问过但没回值：剔除 2.3", page._is_live(2, 3) is False, "")
    check("问过但没回值：剔除 3.1", page._is_live(3, 1) is False, "")
    check("没问过的坐标保持显示", page._is_live(7, 7) is True, "")
    check("探测结果写回设备（2.1=True）",
          page.device.props.get("2.1") is True, str(page.device.props.get("2.1")))
    check("探测结果写回设备（2.2=3）",
          page.device.props.get("2.2") == 3, str(page.device.props.get("2.2")))
    check("有回值时不算「全都不回值」", page._nothing_live() is False, "")
    page.deleteLater()
    st.devices.pop(did, None)

    # ---- 2b) 探测出错（断网）：不能当成「云端不给数据」把功能全藏掉 ----
    did = "test-probe-2b"
    st.devices[did] = Device(id=did, name="断网设备", room="客厅",
                             kind=DeviceKind.PLUG, online=True, favorite=False,
                             props={"model": "test.probe.v2b"})
    page = SD.SpecDevicePage(FakeWin(), did)
    page._on_probe_ready({"values": {}, "attempted": ["2.1", "2.2"],
                          "total": 2, "failed": True})
    check("探测出错时不按「读不到」过滤",
          page._is_live(2, 1) and page._is_live(2, 2), "")
    check("探测出错时不算「全都不回值」", page._nothing_live() is False, "")
    page.deleteLater()
    st.devices.pop(did, None)

    # ---- 3) 一个坐标都不回值：整页走错误分支 ----
    did = "test-probe-3"
    st.devices[did] = Device(id=did, name="不可读设备", room="客厅",
                             kind=DeviceKind.PLUG, online=True, favorite=False,
                             props={"model": "test.probe.v3"})
    page = SD.SpecDevicePage(FakeWin(), did)
    page._on_probe_ready({"values": {}, "attempted": ["2.1", "2.2"],
                          "total": 2, "failed": False})
    check("全都不回值时判定成立", page._nothing_live() is True, "")
    controls = [svc(2, "router", [
        prop(1, "status", "uint8", ("read",), desc="Status"),
        prop(2, "ppp-username", "string", ("read",), desc="PPPoE User Name"),
    ])]
    page._build(controls, "")
    texts = " / ".join(
        t for w in tops_of(page) for t in labels_of(w))
    check("整页换成说明文案", "没有对这台设备开放云端读取" in texts, texts[:80])
    check("不再铺任何一行状态", "PPPoE" not in texts, texts[:80])
    page.deleteLater()
    st.devices.pop(did, None)

    # ---- 4) 部分可读：只渲染可读的那些行 ----
    did = "test-probe-4"
    st.devices[did] = Device(id=did, name="部分可读设备", room="客厅",
                             kind=DeviceKind.PLUG, online=True, favorite=False,
                             props={"model": "test.probe.v4"})
    page = SD.SpecDevicePage(FakeWin(), did)
    page._on_probe_ready({"values": {"2.1": "自动"},
                          "attempted": ["2.1", "2.2", "2.3"],
                          "total": 3, "failed": False})
    controls = [svc(2, "router", [
        prop(1, "network-connection-type", "uint8", ("read",),
             desc="Network Connection Type"),
        prop(2, "ppp-username", "uint8", ("read",), desc="PPPoE User Name"),
        prop(3, "static-ip-address", "uint8", ("read",), desc="Static IP Address"),
    ])]
    page._build(controls, "")
    body_texts = " / ".join(t for w in tops_of(page) for t in labels_of(w))
    check("可读行留下（网络连接类型）", "网络连接类型" in body_texts, body_texts[:120])
    check("不可读行不渲染（PPPoE）", "PPPoE" not in body_texts, body_texts[:120])
    check("不可读行不渲染（静态IP）", "静态" not in body_texts, body_texts[:120])
    page.deleteLater()
    st.devices.pop(did, None)

    # ---- 5) bridge.probe_device：只缓存成功结果 ----
    class _Client:
        def __init__(self, rows=None, boom=False):
            self.rows = rows or []
            self.boom = boom
            self.calls = []

        def get_props(self, coords):
            self.calls.append(list(coords))
            if self.boom:
                raise RuntimeError("network down")
            return [dict(r) for r in self.rows]

    did = "test-probe-5"
    st.devices[did] = Device(id=did, name="探测接口设备", room="客厅",
                             kind=DeviceKind.PLUG, online=True, favorite=False,
                             props={"model": "test.probe.v5", "did": "did-5"})
    held = {}

    def keep(device_id, result):
        held[device_id] = result

    def make_bridge(client):
        br = CloudBridge.__new__(CloudBridge)
        from PySide6.QtCore import QObject
        QObject.__init__(br)
        br.client = client
        br._probe_cache = {}
        br._readable_coords = lambda dev, limit=20: [(2, 1), (2, 2)]
        br._split_did = lambda dev: str(dev.props.get("did") or "")
        br.probe_ready.connect(keep)
        return br

    def wait_for(key):
        """等后台线程 emit —— 跨线程信号要走事件循环才会派发"""
        import time
        from PySide6.QtWidgets import QApplication as _QApp
        for _ in range(300):
            _QApp.processEvents()
            if key in held:
                return True
            time.sleep(0.01)
        return False

    br = make_bridge(_Client(rows=[
        {"siid": 2, "piid": 1, "code": 0, "value": True},
        {"siid": 2, "piid": 2, "code": -704002000}]))
    br.probe_device(did)
    wait_for(did)
    res = held.get(did) or {}
    check("probe_device 有回调", bool(res), str(res)[:80])
    check("只收 code=0 的值", res.get("values") == {"2.1": True}, str(res.get("values")))
    check("attempted 记录问过的坐标",
          res.get("attempted") == ["2.1", "2.2"], str(res.get("attempted")))
    check("成功结果进缓存", did in br._probe_cache, str(list(br._probe_cache)))

    # 网络失败：不进缓存
    held.clear()
    br2 = make_bridge(_Client(boom=True))
    br2._readable_coords = lambda dev, limit=20: [(2, 1)]
    br2.probe_device(did)
    wait_for(did)
    check("网络失败也回调", did in held, "")
    check("网络失败不进缓存", did not in br2._probe_cache, str(list(br2._probe_cache)))
    check("网络失败标记 failed", (held.get(did) or {}).get("failed") is True, "")

    # 页面只接自己那台的结果：桥的 probe_ready 是所有设备共用的一条
    did = "test-probe-6"
    st.devices[did] = Device(id=did, name="接力设备", room="客厅",
                             kind=DeviceKind.PLUG, online=True, favorite=False,
                             props={"model": "test.probe.v6", "did": "did-6"})
    other = "test-probe-other"
    st.devices[other] = Device(id=other, name="别的设备", room="客厅",
                               kind=DeviceKind.PLUG, online=True, favorite=False,
                               props={"model": "test.probe.v6", "did": "did-o"})
    page = SD.SpecDevicePage(FakeWin(), did)
    br3 = make_bridge(_Client(rows=[{"siid": 2, "piid": 1, "code": 0,
                                     "value": True}]))
    br3._readable_coords = lambda dev, limit=20: [(2, 1)]
    asked = []
    br3.probe_device = lambda device_id: asked.append(device_id)
    page.win = type("W", (), {"bridge": br3, "pop_page": lambda self: None})()
    page._load_spec()
    check("页面会向桥请求探测", asked == [did], str(asked))
    br3.probe_ready.emit(other, {"values": {}, "attempted": ["2.1"],
                                 "total": 1, "failed": False})
    app = QApplication.instance()
    for _ in range(30):
        app.processEvents()
    import time as _t
    _t.sleep(0.05)
    app.processEvents()
    check("别的设备的结果不串到本页", page._probe_done is False,
          f"done={page._probe_done}")
    br3.probe_ready.emit(did, {"values": {"2.1": True}, "attempted": ["2.1"],
                               "total": 1, "failed": False})
    for _ in range(30):
        app.processEvents()
    check("自己的结果能收到", page._probe_done is True, f"done={page._probe_done}")
    page.deleteLater()
    st.devices.pop(did, None)
    st.devices.pop(other, None)

    # limit=0 返回全部坐标
    bridge = CloudBridge.__new__(CloudBridge)
    bridge._readable_cache = {}
    bridge._climate_cache = {}
    spec = {"services": [
        {"iid": 2, "type": "urn:miot-spec-v2:service:switch:0000780C",
         "properties": [{"iid": i, "type": f"urn:miot-spec-v2:property:p{i}:00000000",
                         "format": "bool", "access": ["read", "write"]}
                        for i in range(1, 41)]},
    ]}

    class _Dev:
        props = {"model": "big.spec", "did": "did-big"}

    class _SpecClient:
        def spec_for_model(self, model):
            return spec

    bridge.client = _SpecClient()
    allc = CloudBridge._readable_coords(bridge, _Dev(), limit=0)
    top = CloudBridge._readable_coords(bridge, _Dev(), limit=20)
    check("limit=0 返回全部 40 个坐标", len(allc) == 40, f"{len(allc)}")
    check("默认 limit 仍截断到 20", len(top) == 20, f"{len(top)}")

    st.devices.pop(did, None)

    if failures:
        print(f"\n失败 {len(failures)} 项：{failures}")
        return 1
    print("\n全部通过：规格页先探云端再渲染，读不到的数据不再显示")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
