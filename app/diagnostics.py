"""一键问题反馈文件：把排查真正要看的东西收成一份纯文本，落在桌面上。

为什么要有它：这一轮里反复卡在「你那台机器上到底发生了什么」——日志在用户
自己的 `~/.mihome_desktop` 里，够不着；每次都要远程指挥对方开文件夹、找文件、
复制几段发过来。与其这样，不如让程序自己收集一份。

为什么每个值都要过 `_redact`：`cookies.json` 和 `cloud.log` 里会出现
`ssecurity` / `serviceToken` / `passToken`，这些字符串是可以直接换走账号的。
反馈文件是要往外发的，所以只保留「有没有、多长、合不合法」，原值一律替换成
`***(长度)`。设备 `did` 不遮——它是排查「设备有没有同步进来」的关键线索，
单独一个 did 换不走任何东西。

本模块**不依赖 PySide6**：它要能在离屏测试里被单独跑，也要能在打包后由
profile 页直接调用。
"""
from __future__ import annotations

import base64
import io
import json
import os
import platform
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from . import __version__

APP_NAME = "米家桌面版"
APP_VERSION = __version__

CLOUD_LOG_TAIL = 200
ERROR_LOG_TAIL = 120

# 只要这些键出现在 `key=value` 或 `"key": "value"` 里，值就必须被遮掉。
_SENSITIVE = (
    "ssecurity", "servicetoken", "service_token", "passtoken", "pass_token",
    "cuserid", "c_user_id", "userid", "user_id", "sessionid", "session_id",
    "password", "secret", "token",
)

_SENSITIVE_RE = re.compile(
    r'(?i)(["\']?)(%s)\1(\s*[:=]\s*)(["\']?)([^\s"\',}]{6,})'
    % "|".join(re.escape(k) for k in _SENSITIVE))


def _mask(value: str) -> str:
    """长度是排查线索，内容不是。"""
    if len(value) <= 4:
        return "***"
    return f"***(长 {len(value)})"


def _redact(text: str) -> str:
    def repl(m: re.Match) -> str:
        return f"{m.group(1)}{m.group(2)}{m.group(1)}{m.group(3)}{m.group(4)}" \
               f"{_mask(m.group(5))}"
    return _SENSITIVE_RE.sub(repl, text)


def data_dir() -> Path:
    """和 store / mi_cloud 完全一致的三档规则，别再各写一份。"""
    env = os.environ.get("MIHOME_DATA_DIR")
    if env:
        return Path(env)
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return Path(tempfile.gettempdir()) / "mihome_desktop_offscreen"
    return Path.home() / ".mihome_desktop"


def desktop_dir() -> Path:
    """桌面；被重定向到 OneDrive 时 Path.home()/Desktop 仍然是对的。"""
    cand = Path.home() / "Desktop"
    return cand if cand.is_dir() else Path.home()


def _load_json(path: Path) -> Any:
    try:
        with io.open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:                                  # noqa: BLE001
        return None


def _stat_line(path: Path) -> str:
    if not path.exists():
        return "不存在"
    try:
        st = path.stat()
        when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))
        return f"{st.st_size:,} 字节，最后写入 {when}"
    except OSError as exc:
        return f"读不到（{exc.__class__.__name__}）"


def _tail(path: Path, lines: int) -> str:
    if not path.exists():
        return "（文件不存在）"
    try:
        with io.open(path, encoding="utf-8", errors="replace") as fh:
            buf = fh.readlines()
    except OSError as exc:
        return f"（读不到：{exc.__class__.__name__}）"
    if not buf:
        return "（空文件）"
    return "".join(buf[-lines:]).rstrip()


def _valid_b64(value: str) -> bool:
    raw = (value or "").strip().strip('"')
    if not raw:
        return False
    try:
        return len(base64.b64decode(raw, validate=True)) > 0
    except Exception:                                  # noqa: BLE001
        return False


def _session_lines(root: Path) -> list[str]:
    cookies = _load_json(root / "cookies.json") or {}
    if not isinstance(cookies, dict):
        cookies = {}
    tok = str(cookies.get("serviceToken") or cookies.get("service_token") or "")
    ssec = str(cookies.get("ssecurity") or "")
    uid = str(cookies.get("userId") or cookies.get("user_id") or "")
    out = [
        f"cookies.json                    {'有' if cookies else '无'}",
        f"serviceToken                    长度 {len(tok)}" + ("" if tok else "（缺失）"),
        f"ssecurity                       长度 {len(ssec)}，"
        f"{'是合法 base64' if _valid_b64(ssec) else '不是合法 base64（会导致启动即同步失败）'}",
        f"账号 userId                     {uid[:4] + '****' + uid[-2:] if len(uid) > 8 else '（缺失）'}",
    ]
    return out


def _kind_dist(devices: list[dict]) -> str:
    tally: dict[str, int] = {}
    for d in devices:
        k = str(d.get("kind") or "?")
        tally[k] = tally.get(k, 0) + 1
    return " / ".join(f"{k} {v}" for k, v in sorted(tally.items(),
                                                     key=lambda kv: -kv[1])) or "（无）"


def _room_dist(devices: list[dict]) -> str:
    tally: dict[str, int] = {}
    for d in devices:
        r = str(d.get("room") or "（空）")
        tally[r] = tally.get(r, 0) + 1
    return " / ".join(f"{r} {v}" for r, v in sorted(tally.items(),
                                                     key=lambda kv: -kv[1])) or "（无）"


