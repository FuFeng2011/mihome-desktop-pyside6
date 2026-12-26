# -*- coding: utf-8 -*-
"""Agent 通道：Qt 进程内存 <-> 独立 MCP server，只用文件当桥。

读：主程序把设备/环境/场景聚合成 agent_snapshot.json，MCP server 只读。
写：MCP server 往 agent_commands/ 投一条带时间戳的命令，主程序轮询执行，
    把结果写进 agent_results/ 由 MCP server 取回。

安全约束（2026-11-01 曾误动过用户真实设备，这里一寸都不能松）：
- 命令带 ts，超时 COMMAND_TTL 一律拒绝执行；
- 主程序启动时清空全部遗留命令，杜绝「关机期间堆积、开机突然开灯」；
- 只允许写设备 props 里已存在、且不在只读/凭据名单里的属性；
- 回执如实说明「云端异步下发」，绝不谎报设备已成功改变。

本模块不依赖 PySide6，可被系统 Python 直接导入。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from . import __version__

SNAPSHOT_NAME = "agent_snapshot.json"
COMMANDS_DIRNAME = "agent_commands"
RESULTS_DIRNAME = "agent_results"

COMMAND_TTL = 15.0          # 命令有效期（秒）；超时拒绝，防止陈旧重放
RESULT_TTL = 300.0          # 回执保留 5 分钟，之后自动清理
POLL_INTERVAL = 200         # 主程序轮询命令目录的间隔（毫秒）
RESULT_WAIT = 10.0          # MCP server 等回执的最长时间（秒）


def python_exe() -> str:
    """MCP 客户端配置里 `command` 该填什么。

    别写裸 `python`。客户端（Claude Desktop、Cherry Studio 之类）启动子进程时
    用的是它自己继承来的 PATH，不是用户在终端里那套 —— 用户从开始菜单点开的
    图形程序，PATH 往往只有 System32 和 WindowsApps。WindowsApps 里那个
    `python.exe` 还是商店的转发桩，跑起来直接弹商店。两种情况下 MCP server
    起不来，而客户端只会显示「连接失败」或者干脆什么都不显示，很难查。
    所以这里给出能验明的绝对路径，找不到才退回裸名字。
    """
    if not getattr(sys, "frozen", False) and sys.executable:
        # 源码运行时 sys.executable 就是真解释器
        if Path(sys.executable).name.lower().startswith("python"):
            return sys.executable

    cands: list[str] = []
    for name in ("python.exe", "python3.exe", "python", "python3"):
        found = shutil.which(name)
        if found:
            cands.append(found)
    # 商店转发桩是个 0 字节的 App Execution Alias，排在最后
    aliased = [c for c in cands if "windowsapps" in c.lower()]
    cands = [c for c in cands if "windowsapps" not in c.lower()] + aliased

    roots = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python",
        Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Python",
        Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Python",
        Path("C:/Python"),
    ]
    for root in roots:
        try:
            dirs = sorted((p for p in root.iterdir() if p.is_dir()),
                          key=lambda p: p.name, reverse=True)
        except OSError:
            continue
        for d in dirs:
            exe = d / "python.exe"
            if exe.is_file():
                cands.append(str(exe))

    for c in cands:
        if Path(c).is_file():
            return c
    return "python"


def mcp_command_line(script: str) -> dict:
    """给客户端粘贴的 mcpServers 片段（不含外壳，调用方自己包）。"""
    return {"command": python_exe(), "args": [script]}


# ponytail: 200ms 全局轮询（而非 QFileSystemWatcher）。空转一次 listdir 的代价
# 可忽略，换来 rename/新建文件在各种 Windows 状态下的确定性。设备量再大也够用。


# 与 app/core/store.py 的 DATA_DIR 保持同一套规则（离屏自检自动改道临时目录）
def data_dir() -> Path:
    if os.environ.get("MIHOME_DATA_DIR"):
        return Path(os.environ["MIHOME_DATA_DIR"])
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return Path(tempfile.gettempdir()) / "mihome_desktop_offscreen"
    return Path.home() / ".mihome_desktop"


def snapshot_path() -> Path:
    return data_dir() / SNAPSHOT_NAME


def commands_dir() -> Path:
    return data_dir() / COMMANDS_DIRNAME


def results_dir() -> Path:
    return data_dir() / RESULTS_DIRNAME


def command_path(cid: str) -> Path:
    return commands_dir() / (cid + ".json")


def result_path(cid: str) -> Path:
    return results_dir() / (cid + ".json")


def _atomic_json(path: Path, data: dict) -> None:
    """同目录临时文件 + os.replace，避免读方读到写了一半的 JSON。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".agent_", suffix=".tmp",
                               dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"),
                      default=str)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_snapshot(path: Path, data: dict) -> None:
    _atomic_json(path, data)


