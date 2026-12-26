# -*- coding: utf-8 -*-
"""Agent 接入回归测试：快照脱敏 / 控制护栏 / 命令通道 / JSON-RPC / 9 个工具

运行：QT_QPA_PLATFORM=offscreen python -X utf8 tools/test_mcp.py
绝不连真实云端：control_hook 全程是记录函数；命令文件落在隔离的 MIHOME_DATA_DIR。
"""

import json
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["MIHOME_DATA_DIR"] = str(ROOT / "tools" / "_mcp_data")

import app.core.store as S  # noqa: E402
from app.core.models import (Automation, Device, DeviceKind, Scene,  # noqa: E402
                             SceneAction)
from app import agent_api  # noqa: E402
import mcp_server  # noqa: E402


def build_store() -> S.Store:
    S.DATA_FILE = ROOT / "tools" / "_mcp_state.json"
    S._store = None
    st = S.Store()
    st._sim.stop()
    st.devices.clear()
    st.scenes.clear()
    st.automations.clear()
    st.env_history.clear()
    st.home_name = "测试的家"
    st.control_hook = lambda d, p, v: st.sent.append((d.id, p, v))  # 假 hook
    st.sent = []

    st.devices["d1"] = Device(
        id="d1", name="卧室灯", room="卧室", kind=DeviceKind.LIGHT,
        online=True, favorite=True,
        props={"power": True, "brightness": 80, "temperature": 24.5,
               "humidity": 60, "model": "yeelink.light.lamp1",
               "did": "123456", "token": "SECRET_TOKEN", "bssid": "AA:BB"})
    st.devices["d2"] = Device(
        id="d2", name="客厅温湿度计", room="客厅", kind=DeviceKind.SENSOR,
        props={"temperature": 26.0, "humidity": 55, "did": "654321"})
    st.devices["d3"] = Device(
        id="d3", name="书房插座", room="书房", kind=DeviceKind.PLUG,
        online=False, props={"power": False, "did": "999"})
    st.scenes["s1"] = Scene(id="s1", name="回家", icon="home",
                            colors=("#fff", "#000"),
                            actions=[SceneAction("d1", "power", True)])
    st.automations["a1"] = Automation(
        id="a1", name="定时开灯", icon="automation",
        condition="22:10 每天", action="卧室灯 开机", enabled=True)
    st.env_history["卧室"] = [(1, 24.0, 60.0)]
    st.env_history["客厅"] = [(1, 26.0, 55.0)]
    return st


def rpc(method: str, params=None, rid=1):
    return mcp_server.handle({"jsonrpc": "2.0", "id": rid,
                              "method": method, "params": params or {}})


def payload(resp):
    return json.loads(resp["result"]["content"][0]["text"])


def consume_one(st, allowed=True) -> bool:
    """模拟主程序 `_poll_agent_commands`：读一条、删文件、执行、写回执。"""
    paths = sorted(agent_api.commands_dir().glob("*.json"))
    if not paths:
        return False
    p = paths[0]
    try:
        cmd = agent_api.read_command(p)
        cid = str(cmd.get("id") or p.stem)
    except Exception:
        p.unlink(missing_ok=True)
        return True
    p.unlink(missing_ok=True)
    if not allowed:
        res = {"ok": False, "changed": False,
               "message": "未连接小米云，控制指令无法下发，已拒绝"}
    else:
        res = agent_api.apply_command(cmd, st)
    agent_api.write_result(cid, res)
    return True


def mcp_control(name: str, args: dict, st, allowed=True):
    """真跑 MCP 控制工具（会 etc 等回执），后台线程当主程序消费者。"""
    out = {}
    done = threading.Event()

    def server():
        out["r"] = rpc("tools/call", {"name": name, "arguments": args})
        done.set()

    def consumer():
        deadline = time.time() + 6
        while not done.is_set() and time.time() < deadline:
            consume_one(st, allowed)
            time.sleep(0.01)

    t1 = threading.Thread(target=server, daemon=True)
    t2 = threading.Thread(target=consumer, daemon=True)
    t2.start()
    t1.start()
    t1.join(7)
    return payload(out["r"]) if out.get("r") else {"ok": False, "message": "超时无回包"}


