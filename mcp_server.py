# -*- coding: utf-8 -*-
"""米家桌面版 · MCP server（stdio / JSON-RPC 2.0，零第三方依赖）

用系统 Python 跑，不进 GUI exe：
    python mcp_server.py

客户端配置示例（MCP 配置文件的 mcpServers 里）：
    "mihome": {
      "command": "python",
      "args": ["<项目目录>/mcp_server.py"]
    }

查询数据来自米家桌面版运行时发布的 agent_snapshot.json。
控制指令写入 agent_commands/，由主程序（Qt 进程）在 200ms 内取走执行，
结果写回 agent_results/。本服务不连接小米云、不持有任何凭据。

控制护栏：命令带时间戳、15 秒过期、开机清空遗留命令、只写设备已有的非凭据属性、
云端异步下发（回执不代表云端已确认）。
"""

from __future__ import annotations

import json
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app import agent_api as A  # noqa: E402

SERVER_INFO = {"name": "mihome-desktop", "version": A.__version__}
PROTOCOL = "2025-06-18"

READ_ONLY_NOTE = "只读工具，不会修改任何设备状态。"
WRITE_NOTE = ("控制工具：会真实改变设备状态。命令 15 秒内有效、过期拒绝；"
              "云端为异步下发，回执只代表本地已受理，不代表云端已确认。")


def _load() -> dict:
    p = A.snapshot_path()
    if not p.exists():
        raise RuntimeError(
            f"快照不存在：{p}。请先启动米家桌面版并登录；"
            "若已启动，等一次云端同步（约 15 秒）后再试。")
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def _text(obj) -> dict:
    return {"content": [{"type": "text",
                         "text": json.dumps(obj, ensure_ascii=False, indent=2)}]}


def _err(msg: str) -> dict:
    return {"content": [{"type": "text", "text": msg}], "isError": True}


def _summary(d: dict) -> dict:
    return {k: d.get(k) for k in
            ("id", "name", "room", "kind", "type", "model", "online",
             "favorite", "powered", "can_power", "status")}


def _bounded(v, lo: int, hi: int, default: int) -> int:
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def _submit(action: str, fields: dict) -> dict:
    """投一条命令，轮询等主程序回执。回执里的 message 由主程序如实生成。"""
    cid = uuid.uuid4().hex
    A.write_command({"id": cid, "action": action, "ts": time.time(), **fields})
    deadline = time.time() + A.RESULT_WAIT
    step = A.POLL_INTERVAL / 1000.0
    while time.time() < deadline:
        res = A.read_result(cid)
        if res is not None:
            try:
                A.result_path(cid).unlink()
            except OSError:
                pass
            return res
        time.sleep(step)
    return {"ok": False, "changed": False,
            "message": "等待执行回执超时（10 秒）。米家桌面版可能没在运行，"
                       "或命令已过期被丢弃。命令不会重复执行；请检查程序状态后重试。"}


