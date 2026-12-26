# -*- coding: utf-8 -*-
"""数据模型：设备 / 房间 / 场景 / 自动化 / 消息"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class DeviceKind(str, Enum):
    LIGHT = "light"
    AC = "ac"
    VACUUM = "vacuum"
    PURIFIER = "purifier"
    HUMIDIFIER = "humidifier"
    FAN = "fan"
    CURTAIN = "curtain"
    PLUG = "plug"
    SENSOR = "sensor"
    LOCK = "lock"
    SPEAKER = "speaker"
    KETTLE = "kettle"
    CAM = "cam"


# 设备类型展示信息
KIND_INFO: dict[DeviceKind, dict] = {
    DeviceKind.LIGHT:      dict(label="照明", icon="light_on", icon_off="light", tint="#FFB020"),
    DeviceKind.AC:         dict(label="空调", icon="ac", icon_off="ac", tint="#3478F6"),
    DeviceKind.VACUUM:     dict(label="扫地机器人", icon="vacuum", icon_off="vacuum", tint="#1FBFD3"),
    DeviceKind.PURIFIER:   dict(label="空气净化器", icon="purifier", icon_off="purifier", tint="#2FC25B"),
    DeviceKind.HUMIDIFIER: dict(label="加湿器", icon="humidifier", icon_off="humidifier", tint="#4FA8FF"),
    DeviceKind.FAN:        dict(label="风扇", icon="fan", icon_off="fan", tint="#8E72FF"),
    DeviceKind.CURTAIN:    dict(label="窗帘", icon="curtain", icon_off="curtain", tint="#FF8A1F"),
    DeviceKind.PLUG:       dict(label="插座", icon="plug", icon_off="plug", tint="#3478F6"),
    DeviceKind.SENSOR:     dict(label="传感器", icon="sensor", icon_off="sensor", tint="#1FBFD3"),
    DeviceKind.LOCK:       dict(label="门锁", icon="lock_dev", icon_off="lock_dev", tint="#20242B"),
    DeviceKind.SPEAKER:    dict(label="音箱", icon="speaker", icon_off="speaker", tint="#8E72FF"),
    DeviceKind.KETTLE:     dict(label="电水壶", icon="kettle", icon_off="kettle", tint="#FF8A1F"),
    DeviceKind.CAM:        dict(label="摄像机", icon="cam", icon_off="cam", tint="#79808A"),
}

# 有“开/关”语义的类型：传感器只上报读数、门锁是开锁/上锁，都不给电源键
POWERABLE_KINDS = frozenset({
    DeviceKind.LIGHT, DeviceKind.AC, DeviceKind.VACUUM, DeviceKind.PURIFIER,
    DeviceKind.HUMIDIFIER, DeviceKind.FAN, DeviceKind.CURTAIN, DeviceKind.PLUG,
    DeviceKind.SPEAKER, DeviceKind.KETTLE, DeviceKind.CAM,
})

ROOMS = ["客厅", "主卧", "次卧", "书房", "厨房", "阳台"]


@dataclass
class Device:
    id: str
    name: str
    room: str
    kind: DeviceKind
    online: bool = True
    favorite: bool = False
    props: dict = field(default_factory=dict)

    @property
    def info(self) -> dict:
        return KIND_INFO[self.kind]

    @property
    def kind_label(self) -> str:
        """设备类型中文名：优先小米官方 spec_type，再退本地分类"""
        from ..cloud.bridge import GENERIC_URNS, URN_LABEL
        urn = self.props.get("urn_type", "")
        if urn:
            if urn in URN_LABEL:
                if urn not in GENERIC_URNS:
                    return URN_LABEL[urn]
                # 笼统类型（plug/outlet/switch）说明不了设备是什么：米家把洗衣机、
                # 电饭煲、路由器、功放一律标成 plug，照搬就会全写成「插座」。
                # 改按型号/名称认品类，和图标走同一套规则，文字才不会和图标矛盾。
                from ..icons_native import device_label
                zh = device_label(self.name, self.kind.value,
                                  str(self.props.get("model") or ""))
                return zh or URN_LABEL[urn]
            # 未收录的 urn 不许露出英文：交给 spec 词级翻译，仍无中文则退回本地分类
            from ..pages.spec_device import _cn
            zh = _cn({}, urn.replace("-", " "))
            if zh and not zh.isascii():
                return zh
        return self.info["label"]

    @property
    def tint(self) -> str:
        return self.info["tint"]

    @property
    def icon_name(self) -> str:
        """名称 → 型号 → 类型选图标（洗衣机/路由器/电饭煲/功放在云端都是 plug）"""
        from ..icons_native import device_key
        return device_key(self.name, self.kind.value,
                          str(self.props.get("model") or ""))

    @property
    def powered(self) -> bool:
        return bool(self.props.get("power", False))

    @property
    def can_power(self) -> bool:
        """能不能点电源键：只读设备（温湿度传感器等）和离线设备都没有"""
        return self.online and self.kind in POWERABLE_KINDS

    def get(self, key: str, default=None):
        return self.props.get(key, default)

    # ---- 状态文案（首页卡片副标题） ----
    def status_text(self) -> str:
        p = self.props
        if not self.online:
            return "离线"
        k = self.kind
        if k == DeviceKind.LIGHT:
            if not self.powered:
                return "已关闭"
            if p.get("scene") not in (None, ""):
                return str(p.get("scene"))
            # 亮度是读数，没读到就说「已开启」，不要补一个 100%
            return f"{p['brightness']}%" if "brightness" in p else "已开启"
        if k == DeviceKind.AC:
            if not self.powered:
                return "已关闭"
            mode = p.get("mode_label") or "制冷"
            # 目标温度是用户设定值，可以给默认；这里不涉及传感器读数
            return f"{mode} {p.get('target_temp', 26)}°"
        if k == DeviceKind.VACUUM:
            st = p.get("state", "idle")
            return {"cleaning": "清扫中", "paused": "已暂停", "charging": "充电中",
                    "docked": "待机", "idle": "待机"}.get(st, "待机")
        if k == DeviceKind.PURIFIER:
            if not self.powered:
                return "已关闭"
            # 只有真读到 PM2.5 才显示；没有颗粒物传感的老型号不能补一个 0
            if "pm25" in p:
                return f"PM2.5 {p['pm25']}"
            return "已开启"
        if k == DeviceKind.HUMIDIFIER:
            if not self.powered:
                return "已关闭"
            if "humidity" in p:
                return f"湿度 {p['humidity']}%"
            return "已开启"
        if k == DeviceKind.FAN:
            if not self.powered:
                return "已关闭"
            if "level" in p:
                return f"风速 {p['level']} 档"
            return "已开启"
        if k == DeviceKind.CURTAIN:
            # 开合比例是位置读数，没读到就不要写一个假的 0%
            return f"已打开 {p['open']}%" if "open" in p else "已就绪"
        if k == DeviceKind.PLUG:
            if not self.powered:
                return "已关闭"
            # 只有真的读到了功率才显示；普通通断插座没有计量能力，
            # 显示 0W 或补一个默认值都是在替设备编读数
            if "watts" in p:
                return f"{p['watts']}W"
            return "已开启"
        if k == DeviceKind.SENSOR:
            # 有什么就显示什么：温湿度计报温湿度，门窗/人体传感器只报电量
            bits = []
            if "temperature" in p:
                bits.append(f"{p['temperature']}°")
            if "humidity" in p:
                bits.append(f"{p['humidity']}%")
            if bits:
                return "  ".join(bits)
            return f"电量 {p['battery']}%" if "battery" in p else ""
        if k == DeviceKind.LOCK:
            # 锁没锁是这个界面上最要紧的一条信息，读不到就什么都别写：
            # 默认成「已上锁」会让人以为门是锁着的，比不显示危险得多。
            if "locked" not in p:
                return ""
            return "已上锁" if p["locked"] else "已开锁"
        if k == DeviceKind.SPEAKER:
            return "正在播放" if self.powered else "待机"
        if k == DeviceKind.KETTLE:
            if not self.powered:
                return "已关闭"
            # 水温是读数，没读到就别编一个 42°
            if "temp" in p:
                return f"{p['temp']}° 保温中"
            return "保温中"
        if k == DeviceKind.CAM:
            return "已关闭" if not self.powered else "实时监控中"
        return ""


@dataclass
class SceneAction:
    device_id: str
    prop: str
    value: object


@dataclass
class Scene:
    id: str
    name: str
    icon: str
    colors: tuple[str, str]          # 渐变色
    actions: list[SceneAction] = field(default_factory=list)
    builtin: bool = True


@dataclass
class Automation:
    id: str
    name: str
    icon: str
    condition: str
    action: str
    enabled: bool = True
    builtin: bool = True


@dataclass
class Message:
    id: str
    title: str
    body: str
    time: str
    icon: str
    color: str
    unread: bool = True