def main() -> int:
    failures = []
    st = build_store()
    agent_api.purge_stale_commands()
    agent_api.purge_stale_results()

    # ---------- 快照：脱敏 / 完整性 / 原子写 ----------
    snap = agent_api.build_snapshot(st, {"logged_in": True, "cloud_ok": True})
    ds = {d["id"]: d for d in snap["devices"]}
    if any("token" in d["props"] or "bssid" in d["props"] for d in snap["devices"]):
        failures.append("快照里泄露了 token / bssid")
    if ds["d1"]["model"] != "yeelink.light.lamp1" or ds["d1"]["did"] != "123456":
        failures.append("model/did 标识应保留")
    if snap["meta"]["counts"] != {"devices": 3, "rooms": 3,
                                  "scenes": 1, "automations": 1}:
        failures.append(f"counts 不对：{snap['meta']['counts']}")
    if snap["meta"]["controls_enabled"] is not True:
        failures.append("meta.controls_enabled 必须为 True")
    if len(snap["environment"]["temperature"]["客厅"]) != 1:
        failures.append("客厅温度读数缺失")
    if "书房" in snap["environment"]["temperature"]:
        failures.append("离线设备不该出现在环境读数里")
    if snap["environment"]["humidity_series"]["卧室"] != [60.0]:
        failures.append("环境曲线不对")
    if snap["scenes"][0]["actions"] != [{"device_id": "d1", "prop": "power", "value": True}]:
        failures.append("场景动作序列化不对")

    path = agent_api.snapshot_path()
    agent_api.write_snapshot(path, snap)
    with path.open("r", encoding="utf-8") as f:
        loaded = json.load(f)
    if loaded["meta"]["home"] != "测试的家":
        failures.append("原子写后读回的内容不对")
    if list(path.parent.glob(".agent_*.tmp")):
        failures.append("临时文件没清掉")

    # ---------- 控制护栏：check_command ----------
    def cmd(**kw):
        base = {"id": "c1", "action": "set_prop", "ts": time.time(),
                "device_id": "d1", "prop": "brightness", "value": 50}
        base.update(kw)
        return base

    cases = [
        (cmd(ts=time.time() - 100), "过期"),
        (cmd(action="wipe"), "未知动作"),
        (cmd(device_id="nope"), "未知设备"),
        (cmd(device_id="d3"), "离线设备"),
        (cmd(prop="token"), "凭据字段"),
        (cmd(prop="did"), "只读标识"),
        (cmd(prop="no_such_prop"), "不存在的属性"),
        (cmd(value={"a": 1}), "value 类型"),
        ({"id": "c1", "action": "toggle_power", "ts": time.time(),
          "device_id": "d2"}, "传感器不支持开关"),
    ]
    for c, why in cases:
        if agent_api.check_command(c, st) is None:
            failures.append(f"护栏没拦住：{why}")

    # ---------- 控制执行：apply_command（假 hook，绝不连云端） ----------
    st.sent.clear()
    r = agent_api.apply_command(cmd(prop="brightness", value=50), st)
    if not r["ok"] or not r["changed"] or st.devices["d1"].props["brightness"] != 50:
        failures.append("set_prop 没真正改本地状态")
    if st.sent != [("d1", "brightness", 50)]:
        failures.append(f"control_hook 下发不对：{st.sent}")
    if "异步下发" not in r["message"]:
        failures.append("回执必须如实说明云端异步下发")

    st.sent.clear()
    r2 = agent_api.apply_command(cmd(prop="brightness", value=50), st)
    if r2["changed"] or st.sent:
        failures.append("同值不该重复下发")

    st.sent.clear()
    r3 = agent_api.apply_command(cmd(action="toggle_power", id="c2"), st)
    if not r3["ok"] or st.devices["d1"].props["power"] is not False:
        failures.append("toggle_power 没翻转")
    if st.sent != [("d1", "power", False)]:
        failures.append("toggle_power 没走 control_hook")

    r4 = agent_api.apply_command(cmd(action="toggle_power", id="c3",
                                     device_id="d3"), st)
    if r4["ok"] or "离线" not in r4["message"]:
        failures.append("离线设备应直接拒绝控制")
    if st.sent and st.sent[-1][0] == "d3":
        failures.append("离线设备不该下发到 control_hook")

    # ---------- 命令通道：原子写 / 启动清空 / 回执 ----------
    agent_api.write_command(cmd(id="c_live"))
    if agent_api.read_command(agent_api.command_path("c_live"))["id"] != "c_live":
        failures.append("命令写读不对")
    agent_api.write_result("c_live", {"ok": True})
    rr = agent_api.read_result("c_live")
    if not rr or rr.get("ok") is not True or "done_at" not in rr:
        failures.append("回执写读不对")
    if agent_api.purge_stale_commands() != 1:
        failures.append("启动清空遗留命令数目不对")
    if list(agent_api.commands_dir().glob("*.json")):
        failures.append("清空后仍有命令残留")

    # ---------- MCP：协议帧 / 工具集 ----------
    init = rpc("initialize", {"protocolVersion": "2025-06-18",
                              "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
    if init["result"]["serverInfo"]["name"] != "mihome-desktop":
        failures.append("initialize 返回不对")
    if init["result"]["protocolVersion"] != mcp_server.PROTOCOL:
        failures.append("协议版本不对")
    if mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is not None:
        failures.append("通知不该回包")
    nf = mcp_server.handle({"jsonrpc": "2.0", "id": 7, "method": "nope"})
    if nf["error"]["code"] != -32601:
        failures.append("未知方法应返回 -32601")
    tl = rpc("tools/list")
    names = [t["name"] for t in tl["result"]["tools"]]
    expect = {"get_status", "list_devices", "get_device", "list_rooms",
              "get_environment", "list_scenes", "list_automations",
              "toggle_power", "set_prop"}
    if set(names) != expect:
        failures.append(f"工具集不对：{names}")
    if not any("控制" in t["description"] for t in tl["result"]["tools"]
               if t["name"] in ("toggle_power", "set_prop")):
        failures.append("控制工具 description 应说明会真实改变设备")

    # ---------- MCP：只读工具 ----------
    def call(name, args=None):
        return payload(rpc("tools/call", {"name": name, "arguments": args or {}}))

    status = call("get_status")
    if status["counts"]["devices"] != 3 or status["logged_in"] is not True:
        failures.append("get_status 不对")
    all_dev = call("list_devices")
    if all_dev["total"] != 3 or len(all_dev["devices"]) != 3:
        failures.append("list_devices 默认应返回全部 3 台")
    room = call("list_devices", {"room": "卧室"})
    if room["total"] != 1 or room["devices"][0]["name"] != "卧室灯":
        failures.append("房间筛选不对")
    online = call("list_devices", {"online_only": True})
    if online["total"] != 2:
        failures.append("online_only 不对")
    limited = call("list_devices", {"limit": 1})
    if limited["returned"] != 1:
        failures.append("limit 不对")
    if "props" in all_dev["devices"][0]:
        failures.append("list_devices 摘要不该带完整 props")
    d1 = call("get_device", {"device_id": "d1"})
    if d1["props"].get("brightness") != 80 or "token" in d1["props"]:
        failures.append("get_device 完整属性/脱敏不对")
    miss = rpc("tools/call", {"name": "get_device", "arguments": {"device_id": "xx"}})
    if not miss["result"].get("isError"):
        failures.append("找不到设备应标记 isError")
    rooms = call("list_rooms")
    if {r["name"] for r in rooms} != {"卧室", "客厅", "书房"}:
        failures.append("list_rooms 不对")
    env = call("get_environment")
    if "temperature_series" not in env or "cloud_temperature_series" not in env:
        failures.append("get_environment 缺曲线")
    env_t = call("get_environment", {"metric": "temperature"})
    if set(env_t) != {"readings", "series", "cloud_series"}:
        failures.append("metric 筛选后结构不对")
    scenes = call("list_scenes")
    if scenes[0]["name"] != "回家":
        failures.append("list_scenes 不对")
    autos = call("list_automations")
    if autos[0]["enabled"] is not True:
        failures.append("list_automations 不对")
    bad = rpc("tools/call", {"name": "not_a_tool"})
    if not bad["result"].get("isError"):
        failures.append("未知工具应返回错误")

    # ---------- MCP：控制端到端（后台线程模拟主程序，全程假 hook） ----------
    st.sent.clear()
    cr = mcp_control("set_prop", {"device_id": "d1", "prop": "brightness",
                                  "value": 33}, st)
    if not cr.get("ok") or st.devices["d1"].props["brightness"] != 33:
        failures.append(f"MCP set_prop 端到端失败：{cr}")
    if st.sent != [("d1", "brightness", 33)]:
        failures.append(f"MCP set_prop 下发不对：{st.sent}")

    st.sent.clear()
    cr2 = mcp_control("toggle_power", {"device_id": "d1"}, st)
    if not cr2.get("ok") or st.sent != [("d1", "power", True)]:
        failures.append(f"MCP toggle_power 端到端失败：{cr2} / {st.sent}")

    st.sent.clear()
    cr3 = mcp_control("set_prop", {"device_id": "d1", "prop": "token",
                                   "value": "x"}, st)
    if cr3.get("ok") or st.sent:
        failures.append(f"凭据字段经 MCP 也应该被拒：{cr3}")

    # 未登录（allowed=False）时主程序拒绝，不该只改本地状态
    st.sent.clear()
    cr4 = mcp_control("toggle_power", {"device_id": "d1"}, st, allowed=False)
    if cr4.get("ok") or st.sent:
        failures.append(f"未登录应拒绝控制：{cr4}")

    # ---------- 快照缺失时的友好报错 ----------
    path.unlink(missing_ok=True)
    err = rpc("tools/call", {"name": "get_status"})
    if not err["result"].get("isError") or "快照不存在" not in err["result"]["content"][0]["text"]:
        failures.append("快照缺失应给出清晰提示")

    print(f"工具：{', '.join(names)}")
    print(f"设备：{len(snap['devices'])} 台 / 房间 {len(snap['rooms'])} 个")
    if failures:
        print("\n失败项：")
        for f in failures:
            print("  ✗", f)
        return 1
    print("\n全部通过")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        (ROOT / "tools" / "_mcp_state.json").unlink(missing_ok=True)
        import shutil
        shutil.rmtree(ROOT / "tools" / "_mcp_data", ignore_errors=True)