def write_command(cmd: dict) -> None:
    _atomic_json(command_path(cmd["id"]), cmd)


def read_command(path: Path) -> dict:
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


def write_result(cid: str, res: dict) -> None:
    out = dict(res)
    out["id"] = cid
    out["done_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    _atomic_json(result_path(cid), out)


def read_result(cid: str) -> dict | None:
    p = result_path(cid)
    if not p.exists():
        return None
    try:
        with p.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def purge_stale_commands() -> int:
    """启动时无条件清空遗留命令。宁可让那几条请求超时，也不能重放。"""
    n = 0
    for p in commands_dir().glob("*.json"):
        try:
            p.unlink()
            n += 1
        except OSError:
            pass
    return n


def purge_stale_results() -> int:
    n = 0
    now = time.time()
    for p in results_dir().glob("*.json"):
        try:
            if now - p.stat().st_mtime > RESULT_TTL:
                p.unlink()
                n += 1
        except OSError:
            pass
    return n


# ---------------------------------------------------------------- 写校验
# 云端设备 props 里的凭据与网络标识，不进快照，也不允许 Agent 写
_HIDDEN = {"token", "bssid", "ssid", "mac", "localip", "ip",
           "ssecurity", "password", "secret"}

READONLY_PROPS = frozenset(_HIDDEN | {
    "did", "model", "home_id", "online", "parent_id", "parent_model",
    "urn_type", "name", "room", "favorite",
})


def check_command(cmd: dict, st) -> str | None:
    """返回拒绝原因；None 表示可安全执行。设备/属性级校验都在这里做一次。"""
    if not isinstance(cmd, dict):
        return "命令不是对象"
    if not isinstance(cmd.get("id"), str) or not cmd["id"]:
        return "缺少命令 id"
    action = cmd.get("action")
    if action not in ("set_prop", "toggle_power"):
        return f"未知动作 {action}"
    ts = cmd.get("ts")
    if not isinstance(ts, (int, float)):
        return "缺少时间戳"
    if abs(time.time() - float(ts)) > COMMAND_TTL:
        return "命令已过期（超过 15 秒），已拒绝执行"
    did = cmd.get("device_id")
    if not isinstance(did, str) or not did:
        return "缺少 device_id"
    d = st.devices.get(did)
    if d is None:
        return f"找不到设备 {did}，先用 list_devices 取 id"
    # 与界面一致：离线设备不提供电源控制（models.Device.can_power = online and kind）
    if not bool(d.online):
        return f"『{d.name}』当前显示离线，已拒绝控制（可先确认设备在线）"
    if action == "toggle_power":
        if not bool(d.can_power):
            return f"『{d.name}』不支持开关"
        return None
    prop = cmd.get("prop")
    if not isinstance(prop, str) or not prop:
        return "缺少 prop"
    if prop in READONLY_PROPS or str(prop).lower() in _HIDDEN:
        return f"属性 {prop} 只读，不允许写入"
    if prop == "power" and not bool(d.can_power):
        return f"『{d.name}』不支持开关"
    if prop not in d.props:
        return f"『{d.name}』没有属性 {prop}（先用 get_device 看它实际有哪些属性）"
    v = cmd.get("value")
    if v is None or not isinstance(v, (bool, int, float, str)):
        return "value 只能是 bool / 数字 / 字符串"
    if isinstance(v, str) and len(v) > 128:
        return "value 字符串过长"
    return None


def apply_command(cmd: dict, st) -> dict:
    """校验 + 执行一条命令。调用方负责写回执、删命令文件。

    注意：st.set_prop / st.toggle_power 会调到 control_hook（真云端下发）。
    任何测试都必须把 control_hook 换成记录函数或 None。
    """
    err = check_command(cmd, st)
    if err:
        return {"ok": False, "changed": False, "message": err}
    d = st.devices[cmd["device_id"]]
    if cmd["action"] == "toggle_power":
        before = bool(d.powered)
        st.toggle_power(d.id)
        msg = f"已翻转『{d.name}』电源：{before} → {bool(d.powered)}"
        changed = True
    else:
        prop, value = cmd["prop"], cmd["value"]
        changed = (prop not in d.props
                   or not st._same_value(d.props.get(prop), value))
        st.set_prop(d.id, prop, value)
        if changed:
            msg = (f"已下发『{d.name}』{prop}={value}：本地状态已更新，"
                   "云端为异步下发，本回执不代表云端已确认")
        else:
            msg = f"『{d.name}』{prop} 当前已是 {value}，未重复下发"
    return {"ok": True, "changed": changed, "message": msg}


# ---------------------------------------------------------------- 只读快照
def _device(d) -> dict:
    props = {k: v for k, v in d.props.items()
             if str(k).lower() not in _HIDDEN}
    return {
        "id": d.id,
        "name": d.name,
        "room": d.room,
        "kind": d.kind.value,
        "type": d.info.get("label", ""),
        "model": props.get("model", ""),
        "did": props.get("did", ""),
        "online": bool(d.online),
        "favorite": bool(d.favorite),
        "powered": bool(d.powered),
        "can_power": bool(d.can_power),
        "status": d.status_text(),
        "props": props,
    }


def _room_readings(devices, key: str) -> dict:
    """按房间列出真实读数。不做平均、不补 0：Agent 自己判断哪些可信。"""
    out: dict[str, list] = {}
    for d in devices.values():
        if not d.online:
            continue
        v = d.props.get(key)
        if v is None:
            continue
        out.setdefault(d.room, []).append({
            "device_id": d.id, "name": d.name,
            "kind": d.kind.value, "value": v,
        })
    return out


def build_snapshot(st, meta: dict | None = None) -> dict:
    meta = meta or {}
    devices = [_device(d) for d in st.devices.values()]
    rooms = st.rooms_with_devices()
    scenes = [{
        "id": s.id, "name": s.name, "icon": s.icon, "builtin": s.builtin,
        "actions": [{"device_id": a.device_id, "prop": a.prop, "value": a.value}
                    for a in s.actions],
    } for s in st.scenes.values()]
    automations = [{
        "id": a.id, "name": a.name, "icon": a.icon,
        "condition": a.condition, "action": a.action,
        "enabled": a.enabled, "builtin": a.builtin,
    } for a in st.automations.values()]
    return {
        "meta": {
            "app": "米家桌面版",
            "version": __version__,
            "controls_enabled": True,
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "generated_ts": time.time(),
            "home": st.home_name,
            "logged_in": bool(meta.get("logged_in")),
            "cloud_ok": bool(meta.get("cloud_ok")),
            "counts": {
                "devices": len(devices), "rooms": len(rooms),
                "scenes": len(scenes), "automations": len(automations),
            },
        },
        "rooms": [{"name": r,
                   "count": sum(1 for x in devices if x["room"] == r)}
                  for r in rooms],
        "devices": devices,
        "environment": {
            "temperature": _room_readings(st.devices, "temperature"),
            "humidity": _room_readings(st.devices, "humidity"),
            "temperature_series": st.env_series("temperature"),
            "humidity_series": st.env_series("humidity"),
            "cloud_temperature_series": st.room_cloud_series("temperature"),
            "cloud_humidity_series": st.room_cloud_series("humidity"),
        },
        "scenes": scenes,
        "automations": automations,
    }
