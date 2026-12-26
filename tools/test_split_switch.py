"""分体开关（一路一个分身）的读写坐标换算

米家把四位开关的每一路拆成独立设备：父 did=2081611148，
分身 did=2081611148.s2/s3/s4/s5，extra.split 里带 parentId + moduleId。
用分身 did 读任何坐标都会回 -704083036（坐标不合法）；正确做法是
「父 did + siid=moduleId + piid」。
"""
import os
import sys

sys.path.insert(0, r"D:\米家桌面版")

from app.core.store import store as get_store          # noqa: E402
from app.cloud.bridge import CloudBridge               # noqa: E402

failures = []


def check(name, ok, detail=""):
    if not ok:
        failures.append(f"{name} {detail}")
        print(f"[FAIL] {name} {detail}")
    else:
        print(f"[ OK ] {name} {detail}")


class FakeDevice:
    def __init__(self, props):
        self.id = "x"
        self.name = "测试"
        self.props = props


class StubClient:
    def __init__(self, specs):
        self._specs = specs

    def spec_for_model(self, model):
        return self._specs.get(model)


class StubBridge:
    def __init__(self, specs):
        self.client = StubClient(specs)
        self._spec_index = {}
        self._readable_cache = {}

    _split_of = CloudBridge._split_of
    _split_did = CloudBridge._split_did
    _real_siid = CloudBridge._real_siid
    _wire = CloudBridge._wire
    _readable_coords = CloudBridge._readable_coords


SWITCH_SPEC = {
    "services": [
        {"iid": 1, "type": "urn:miot-spec-v2:service:device-information:00007801:x:1",
         "properties": []},
        {"iid": 2, "type": "urn:miot-spec-v2:service:switch:0000780C:x:1",
         "properties": [{"iid": 1, "format": "bool", "access": ["read", "write"],
                         "type": "urn:miot-spec-v2:property:on:00000006:x:1"}]},
        {"iid": 3, "type": "urn:miot-spec-v2:service:switch:0000780C:x:2",
         "properties": [{"iid": 1, "format": "bool", "access": ["read", "write"],
                         "type": "urn:miot-spec-v2:property:on:00000006:x:1"}]},
        {"iid": 4, "type": "urn:miot-spec-v2:service:switch:0000780C:x:3",
         "properties": [{"iid": 1, "format": "bool", "access": ["read", "write"],
                         "type": "urn:miot-spec-v2:property:on:00000006:x:1"}]},
        {"iid": 12, "type": "urn:dlx-spec:service:flexible-mode:0000A001:x:1",
         "properties": [{"iid": 1, "format": "bool", "access": ["read", "write"],
                         "type": "urn:dlx-spec:property:flexible-mode-a:00000001:x:1"}]},
    ]
}

bridge = StubBridge({"dlx.switch.md04k": SWITCH_SPEC})

# 1. 分身识别
sub = FakeDevice({"did": "2081611148.s4", "model": "dlx.switch.md04k",
                  "split_parent": "2081611148", "split_module": 4})
check("分身识别", bridge._split_of(sub) == ("2081611148", 4), str(bridge._split_of(sub)))
check("分身 did 用父 did", bridge._split_did(sub) == "2081611148", bridge._split_did(sub))

# 2. siid 换算：switch 服务换成 moduleId，其余不动
check("switch siid 2 → moduleId", bridge._real_siid(sub, 2) == 4, str(bridge._real_siid(sub, 2)))
check("switch siid 4 保持 4", bridge._real_siid(sub, 4) == 4, str(bridge._real_siid(sub, 4)))
check("私有服务 siid 不动", bridge._real_siid(sub, 12) == 12, str(bridge._real_siid(sub, 12)))
check("wire 组合", bridge._wire(sub, 2) == ("2081611148", 4), str(bridge._wire(sub, 2)))

# 3. 可读坐标只取自己那一路
coords = bridge._readable_coords(sub, limit=24)
check("分身只读自己那一路", coords == [(4, 1)], str(coords))

# 4. 非分身不受影响
plain = FakeDevice({"did": "123", "model": "dlx.switch.md04k"})
check("非分身 split 为 None", bridge._split_of(plain) is None)
check("非分身 did 原样", bridge._split_did(plain) == "123", bridge._split_did(plain))
check("非分身 siid 原样", bridge._real_siid(plain, 2) == 2, str(bridge._real_siid(plain, 2)))
coords_plain = StubBridge({"dlx.switch.md04k": SWITCH_SPEC})._readable_coords(plain, limit=24)
check("父设备读全规格", coords_plain == [(2, 1), (3, 1), (4, 1), (12, 1)], str(coords_plain))

# 5. split_module 缺失/非法时不误判
bad = FakeDevice({"did": "a.s1", "model": "dlx.switch.md04k",
                  "split_parent": "a", "split_module": "x"})
check("非法 moduleId 不认分身", bridge._split_of(bad) is None)
bad2 = FakeDevice({"did": "a.s1", "model": "dlx.switch.md04k",
                   "split_parent": "a"})
check("缺 moduleId 不认分身", bridge._split_of(bad2) is None)

# 6. 源码层防回归
src = open(r"D:\米家桌面版\app\cloud\bridge.py", encoding="utf-8").read()
check("解析 split.parentId", 'split.get("parentId")' in src or "split.get('parentId')" in src)
check("解析 split.moduleId", 'split.get("moduleId")' in src or "split.get('moduleId')" in src)
check("保存 split_parent", '"split_parent"' in src)
check("保存 split_module", '"split_module"' in src)
check("send_control 用 _split_did", "real_did = self._split_did(device)" in src)
check("pull_device_full 用 _split_did", "did = self._split_did(dev)" in src)
check("规格页传 device 给 spec_controls", "spec_controls(model, self.device)" in
      open(r"D:\米家桌面版\app\pages\spec_device.py", encoding="utf-8").read())

print()
if failures:
    print(f"失败 {len(failures)} 项：")
    for f in failures:
        print("  -", f)
    sys.exit(1)
print("全部通过：分体开关按 parentId + moduleId 换算读写坐标")