def _device_lines(devices: list[dict]) -> list[str]:
    out = []
    for i, d in enumerate(devices, 1):
        props = d.get("props") or {}
        name = str(d.get("name") or "?")
        room = str(d.get("room") or "（空）")
        kind = str(d.get("kind") or "?")
        model = str(props.get("model") or "—")
        did = str(props.get("did") or d.get("did") or "—")
        online = "在线" if d.get("online") else "离线"
        split = props.get("split_dids")
        extra = f"  分身 {len(split)}" if split else ""
        out.append(f"[{i:>2}] {name}  |  {room}  |  {kind}  |  {model}  |  "
                   f"{online}  |  did={did}{extra}")
    return out or ["（没有任何设备）"]


def _device_list(store_obj: Any, root: Path) -> list[dict]:
    """优先用内存里的 Store（它才是界面上真正显示的那份），退回 state.json。"""
    rows: list[dict] = []
    if store_obj is not None:
        try:
            for d in store_obj.devices.values():
                rows.append({
                    "name": d.name, "room": d.room, "kind": getattr(d.kind, "value", d.kind),
                    "online": bool(getattr(d, "online", True)),
                    "props": dict(getattr(d, "props", {}) or {}),
                })
        except Exception:                              # noqa: BLE001
            rows = []
    if rows:
        return rows
    state = _load_json(root / "state.json") or {}
    if isinstance(state, dict):
        for d in state.get("devices") or []:
            if isinstance(d, dict):
                rows.append({
                    "name": d.get("name"), "room": d.get("room"),
                    "kind": d.get("kind"), "online": d.get("online", True),
                    "props": d.get("props") or {},
                })
    return rows


def _spec_models(root: Path) -> int:
    spec = _load_json(root / "spec_cache.json")
    return len(spec) if isinstance(spec, dict) else 0


def build_report(store=None, bridge=None, *, generated_at: str | None = None) -> str:
    """把反馈文件的内容拼出来。纯函数，测试可以直接断言里面的字符串。"""
    root = data_dir()
    now = generated_at or time.strftime("%Y-%m-%d %H:%M:%S")
    devices = _device_list(store, root)

    frozen = bool(getattr(sys, "frozen", False))
    exe = sys.executable if frozen else os.path.join(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))), "main.py")

    logged_in = "（未初始化）"
    cloud_ok = "（未初始化）"
    if bridge is not None:
        try:
            logged_in = "是" if bridge.logged_in else "否"
            cloud_ok = "是" if getattr(bridge, "cloud_ok", False) else "否"
        except Exception:                              # noqa: BLE001
            pass

    lines: list[str] = []
    add = lines.append
    add(f"{APP_NAME} · 问题反馈")
    add("=" * 60)
    add(f"生成时间        {now}")
    add("")
    add("── 1. 运行环境 ──")
    add(f"应用版本        {APP_VERSION}")
    add(f"打包运行        {'是（exe）' if frozen else '否（源码运行）'}")
    add(f"程序位置        {exe}")
    add(f"Python          {platform.python_version()}  {platform.architecture()[0]}")
    add(f"操作系统        {platform.platform()}")
    add(f"数据目录        {root}")
    add(f"进程 PID        {os.getpid()}")
    add("")
    add("── 2. 登录状态 ──")
    add(f"界面判定已登录  {logged_in}")
    add(f"云端可用        {cloud_ok}")
    add(f"state.json      {_stat_line(root / 'state.json')}")
    add(f"cookies.json    {_stat_line(root / 'cookies.json')}")
    add(f"cloud.log       {_stat_line(root / 'cloud.log')}")
    add(f"app_error.log   {_stat_line(root / 'app_error.log')}")
    for line in _session_lines(root):
        add(line)
    add("")
    add(f"── 3. 设备清单（共 {len(devices)} 台）──")
    add(f"按类型          {_kind_dist(devices)}")
    add(f"按房间          {_room_dist(devices)}")
    add("")
    for line in _device_lines(devices):
        add(line)
    add("")
    add("── 4. 场景与自动化 ──")
    state = _load_json(root / "state.json") or {}
    scenes = state.get("scenes") if isinstance(state, dict) else None
    autos = state.get("automations") if isinstance(state, dict) else None
    add(f"手动场景        {len(scenes) if isinstance(scenes, list) else '（未知）'}")
    add(f"自动化          {len(autos) if isinstance(autos, list) else '（未知）'}")
    add(f"规格缓存型号    {_spec_models(root)}")
    add("")
    add(f"── 5. cloud.log 最后 {CLOUD_LOG_TAIL} 行 ──")
    add(_redact(_tail(root / "cloud.log", CLOUD_LOG_TAIL)))
    add("")
    add(f"── 6. app_error.log 最后 {ERROR_LOG_TAIL} 行 ──")
    add(_redact(_tail(root / "app_error.log", ERROR_LOG_TAIL)))
    add("")
    add("=" * 60)
    add("以上内容已去掉 token / ssecurity / 密码原值，只保留长度与合法性。")
    add("把这个文件发给我就能继续排查。")
    return "\n".join(lines) + "\n"


def write_report(store=None, bridge=None, dest: Path | None = None) -> Path:
    """生成文件并返回路径。默认落在桌面。"""
    target_dir = dest or desktop_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = target_dir / f"{APP_NAME}-问题反馈-{stamp}.txt"
    text = build_report(store, bridge)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return path
