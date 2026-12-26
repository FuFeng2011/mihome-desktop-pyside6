"""一次性：用 agent_snapshot.json 重建被误删的 state.json。

背景：安装包静默卸载的 [Code] 段在 /SUPPRESSMSGBOXES 下默认点「是」，
DelTree 删掉了 %USERPROFILE%\\.mihome_desktop（state.json / cookies.json /
spec_cache.json / 头像全部丢失）。快照里仍有 54 台设备的只读视图，可据此还原
设备清单、房间、收藏与排序；登录会话无法还原，需重新登录。
"""
import json
import os
from pathlib import Path

data_dir = Path(os.environ.get("MIHOME_DATA_DIR") or (Path.home() / ".mihome_desktop"))
snap = json.loads((data_dir / "agent_snapshot.json").read_text(encoding="utf-8"))
state_file = data_dir / "state.json"

# props 里被快照脱敏的键，后面云端同步会补回来
devices = []
device_order = {}
for i, d in enumerate(snap["devices"]):
    devices.append({
        "id": d["id"],
        "name": d["name"],
        "room": d["room"],
        "kind": d["kind"],
        "online": bool(d["online"]),
        "favorite": bool(d["favorite"]),
        "props": dict(d.get("props") or {}),
    })
    device_order[d["id"]] = i

room_order = {r["name"]: i for i, r in enumerate(snap["rooms"])}

payload = {
    "home_name": snap["meta"].get("home") or "我的家",
    "nickname": "",
    "avatar_path": "",
    "avatar_url": "",
    "profile_edited": False,
    "weather_place": "",
    "weather_lat": None,
    "weather_lon": None,
    "seq": 100,
    "devices": devices,
    "scenes": [],
    "automations": snap.get("automations") or [],
    "messages": [],
    "device_order": device_order,
    "room_order": room_order,
}

state_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

assert len(devices) == len(snap["devices"]) == 54, len(devices)
assert all({"id", "name", "room", "kind", "props"} <= set(d) for d in devices)
assert state_file.stat().st_size > 1000
print(f"RECOVERED {len(devices)} devices, {len(room_order)} rooms -> {state_file}")
print("rooms:", list(room_order))
