# -*- coding: utf-8 -*-
"""全局数据仓库：设备状态、场景、自动化、消息；含模拟引擎与本地持久化"""

from __future__ import annotations

import json
import os
import random
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from .models import (Automation, Device, DeviceKind, Message, Scene,
                     SceneAction)

# 自检脚本一律离屏跑（tools/*.py 都设了 QT_QPA_PLATFORM=offscreen），
# 它们往 store 里塞假设备再落盘，会把用户真实的 state.json 冲掉。
# 所以离屏时自动改道到临时目录；真要指定目录用 MIHOME_DATA_DIR。
if os.environ.get("MIHOME_DATA_DIR"):
    DATA_DIR = Path(os.environ["MIHOME_DATA_DIR"])
elif os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    DATA_DIR = Path(tempfile.gettempdir()) / "mihome_desktop_offscreen"
else:
    DATA_DIR = Path.home() / ".mihome_desktop"
DATA_FILE = DATA_DIR / "state.json"


class Store(QObject):
    devices_changed = Signal()            # 设备集合变化（增删）
    device_updated = Signal(str)          # 单个设备状态变化
    scenes_changed = Signal()
    automations_changed = Signal()
    messages_changed = Signal()
    env_changed = Signal()                # 环境采样更新（真实曲线）
    toast = Signal(str)

    def __init__(self):
        super().__init__()
        self.home_name = "我的家"
        self.nickname = ""                       # 昵称（云端拉取，可在设置里改）
        self.avatar_path = ""                    # 头像本地缓存路径（源是云端 URL）
        self.avatar_url = ""                     # 云端头像地址
        self.profile_edited = False              # 用户手动改过昵称/头像 → 不再被云端覆盖
        self.weather_place = ""                  # 室外天气城市名（空=未设置，退回室内传感器）
        self.weather_lat = 0.0
        self.weather_lon = 0.0
        self.control_hook: object | None = None   # (device, prop, value) -> None，云端下发入口
        self._timers: list = []                   # 本地定时器（延时关闭等）
        self.env_history: dict[str, list] = {}    # 房间 → [(时间戳, 温度, 湿度), ...] 真实采样
        self.device_history: dict[str, dict] = {}  # did → {"temperature":[(t,v)], "humidity":[...]}
        self.cloud_env: dict[str, dict] = {}       # did → {"temperature": (times, vals), ...} 云端24h
        self.devices: dict[str, Device] = {}
        self.device_order: dict[str, int] = {}     # did → 用户在首页拖出来的次序
        self.room_order: dict[str, int] = {}       # 房间名 → 用户拖房间标签后的次序
        self.scenes: dict[str, Scene] = {}
        self.automations: dict[str, Automation] = {}
        self.messages: list[Message] = []
        self._seq = 100
        self._load()
        self.prune_dangling_scenes()
        # 不再内置演示设备：未登录就是空的，和手机米家一致
        self._sim = QTimer(self)
        self._sim.setInterval(4000)
        self._sim.timeout.connect(self._simulate)
        self._sim.start()

    # ------------------------------------------------------------- 基础
    def _new_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}{self._seq}"

    def device(self, device_id: str) -> Device | None:
        return self.devices.get(device_id)

    def devices_by_room(self, room: str | None = None) -> list[Device]:
        ds = list(self.devices.values())
        if room and room != "全部":
            ds = [d for d in ds if d.room == room]
        return ds

    def sort_key(self, ds: list) -> list:
        """按用户拖出来的顺序排；没排过的排后面（保持云端给的先后）"""
        order = getattr(self, "device_order", None) or {}
        return sorted(ds, key=lambda d: (order.get(d.id, 10 ** 6),
                                         list(self.devices).index(d.id)))

    def move_device(self, device_id: str, before_id: str | None = None) -> None:
        """把设备插到 before_id 之前；before_id 为 None 表示放到末尾。

        顺序按全局存，房间筛选只是取子集，所以房间内拖动不会打乱别的房间。
        """
        if device_id not in self.devices:
            return
        current = [d.id for d in self.sort_key(list(self.devices.values()))]
        current.remove(device_id)
        if before_id in current:
            current.insert(current.index(before_id), device_id)
        else:
            current.append(device_id)
        self.device_order = {did: i for i, did in enumerate(current)}
        self.save()

    def rooms_with_devices(self) -> list[str]:
        """有设备的房间，按用户拖出来的标签顺序；没拖过的排后面（保持云端先后）"""
        seen = []
        for d in self.devices.values():
            if d.room not in seen:
                seen.append(d.room)
        order = self.room_order or {}
        return sorted(seen, key=lambda r: (order.get(r, 10 ** 6), seen.index(r)))

    def move_room(self, room: str, before: str | None = None) -> None:
        """把房间标签插到 before 之前；before 为 None 表示放到末尾。"""
        current = self.rooms_with_devices()
        if room not in current:
            return
        current.remove(room)
        if before in current:
            current.insert(current.index(before), room)
        else:
            current.append(room)
        self.room_order = {r: i for i, r in enumerate(current)}
        self.save()

    # ------------------------------------------------------------- 控制
    @staticmethod
    def _same_value(a, b) -> bool:
        """两个属性值是否等价。

        云端与控件往返的类型不一致（True vs 1、"1" vs 1、2 vs 2.0），
        直接 == 会把「没变」误判成「变了」，所以先按数值比。
        """
        if a is b or a == b:
            return True
        try:
            return float(a) == float(b)
        except (TypeError, ValueError):
            return False

    def set_prop(self, device_id: str, prop: str, value, *, silent: bool = False,
                 from_cloud: bool = False):
        d = self.devices.get(device_id)
        if d is None:
            return
        # 值没变就什么都不做。
        # 设备页把云端读数同步回控件时，控件会照常发信号，处理函数又调回这里 ——
        # 于是「打开一个设备页」就等于「把当前状态重新下发一遍云端」，
        # 会真的去开关用户家里的灯和插座（2026-11-01 事故）。
        # 同步时写回的一定是刚从云端读到的同一个值，这里拦住就断了整条回路。
        if prop in d.props and self._same_value(d.props[prop], value):
            return
        d.props[prop] = value
        self.device_updated.emit(device_id)
        if not silent:
            self.save()
        if not from_cloud and self.control_hook is not None:
            self.control_hook(d, prop, value)

    def set_props(self, device_id: str, **kv):
        d = self.devices.get(device_id)
        if d is None:
            return
        changed = {k: v for k, v in kv.items()
                   if k not in d.props or not self._same_value(d.props[k], v)}
        if not changed:
            return
        d.props.update(changed)
        self.device_updated.emit(device_id)
        self.save()
        if self.control_hook is not None:
            for prop, value in changed.items():
                self.control_hook(d, prop, value)

    def toggle_power(self, device_id: str) -> bool:
        d = self.devices.get(device_id)
        if d is None:
            return False
        d.props["power"] = not d.powered
        self.device_updated.emit(device_id)
        self.save()
        if self.control_hook is not None:
            self.control_hook(d, "power", d.props["power"])
        return d.powered

    def rename_device(self, device_id: str, name: str):
        d = self.devices.get(device_id)
        if d:
            d.name = name.strip() or d.name
            self.devices_changed.emit()
            self.save()

    def toggle_favorite(self, device_id: str):
        d = self.devices.get(device_id)
        if d:
            d.favorite = not d.favorite
            self.device_updated.emit(device_id)
            self.save()

    def add_device(self, name: str, room: str, kind: DeviceKind, props: dict | None = None) -> Device:
        d = Device(id=self._new_id("d"), name=name, room=room, kind=kind,
                   props=props or dict(kind.default_props() if hasattr(kind, "default_props") else {}))
        if not d.props:
            d.props = default_props(kind)
        self.devices[d.id] = d
        self.devices_changed.emit()
        self.save()
        return d

    # ------------------------------------------------------------- 场景
    def run_scene(self, scene_id: str) -> Scene | None:
        sc = self.scenes.get(scene_id)
        if not sc:
            return None
        for act in sc.actions:
            d = self.devices.get(act.device_id)
            if d is None:
                continue
            d.props[act.prop] = act.value
            if act.prop != "power":
                d.props["power"] = True
            self.device_updated.emit(act.device_id)
        self.toast.emit(f"已执行『{sc.name}』场景")
        self.save()
        return sc

    def add_scene(self, name: str, icon: str, colors, actions: list[SceneAction]) -> Scene:
        sc = Scene(id=self._new_id("s"), name=name, icon=icon, colors=tuple(colors),
                   actions=actions, builtin=False)
        self.scenes[sc.id] = sc
        self.scenes_changed.emit()
        self.save()
        return sc

    def remove_scene(self, scene_id: str):
        if scene_id in self.scenes:
            del self.scenes[scene_id]
            self.scenes_changed.emit()
            self.save()

    def toggle_automation(self, auto_id: str):
        a = self.automations.get(auto_id)
        if a:
            a.enabled = not a.enabled
            self.automations_changed.emit()
            self.save()

    def add_automation(self, name: str, icon: str, condition: str, action: str) -> Automation:
        a = Automation(id=self._new_id("a"), name=name, icon=icon,
                       condition=condition, action=action, builtin=False)
        self.automations[a.id] = a
        self.automations_changed.emit()
        self.save()
        return a

    def remove_automation(self, auto_id: str):
        if auto_id in self.automations:
            del self.automations[auto_id]
            self.automations_changed.emit()
            self.save()

    # ------------------------------------------------------------- 本地定时
    def record_env(self):
        """按房间采样温湿度（真实数据，供场景页曲线图）；同时记录每台传感器历史"""
        import time as _time
        by_room: dict[str, list] = {}
        for d in self.devices.values():
            if d.kind != DeviceKind.SENSOR:
                continue
            t = d.props.get("temperature")
            h = d.props.get("humidity")
            # 每台设备历史
            hist = self.device_history.setdefault(
                d.id, {"temperature": [], "humidity": []})
            if t is not None:
                hist["temperature"].append((_time.time(), float(t)))
                if len(hist["temperature"]) > 2400:   # 约10小时@15秒
                    del hist["temperature"][:len(hist["temperature"]) - 2400]
            if h is not None:
                hist["humidity"].append((_time.time(), float(h)))
                if len(hist["humidity"]) > 2400:
                    del hist["humidity"][:len(hist["humidity"]) - 2400]
            if t is None and h is None:
                continue
            by_room.setdefault(d.room, []).append(
                (float(t) if t is not None else None,
                 float(h) if h is not None else None))
        if not by_room:
            return
        now = _time.time()
        for room, samples in by_room.items():
            temps = [s[0] for s in samples if s[0] is not None]
            hums = [s[1] for s in samples if s[1] is not None]
            # 只对真有读数的指标求均值：缺失项记 None 而不是 0（否则窗户传感器
            # 这类无湿度设备会把房间湿度拉成 0%，曲线被拉偏）
            avg_t = round(sum(temps) / len(temps), 1) if temps else None
            avg_h = round(sum(hums) / len(hums), 0) if hums else None
            if avg_t is None and avg_h is None:
                continue
            hist = self.env_history.setdefault(room, [])
            hist.append((now, avg_t, avg_h))
            if len(hist) > 120:
                del hist[:len(hist) - 120]
        self.env_changed.emit()

    def device_series(self, device_id: str, metric: str) -> tuple[list, list]:
        """返回某台传感器的 (时间戳列表, 数值列表)"""
        hist = self.device_history.get(device_id, {}).get(metric, [])
        return [p[0] for p in hist], [p[1] for p in hist]

    def room_cloud_series(self, metric: str = "temperature") -> dict[str, list]:
        """按房间聚合云端24h历史（房间内各传感器序列等长对齐平均）"""
        by_room: dict[str, list] = {}
        for d in self.devices.values():
            if d.kind != DeviceKind.SENSOR:
                continue
            series = self.cloud_env.get(d.props.get("did"), {}).get(metric)
            if series and len(series[1]) >= 2:
                by_room.setdefault(d.room, []).append(series[1])
        out: dict[str, list] = {}
        for room, series_list in by_room.items():
            n = min(len(s) for s in series_list)
            if n < 2:
                continue
            out[room] = [sum(s[i] for s in series_list) / len(series_list)
                         for i in range(n)]
        return out

    def env_series(self, metric: str = "temperature") -> dict[str, list]:
        """返回 {房间: [数值...]}（最近采样序列，供曲线图）

        无该指标的房间不进入结果（记录里是 None，曲线不能画成 0）
        """
        out: dict[str, list] = {}
        idx = 1 if metric == "temperature" else 2
        for room, hist in self.env_history.items():
            vals = [point[idx] for point in hist[-48:] if point[idx] is not None]
            if vals:
                out[room] = vals
        return out

    def schedule_power_off(self, device_id: str, seconds: int, label: str = "") -> bool:
        """延时关闭：到点后自动把设备电源设为关闭（真实下发）"""
        d = self.devices.get(device_id)
        if d is None:
            return False
        timer = QTimer(self)
        timer.setSingleShot(True)

        def fire():
            self.set_prop(device_id, "power", False)
            self.add_message("定时执行", f"{d.name} 已按计划关闭{('（' + label + '）') if label else ''}",
                             "timer", "#3478F6")
            try:
                self._timers.remove(timer)
            except ValueError:
                pass
        timer.timeout.connect(fire)
        timer.start(max(1, int(seconds)) * 1000)
        self._timers.append(timer)
        return True

    # ------------------------------------------------------------- 消息
    def add_message(self, title: str, body: str, icon: str, color: str):
        self.messages.insert(0, Message(id=self._new_id("m"), title=title, body=body,
                                        time="刚刚", icon=icon, color=color))
        self.messages_changed.emit()
        self.save()

    def mark_all_read(self):
        for m in self.messages:
            m.unread = False
        self.messages_changed.emit()
        self.save()

    def unread_count(self) -> int:
        return sum(1 for m in self.messages if m.unread)

    # ------------------------------------------------------------- 模拟引擎
    def _simulate(self):
        """让本地/演示设备的读数缓慢漂移。

        云端设备一律跳过：它们的读数由同步每 15 秒真实覆盖一次，本地再每 4 秒
        随机加减一点，等于在真值上撒噪声——数字看起来在跳，却不是任何一次采样，
        用户会以为界面在"实时刷新"。这个引擎只对没有 did 的本地设备有意义。
        """
        for d in self.devices.values():
            if d.props.get("did"):
                continue
            k = d.kind
            if k == DeviceKind.SENSOR:
                # 只让真有读数的传感器漂移；门窗/人体/光照传感器没有温湿度，不能凭空编一个
                has_t = "temperature" in d.props
                has_h = "humidity" in d.props
                if not (has_t or has_h):
                    continue
                if has_t:
                    t = float(d.props["temperature"]) + random.uniform(-0.12, 0.12)
                    d.props["temperature"] = round(max(16.0, min(32.0, t)), 1)
                if has_h:
                    h = float(d.props["humidity"]) + random.uniform(-0.5, 0.5)
                    d.props["humidity"] = round(max(25.0, min(80.0, h)), 0)
                self.device_updated.emit(d.id)
            elif k == DeviceKind.PURIFIER and d.powered:
                # 同理：没有颗粒物传感器的型号不能凭空造一个 PM2.5
                if "pm25" not in d.props:
                    continue
                pm = int(d.props["pm25"] + random.randint(-3, 3))
                d.props["pm25"] = max(3, min(160, pm))
                self.device_updated.emit(d.id)
            elif k == DeviceKind.PLUG and d.powered:
                # 只有规格里真有功率读数的插座才让数值漂移。
                # 不能默认造一个 40W：普通通断插座没有计量能力，
                # 凭空造出来的功率会被当成真实读数显示在卡片和首页上。
                if "watts" not in d.props:
                    continue
                d.props["watts"] = max(5, int(d.props.get("watts", 40) + random.randint(-4, 4)))
                self.device_updated.emit(d.id)
            elif k == DeviceKind.HUMIDIFIER and d.powered:
                # 没有湿度传感的加湿器不能凭空漂移一个湿度
                if "humidity" not in d.props:
                    continue
                h = float(d.props["humidity"]) + random.uniform(-0.3, 0.45)
                d.props["humidity"] = round(max(30.0, min(75.0, h)), 0)
                self.device_updated.emit(d.id)
            elif k == DeviceKind.VACUUM:
                st = d.props.get("state", "idle")
                if st == "cleaning":
                    prog = min(100, int(d.props.get("progress", 0)) + 1)
                    d.props["progress"] = prog
                    d.props["battery"] = max(5, int(d.props.get("battery", 80)) - (1 if prog % 2 == 0 else 0))
                    if prog >= 100:
                        d.props["state"] = "charging"
                    self.device_updated.emit(d.id)
                elif st == "charging":
                    bat = min(100, int(d.props.get("battery", 60)) + 1)
                    d.props["battery"] = bat
                    if bat >= 100:
                        d.props["state"] = "docked"
                    self.device_updated.emit(d.id)

    # ------------------------------------------------------------- 持久化
    def save(self):
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            payload = {
                "home_name": self.home_name,
                "nickname": self.nickname,
                "avatar_path": self.avatar_path,
                "avatar_url": self.avatar_url,
                "profile_edited": self.profile_edited,
                "weather_place": self.weather_place,
                "weather_lat": self.weather_lat,
                "weather_lon": self.weather_lon,
                "seq": self._seq,
                "devices": [vars(d) | {"kind": d.kind.value} for d in self.devices.values()],
                "scenes": [vars(s) | {"actions": [vars(a) for a in s.actions]} for s in self.scenes.values()],
                "automations": [vars(a) for a in self.automations.values()],
                "messages": [vars(m) for m in self.messages],
                "device_order": self.device_order,
                "room_order": self.room_order,
            }
            DATA_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _load(self):
        if not DATA_FILE.exists():
            return
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception:
            return
        self.home_name = data.get("home_name", self.home_name)
        self.nickname = data.get("nickname", self.nickname)
        self.avatar_path = data.get("avatar_path", self.avatar_path)
        self.avatar_url = data.get("avatar_url", self.avatar_url)
        self.profile_edited = data.get("profile_edited", self.profile_edited)
        self.weather_place = data.get("weather_place", self.weather_place)
        self.weather_lat = data.get("weather_lat", self.weather_lat)
        self.weather_lon = data.get("weather_lon", self.weather_lon)
        self._seq = data.get("seq", self._seq)
        for row in data.get("devices", []):
            row = dict(row)
            row["kind"] = DeviceKind(row["kind"])
            self.devices[row["id"]] = Device(**row)
        for row in data.get("scenes", []):
            row = dict(row)
            acts = [SceneAction(**a) for a in row.pop("actions", [])]
            self.scenes[row["id"]] = Scene(actions=acts, **row)
        for row in data.get("automations", []):
            self.automations[row["id"]] = Automation(**row)
        self.messages = [Message(**m) for m in data.get("messages", [])]
        self.device_order = dict(data.get("device_order") or {})
        self.room_order = dict(data.get("room_order") or {})

    def prune_dangling_scenes(self) -> int:
        """删掉引用了不存在设备的场景（早期演示数据残留，点了也执行不了）。

        返回清掉的条数，并落盘，之后 state.json 里就不会再有。
        """
        bad = [s.id for s in self.scenes.values()
               if any(a.device_id not in self.devices for a in s.actions)]
        for sid in bad:
            self.scenes.pop(sid, None)
        if bad:
            self.save()
        return len(bad)