TOOLS = [
    {
        "name": "get_status",
        "description": "查看米家桌面版的整体状态：是否已登录、家名、设备/房间/场景数量、快照生成时间。"
                       + READ_ONLY_NOTE,
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_devices",
        "description": "列出设备摘要（id/名称/房间/类型/在线/开关/状态文案）。"
                       "可按房间筛选，默认最多返回 50 台；要单台完整属性请用 get_device。"
                       + READ_ONLY_NOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "room": {"type": "string", "description": "房间名，留空表示全部房间"},
                "online_only": {"type": "boolean", "description": "只返回在线设备，默认 false"},
                "limit": {"type": "integer", "description": "返回上限，1-200，默认 50"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_device",
        "description": "按 id 取一台设备的完整信息，包含它当前上报的全部属性（已剔除 token 等凭据）。"
                       "控制前用它确认属性名与当前值。" + READ_ONLY_NOTE,
        "inputSchema": {
            "type": "object",
            "properties": {"device_id": {"type": "string", "description": "设备 id，来自 list_devices"}},
            "required": ["device_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_rooms",
        "description": "列出有设备的房间及每个房间的设备数量。" + READ_ONLY_NOTE,
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_environment",
        "description": "读温湿度：按房间列出各设备的真实读数（无数据的设备/房间不会出现），"
                       "以及室内采样序列与云端 24 小时曲线。metric 可填 temperature / humidity，"
                       "留空返回全部。" + READ_ONLY_NOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "metric": {"type": "string", "enum": ["temperature", "humidity"],
                           "description": "留空返回全部指标"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "list_scenes",
        "description": "列出已保存的场景及其动作（只列，不执行）。" + READ_ONLY_NOTE,
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_automations",
        "description": "列出自动化规则（条件、动作、是否启用）。" + READ_ONLY_NOTE,
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "toggle_power",
        "description": "翻转一台设备的电源（开→关 / 关→开）。"
                       "先用 list_devices 确认 device_id 且 can_power=true。" + WRITE_NOTE,
        "inputSchema": {
            "type": "object",
            "properties": {"device_id": {"type": "string", "description": "设备 id，来自 list_devices"}},
            "required": ["device_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "set_prop",
        "description": "写入一台设备已有的某个属性（如亮度/色温/档位/目标湿度）。"
                       "属性名必须先用 get_device 确认存在于 props；只读与凭据属性会被拒绝。" + WRITE_NOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "device_id": {"type": "string", "description": "设备 id，来自 list_devices"},
                "prop": {"type": "string", "description": "属性名，必须已出现在 get_device 的 props 里"},
                "value": {"type": ["boolean", "integer", "number", "string"],
                          "description": "写入值；布尔/数字/短字符串，字符串 ≤128 字符"},
            },
            "required": ["device_id", "prop", "value"],
            "additionalProperties": False,
        },
    },
]


def call_tool(name: str, args: dict) -> dict:
    # 控制工具不读快照：主程序没发布快照时也可能正在消费命令
    if name == "toggle_power":
        return _text(_submit("toggle_power", {"device_id": str(args.get("device_id", ""))}))
    if name == "set_prop":
        return _text(_submit("set_prop", {
            "device_id": str(args.get("device_id", "")),
            "prop": str(args.get("prop", "")),
            "value": args.get("value"),
        }))
    snap = _load()
    if name == "get_status":
        return _text(snap["meta"])
    if name == "list_devices":
        ds = snap["devices"]
        room = args.get("room")
        if room:
            ds = [d for d in ds if d["room"] == room]
        if args.get("online_only"):
            ds = [d for d in ds if d["online"]]
        limit = _bounded(args.get("limit"), 1, 200, 50)
        return _text({"total": len(ds), "returned": min(len(ds), limit),
                      "devices": [_summary(d) for d in ds[:limit]]})
    if name == "get_device":
        did = str(args.get("device_id", ""))
        for d in snap["devices"]:
            if d["id"] == did:
                return _text(d)
        return _err(f"找不到设备 {did}，先用 list_devices 取 id。")
    if name == "list_rooms":
        return _text(snap["rooms"])
    if name == "get_environment":
        env = snap["environment"]
        metric = args.get("metric")
        if metric in ("temperature", "humidity"):
            return _text({
                "readings": env[metric],
                "series": env[metric + "_series"],
                "cloud_series": env["cloud_" + metric + "_series"],
            })
        return _text(env)
    if name == "list_scenes":
        return _text(snap["scenes"])
    if name == "list_automations":
        return _text(snap["automations"])
    return _err(f"未知工具 {name}")


def handle(req: dict) -> dict | None:
    """返回 None 表示这是一条通知，不需要回包。"""
    method = req.get("method")
    rid = req.get("id")
    if "id" not in req:
        return None                       # notifications/initialized 等
    params = req.get("params") or {}

    if method == "initialize":
        result = {"protocolVersion": PROTOCOL,
                  "capabilities": {"tools": {"listChanged": False}},
                  "serverInfo": SERVER_INFO,
                  "instructions": "米家桌面版接口。可查设备、房间、温湿度、场景与自动化；"
                                  "也可用 toggle_power / set_prop 控制设备。"
                                  "控制前先用 list_devices + get_device 确认 id 与属性名。"
                                  "控制命令 15 秒内有效，云端异步下发，回执只说明本地已受理。"}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            result = call_tool(params.get("name", ""), params.get("arguments") or {})
        except Exception as e:
            result = _err(f"{type(e).__name__}: {e}")
    elif method in ("resources/list", "prompts/list"):
        key = "resources" if method == "resources/list" else "prompts"
        result = {key: []}
    else:
        return {"jsonrpc": "2.0", "id": rid,
                "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _selftest() -> int:
    """给配置排查用：确认「这个解释器能不能跑起这个脚本」。

    客户端配错 command 时的表现是「连不上、但什么都不说」，与其猜，不如让用户
    在 CMD 里跑一次 `python mcp_server.py --selftest`，能打印 OK 就说明解释器
    与脚本这一侧没问题，剩下的只可能是客户端自己的环境。
    """
    import importlib.util
    lines = [f"python  {sys.version.split()[0]}  {sys.executable}"]
    lines.append(f"script  {Path(__file__).resolve()}")
    ok = True
    for mod in ("app", "app.agent_api"):
        found = importlib.util.find_spec(mod) is not None
        lines.append(f"import  {mod}  {'ok' if found else 'MISSING'}")
        ok = ok and found
    data = A.data_dir()
    lines.append(f"data    {data}  {'exists' if data.is_dir() else 'not created yet'}")
    snap = A.snapshot_path()
    lines.append(f"snapshot {'present' if snap.exists() else 'absent（主程序尚未运行）'}")
    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.write("SELFTEST OK\n" if ok else "SELFTEST FAILED\n")
    sys.stdout.flush()
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv[1:]:
        raise SystemExit(_selftest())
    # 直接走二进制 stdio，绕开 Windows 控制台 GBK 与 any print 污染协议
    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8", "replace").strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            out = {"jsonrpc": "2.0", "id": None,
                   "error": {"code": -32700, "message": "Parse error"}}
        else:
            try:
                out = handle(req)
            except Exception as e:
                out = {"jsonrpc": "2.0", "id": req.get("id"),
                       "error": {"code": -32603, "message": f"{type(e).__name__}: {e}"}}
        if out is not None:
            sys.stdout.buffer.write(
                (json.dumps(out, ensure_ascii=False) + "\n").encode("utf-8"))
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