def default_props(kind) -> dict:
    """设备属性的出厂默认值（新设备、缺字段时兜底）

    只放「设定值」，不放「读数」：PM2.5 / 湿度 / 温度 / 功率这类数字必须来自
    规格与云端，本文件写死一个初值等于替设备编读数（用户 m26025 看到没有
    计量能力的插座显示 40W，就是这个坑）。设定值（目标温度、目标湿度、
    档位）没有传感能力要求，可以给默认。
    """
    base = {
        "online": True,
        "power": False,
    }
    extra = {
        "light": {"brightness": 100, "color_temp": 4000,
                  "color": "#FFF3DC", "scene": ""},
        "ac": {"target_temp": 26, "mode": "cool", "mode_label": "制冷",
               "fan": "mid", "swing": False, "sleep": False},
        "vacuum": {"state": "docked", "battery": 100, "progress": 0,
                   "mode": "sweep_mop", "suction": "standard", "water_level": 3},
        "purifier": {"mode": "auto", "level": 2},
        "humidifier": {"target_humidity": 60, "mist": 2, "water": 100},
        "fan": {"level": 3, "max_level": 10, "swing": False,
                "mode": "normal", "timer": 0},
        "curtain": {"position": 100},
        "sensor": {"battery": 90},
        "lock": {"locked": True, "battery": 100},
        "speaker": {"volume": 45},
        "kettle": {"target_temp": 100, "keep_warm": False},
        "cam": {"recording": False},
    }
    key = getattr(kind, "value", str(kind))
    base.update(extra.get(key, {}))
    return base


_INSTANCE = None


def store():
    """全局单例：所有页面共用一个 Store"""
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = Store()
    return _INSTANCE
