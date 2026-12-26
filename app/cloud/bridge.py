# -*- coding: utf-8 -*-
"""云桥：把小米云端设备/状态同步进 Store，并把 UI 控制下发到云端

- 未登录时完全不影响应用（内置模拟引擎继续工作）
- 登录后：gethome（家庭/房间）→ home_device_list（设备）→ miot-spec 映射 → 控制下发
- 首次同步成功后自动用真实设备替换演示设备
"""

from __future__ import annotations

import json
import threading
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from ..core.models import Automation, DeviceKind, Scene
from ..core.store import store, default_props
from .mi_cloud import CloudError, MiCloudClient, log, valid_ssecurity


def safe_emit(signal, *args) -> None:
    """在工作线程里安全地 emit 信号。

    后台线程发出信号时，接收方（或信号宿主的 QObject）可能已经随窗口销毁，
    PySide6 会抛 `RuntimeError: Signal source has been deleted`。工作线程里
    没有事件循环可以接住它，只能就地吞掉——数据本身已经落到 Store，
    界面下次刷新照样能拿到。
    """
    try:
        signal.emit(*args)
    except RuntimeError:
        pass

# 型号关键字 → 设备类型
MODEL_HINTS: list[tuple[tuple[str, ...], DeviceKind]] = [
    (("light", "lamp", "bulb", "strip"), DeviceKind.LIGHT),
    (("aircondition", "air-condition", ".ac", "airc"), DeviceKind.AC),
    (("vacuum", "roborock", "sweeper"), DeviceKind.VACUUM),
    (("purifier",), DeviceKind.PURIFIER),
    (("humidifier",), DeviceKind.HUMIDIFIER),
    (("fan",), DeviceKind.FAN),
    (("curtain", "blind"), DeviceKind.CURTAIN),
    (("lock",), DeviceKind.LOCK),
    (("speaker", "lx", "xiaoai"), DeviceKind.SPEAKER),
    (("kettle",), DeviceKind.KETTLE),
    (("camera", "cam"), DeviceKind.CAM),
    (("sensor", "hygrometer", "magnet", "motion"), DeviceKind.SENSOR),
    (("plug", "outlet", "switch", "ctrl_neutral"), DeviceKind.PLUG),
]

# 小米官方设备类型（spec_type URN 第4段）→ 本地类型。
# 未列出的类型一律走「规格驱动」通用页（gateway/router/scale/fitting/…）
URN_KIND: dict[str, DeviceKind] = {
    "light": DeviceKind.LIGHT,
    "air-conditioner": DeviceKind.AC,
    "vacuum": DeviceKind.VACUUM,
    "air-purifier": DeviceKind.PURIFIER,
    "humidifier": DeviceKind.HUMIDIFIER,
    "fan": DeviceKind.FAN,
    "curtain": DeviceKind.CURTAIN,
    "window-opener": DeviceKind.CURTAIN,
    "lock": DeviceKind.LOCK,
    "door-lock": DeviceKind.LOCK,
    "speaker": DeviceKind.SPEAKER,
    "kettle": DeviceKind.KETTLE,
    "water-heater": DeviceKind.KETTLE,
    "camera": DeviceKind.CAM,
    "temperature-humidity-sensor": DeviceKind.SENSOR,
    "motion-sensor": DeviceKind.SENSOR,
    "contact-sensor": DeviceKind.SENSOR,
    "occupancy-sensor": DeviceKind.SENSOR,
    "light-sensor": DeviceKind.SENSOR,
    "air-condition-outlet": DeviceKind.AC,
    "outlet": DeviceKind.PLUG,
    "plug": DeviceKind.PLUG,
    "switch": DeviceKind.PLUG,
    "power-strip": DeviceKind.PLUG,
}

# 官方类型 → 中文标签（设备卡片副标题/导航副标题用）
URN_LABEL: dict[str, str] = {
    "switch": "开关", "outlet": "插座", "plug": "插座", "power-strip": "插排",
    "light": "照明", "router": "路由器", "gateway": "网关", "scale": "体脂秤",
    "fitting": "充电器", "diffuser": "香氛机", "mosquito-dispeller": "电蚊香",
    "television": "电视", "air-condition-outlet": "空调",
    "temperature-humidity-sensor": "温湿度传感器",
    "motion-sensor": "人体传感器", "contact-sensor": "门窗传感器",
    "magnet-sensor": "门窗传感器",
    "occupancy-sensor": "人体存在传感器", "light-sensor": "光照传感器",
    "door-sensor": "门磁传感器", "water-leak-sensor": "水浸传感器",
    "smoke-sensor": "烟雾报警器", "gas-sensor": "燃气报警器",
    "motion-sensor2": "人体传感器",
    "button": "无线开关", "remote": "遥控器",
    "air-conditioner": "空调", "vacuum": "扫地机器人",
    "air-purifier": "空气净化器", "humidifier": "加湿器", "fan": "风扇",
    "curtain": "窗帘", "window-opener": "开窗器", "lock": "门锁",
    "door-lock": "门锁", "speaker": "音箱", "kettle": "电水壶",
    "water-heater": "热水器", "camera": "摄像机",
    # 家电：这些在小米云端常被标成 plug/outlet/switch，类型段却写得很清楚
    "washer": "洗衣机", "washing-machine": "洗衣机",
    "washer-dryer": "洗烘一体机", "clothes-dryer": "干衣机", "dryer": "干衣机",
    "dishwasher": "洗碗机", "fridge": "冰箱", "refrigerator": "冰箱",
    "water-purifier": "净水器", "waterpurifier": "净水器",
    "range-hood": "油烟机", "hood": "油烟机",
    "microwave": "微波炉", "oven": "烤箱", "steam-oven": "蒸烤箱",
    "air-fryer": "空气炸锅", "airfryer": "空气炸锅",
    "induction-cooker": "电磁炉", "cooker": "电饭煲",
    "rice-cooker": "电饭煲", "pressure-cooker": "电压力锅",
    "juicer": "破壁机", "blender": "破壁机", "soymilk-maker": "豆浆机",
    "dehumidifier": "除湿机", "heater": "取暖器", "warmer": "取暖器",
    "fresh-air": "新风机", "ventilator": "新风机",
    "projector": "投影仪", "doorbell": "门铃",
    "pet-feeder": "喂食器", "cat-litter-box": "猫砂盆",
    "amplifier": "功放", "av-receiver": "功放",
    "water-boiler": "热水器",
}

# 这些官方类型太笼统，不足以说明设备是什么：米家把洗衣机、电饭煲、路由器、
# 功放一律标成 plug/outlet/switch，副标题就会全部写成「插座」。命中这些时
# 改按型号/名称认品类（见 icons_native.device_label）。
GENERIC_URNS: frozenset[str] = frozenset({
    "plug", "outlet", "switch", "power-strip",
    "sensor", "remote", "button", "device", "",
})

# 设备属性映射：内部属性 → (服务关键字, 属性关键字)
PROP_MAP: dict[DeviceKind, dict[str, tuple[str, str]]] = {
    DeviceKind.LIGHT: {
        "power": ("light", "on"),
        "brightness": ("light", "brightness"),
        "color_temp": ("light", "color-temperature"),
        "color": ("light", "color"),
    },
    DeviceKind.AC: {
        "power": ("air-conditioner", "on"),
        "target_temp": ("air-conditioner", "target-temperature"),
        "mode": ("air-conditioner", "mode"),
        "fan": ("air-conditioner", "fan-level"),
        "swing": ("air-conditioner", "vertical-swing"),
        "sleep": ("air-conditioner", "sleep-mode"),
        "eco": ("air-conditioner", "eco"),
    },
    DeviceKind.PURIFIER: {
        "power": ("air-purifier", "on"),
        "pm25": ("air-purifier", "pm2.5-density"),
        "level": ("air-purifier", "fan-level"),
        "mode": ("air-purifier", "mode"),
        "filter_life": ("filter", "filter-life-level"),
    },
    DeviceKind.HUMIDIFIER: {
        "power": ("humidifier", "on"),
        "humidity": ("humidifier", "relative-humidity"),
        "target_humidity": ("humidifier", "target-humidity"),
        "water": ("humidifier", "water-level"),
        # 加湿器也有滤芯（xiaomi.humidifier.4lite 的 filter.filter-life-level）
        "filter_life": ("filter", "filter-life-level"),
    },
    DeviceKind.FAN: {
        "power": ("fan", "on"),
        "level": ("fan", "fan-level"),
        "swing": ("fan", "horizontal-swing"),
        "mode": ("fan", "mode"),
    },
    DeviceKind.CURTAIN: {
        "open": ("curtain", "target-position"),
    },
    DeviceKind.PLUG: {
        "power": ("switch", "on"),
        "watts": ("switch", "electric-power"),
    },
    DeviceKind.SENSOR: {
        "temperature": ("temperature", "temperature"),
        "humidity": ("humidity", "relative-humidity"),
        "battery": ("battery", "battery-level"),
    },
    DeviceKind.VACUUM: {
        "battery": ("battery", "battery-level"),
    },
    # 门锁 / 音箱 / 电水壶 / 摄像机：小米规格不统一，读写走规格页的 "siid.piid" 通用通道；
    # 这里只登记官方规格里语义最稳定的项，避免猜错坐标写坏设备
    DeviceKind.LOCK: {
        "locked": ("lock", "lock-action"),
        "battery": ("battery", "battery-level"),
    },
    DeviceKind.KETTLE: {
        "power": ("kettle", "on"),
        "temp": ("kettle", "target-temperature"),
    },
    DeviceKind.SPEAKER: {
        "volume": ("speaker", "volume"),
    },
    DeviceKind.CAM: {
        "power": ("camera-control", "on"),
    },
}

READ_ONLY = {"pm25", "watts", "temperature", "humidity", "battery", "filter_life"}

# 耗材类属性（米家规格里各品类用的 slug 不一样，统一按 slug 扫规格）
# 键是 miot-spec 的 property slug，值是「我的 → 设备耗材」里显示的名称
CONSUMABLE_SLUGS: dict[str, str] = {
    "filter-life-level": "滤芯",
    "brush-life-level": "主刷",
    "roller-life-level": "滚刷",
    "dust-bag-life-level": "尘袋",
    "detergent-left-level": "清洁液",
    "set-filter-level": "滤芯寿命",
}

# 电量属性：所有品类统一扫，不能只靠 PROP_MAP 里那几个品类
BATTERY_SLUGS = ("battery-level", "battery")

# 实时功率属性：小米把功率挂在 power-consumption 服务下（不在 switch 服务里），
# 所以不能靠 PROP_MAP 的 ("switch", "electric-power") 去查，必须按属性 slug 全规格扫。
# 扫不到就说明这台设备没有计量能力——不给它编读数。
POWER_SLUGS = ("electric-power", "power", "wattage")


# 环境读数：米家规格里的权威属性类型名 → 本地 props 键。
# 空调/风扇/净化器/加湿器也自带环境温湿度，但每家服务名叫法不同，
# 所以不按品类硬编码，直接按属性类型名在整份规格里找。
CLIMATE_SLUGS: dict[str, tuple[str, ...]] = {
    "temperature": ("temperature", "indoor-temperature"),
    "humidity": ("relative-humidity", "indoor-humidity"),
}


def _urn_slug(urn: str) -> str:
    """urn:miot-spec-v2:property:on:00000006:model:1:xxxx → on

    标准 urn 与厂商自建 urn（urn:cddz-spec:property:ctrl:...）的第 4 段都是类型名，
    不能取 [-2]（那是 "1" 或型号串，等于把类型全丢了）。
    """
    parts = (urn or "").split(":")
    if len(parts) > 3:
        return parts[3]
    return parts[-1] if parts else ""


# 场景卡片的渐变配色，按名称关键词挑，认不出就给默认蓝
SCENE_PALETTE: list[tuple[tuple[str, ...], tuple[str, str], str]] = [
    (("回家", "到家", "回家模式"), ("#4FA3FF", "#2B6CE5"), "scene_home"),
    (("离家", "外出", "出门"), ("#5BC8FF", "#2F7BE8"), "scene_out"),
    (("起床", "早安"), ("#FFD25E", "#FF9F0A"), "scene_wake"),
    (("睡", "晚安", "夜间"), ("#7C83FF", "#4B4FC4"), "scene_sleep"),
    (("影", "电影", "观影"), ("#FF7B54", "#C2415B"), "scene_movie"),
    (("阅读", "读书", "看书"), ("#3ECFB2", "#1FA588"), "scene_read"),
    (("聚会", "派对"), ("#FF9F45", "#FF6B35"), "scene_party"),
    (("洗浴", "洗澡", "泡澡"), ("#7FD4FF", "#3D8BE8"), "scene_bath"),
]


def scene_style(name: str) -> tuple[str, tuple[str, str]]:
    """场景名 → (图标名, 渐变色)"""
    for keys, colors, icon in SCENE_PALETTE:
        if any(k in (name or "") for k in keys):
            return icon, colors
    return "scene_home", ("#4FA3FF", "#2B6CE5")


# 米家触发源的 key → 中文描述。值形如 string，用于自动化卡片第二行
TRIGGER_CN: dict[str, str] = {
    "timer.crontab": "定时",
    "device.property": "设备属性变化",
    "device.event": "设备事件",
    "user.click": "手动触发",
    "geo.location": "位置围栏",
    "miclock": "手机",
}


def describe_trigger(raw: dict) -> str:
    """把 scene_trigger.triggers 说成人话，认不出就退回服务端给的 name"""
    items = (raw or {}).get("triggers") or []
    if not items:
        return (raw or {}).get("express", "") and "条件触发" or "无触发条件"
    parts: list[str] = []
    for t in items:
        name = str(t.get("name") or "").strip()
        key = str(t.get("key") or "")
        label = TRIGGER_CN.get(key, "")
        if name and label and label not in name:
            parts.append(f"{name}（{label}）")
        else:
            parts.append(name or label or key or "触发")
    return " 且 ".join(parts)


def describe_actions(raw: dict) -> str:
    """scene_action.actions → 「香氛机 开机」这样的描述"""
    acts = (raw or {}).get("actions") or []
    parts: list[str] = []
    for a in acts[:4]:
        payload = a.get("payload_json") or {}
        dev = str(payload.get("device_name") or payload.get("name") or "").strip()
        what = str(a.get("name") or "").strip()
        if dev and what:
            parts.append(f"{dev} {what}")
        elif what or dev:
            parts.append(what or dev)
        else:
            parts.append("执行动作")
    if len(acts) > 4:
        parts.append(f"等 {len(acts)} 个动作")
    return "、".join(parts) or "无动作"


def parse_scene(raw: dict) -> dict:
    """米家 scene_info_list 的一项 → 页面直接用的一行字典。

    type 不必硬编码：有没有定时触发 / 是否是带条件分支的自动化，看
    scene_trigger 里实际有什么更可靠。手动场景的 triggers 为空。
    """
    sid = str(raw.get("scene_id") or "")
    name = str(raw.get("name") or "未命名场景")
    trig = raw.get("scene_trigger") or {}
    exp = trig.get("express")
    has_trigger = bool(trig.get("triggers"))
    # express=0 表示「全部满足」，没有触发项时它就是手动场景
    is_manual = not has_trigger
    return {
        "id": sid,
        "name": name,
        "manual": is_manual,
        "enabled": bool(raw.get("enable", True)),
        "trigger": describe_trigger(trig),
        "action": describe_actions(raw.get("scene_action")),
        "conditions": len((raw.get("scene_condition") or {}).get("conditions") or []),
        "express": exp,
        "icon_url": str(raw.get("icon_url") or ""),
        "raw": raw,
    }


class CloudBridge(QObject):
    login_done = Signal(bool, str, str)      # ok, message, hint_url
    retrying = Signal(int, int)              # 第几次重试, 总次数
    sync_done = Signal(int)
    sync_failed = Signal(str)
    logged_out = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        store()                     # 确保 Store 单例在主线程创建（QTimer 需要事件循环）
        self.client = MiCloudClient()
        self.home_info: dict[str, str] = {}      # home_id → 名称
        self.room_names: list[str] = []
        self.members: list[dict] = []            # 家庭成员（uid/name/icon/owner）
        self.last_sync_time = ""
        self._spec_index: dict[str, tuple[int, int, list]] = {}
        self._readable_cache: dict[str, list] = {}
        self._spec_ctl_cache: dict[str, list] = {}
        self._climate_cache: dict[str, dict[str, tuple[int, int]]] = {}
        self._probe_cache: dict[str, dict] = {}   # device_id → 云端真的会回值的坐标
        self._cloud_devices: dict[str, dict] = {}
        self._poll = QTimer(self)
        self._poll.setInterval(15000)
        self._poll.timeout.connect(self.sync_once)
        # 验证完成后的自动重试
        self._last_creds: tuple[str, str] | None = None
        self._retry_left = 0
        self._retry_total = 0
        self._retry_timer = QTimer(self)
        self._retry_timer.setSingleShot(True)
        self._retry_timer.timeout.connect(self._retry_once)
        self.login_done.connect(self._after_login)

    # ------------------------------------------------------------ 登录
    def restore(self) -> bool:
        return self.client.restore_session()

    @property
    def logged_in(self) -> bool:
        return bool(self.client.service_token and self.client.ssecurity)

    def login_async(self, username: str, password: str, remember: bool = True):
        if remember:
            self._last_creds = (username, password)

        def work():
            result = self.client.login(username, password)
            safe_emit(self.login_done, bool(result["ok"]), result.get("message", ""),
                                 result.get("hint_url", ""))
        threading.Thread(target=work, daemon=True).start()

    def start_auto_retry(self, tries: int = 30, interval_ms: int = 6000):
        """打开验证链接后调用：验证完成即自动收尾登录（最长约 3 分钟）"""
        self._retry_total = tries
        self._retry_left = tries
        self._retry_timer.start(2500)

    def _retry_once(self):
        if self._retry_left <= 0:
            return
        self._retry_left -= 1
        n = self._retry_total - self._retry_left
        safe_emit(self.retrying, n, self._retry_total)

        def work():
            result = self.client.finish_verification()
            if result.get("ok"):
                safe_emit(self.login_done, True, result.get("message", "验证完成"), "")
                return
            safe_emit(self.login_done, False, result.get("message", "验证尚未完成"), "")
            if self._retry_left > 0:
                self._retry_timer.start(6000)
        threading.Thread(target=work, daemon=True).start()

    def _after_login(self, ok: bool, message: str, hint_url: str = ""):
        if ok:
            self._last_creds = None
            self._retry_left = 0

    def apply_web_session(self, service_token: str, user_id: str = "",
                          pass_token: str = "", ssecurity: str = ""):
        """应用内浏览器登录成功后，把会话凭证注入客户端"""
        c = self.client
        c.service_token = service_token
        # 浏览器侧用正则从页面里抠 ssecurity，抓偏一格就会得到非法 base64。
        # 那种值一旦存进 cookies.json，之后每次启动签名都会抛
        # Invalid base64-encoded string，整轮同步失败却仍显示已登录。
        if ssecurity and not valid_ssecurity(ssecurity):
            log("web-login: 丢弃捕获到的非法 ssecurity（非合法 base64）")
            ssecurity = ""
        if ssecurity:
            c.ssecurity = ssecurity
        if user_id:
            c.user_id = str(user_id)
            c._set_cookie("userId", str(user_id), ".io.mi.com")
        c._set_cookie("serviceToken", service_token, ".io.mi.com")
        if pass_token:
            c.pass_token = pass_token
            c._set_cookie("passToken", pass_token, ".account.xiaomi.com")
        c._save_session()
        if not c.ssecurity and c.pass_token:
            # 浏览器侧没抓到 ssecurity 时，用 passToken 换一份带密钥的会话。
            # 换票是同步网络请求（约 3 秒），必须离开 UI 线程。
            log("web-login: ssecurity missing, exchanging passToken")

            def work():
                result = c.login_by_pass_token()
                if result.get("ok"):
                    safe_emit(self.login_done, True, "登录成功（应用内登录）", "")
                else:
                    self.login_done.emit(
                        False,
                        "已登录但未能补全会话：" + result.get("message", ""),
                        "")
            threading.Thread(target=work, daemon=True).start()
            return
        if not c.ssecurity:
            self.login_done.emit(False,
                                 "已登录但缺少安全密钥（ssecurity），无法同步设备。\n"
                                 "请点击「登录并同步设备」输入账号密码完成一次登录",
                                 "")
            return
        self.login_done.emit(True, "登录成功（应用内登录）", "")

    def logout(self):
        """退出登录：清除会话与云端设备，回到空态（不再恢复演示数据）"""
        self.stop()
        self.client._purge_session_cookies()
        self.client.service_token = ""
        self.client.ssecurity = ""
        try:
            self.client.session_path.unlink(missing_ok=True)
        except Exception:                              # noqa: BLE001
            pass
        self.home_info = {}
        self.room_names = []
        st = store()
        for did in [d.id for d in st.devices.values() if d.props.get("did")]:
            st.devices.pop(did, None)
        st.scenes.clear()
        st.automations.clear()
        # 环境缓存不跟着设备走：不清的话退出登录后首页还挂着上一个账号的曲线
        st.cloud_env.clear()
        st.env_history.clear()
        st.device_history.clear()
        st.nickname = ""
        st.avatar_path = ""
        st.avatar_url = ""
        st.save()
        safe_emit(st.devices_changed)
        st.env_changed.emit()
        st.scenes_changed.emit()
        st.automations_changed.emit()
        log("logout: session cleared, devices emptied")
        self.logged_out.emit()

    def qr_login_url_async(self, on_url, on_error=None):
        """后台取扫码授权的 loginUrl（米家 App 扫码确认后用它完成授权）。

        on_url(login_url) 在主线程回调，直接把内置浏览器指向该地址，
        页面就是小米官方扫码授权页，不需要本地自制二维码。
        """
        def work():
            try:
                data = self.client.qr_start()
                url = str(data.get("login_url") or "")
                if not url:
                    raise RuntimeError("小米未返回授权地址")
            except Exception as exc:                   # noqa: BLE001
                if on_error is not None:
                    QTimer.singleShot(0, lambda e=exc: on_error(f"打开授权页失败：{e}"))
                return
            QTimer.singleShot(0, lambda: on_url(url))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ 同步
    def start(self):
        if self.logged_in and not self._poll.isActive():
            self._poll.start()
            self.sync_once()

    def stop(self):
        self._poll.stop()

    # ---- 云端历史（米家 App 曲线同源接口）
    history_ready = Signal(str, object, object)   # did, (times, temps), (times, hums)

    @staticmethod
    def _scale_series(cur, series: list) -> list:
        """lumi 等老设备历史上报整数×100（2356=23.56°），按当前真实值自动纠正量纲"""
        if not series or cur is None:
            return series
        try:
            cur = float(cur)
            last = float(series[-1][1])
        except (TypeError, ValueError, IndexError):
            return series
        if last <= 0:
            return series
        ratio = cur / last
        # 量纲差100倍级（2356 vs 23.5）才缩放；正常漂移不缩放
        if ratio < 0.05 or ratio > 20:
            return [(t, round(v * ratio, 2)) for t, v in series]
        return series

    def fetch_all_env_history(self, hours: int = 24):
        """后台拉取全部传感器近24h云端历史 → store.cloud_env（首页环境曲线用）"""

        def work():
            st = store()
            fetched = 0
            for d in list(st.devices.values()):
                if d.kind.value != "sensor" or not d.props.get("did"):
                    continue
                # 人在传感器等无温湿度规格的设备跳过（其云端历史本就是空的）
                if d.props.get("temperature") is None and d.props.get("humidity") is None:
                    continue
                did = d.props["did"]
                coords = self._climate_coords(d.props.get("model", ""))
                entry: dict = {}
                for key in ("temperature", "humidity"):
                    # 历史接口的 key 因型号而异：老设备用语义名 temperature，
                    # 新设备只认规格坐标 2.1001 / 2.1。两种都试，取到数据为准。
                    tries = [key]
                    coord = coords.get(key)
                    if coord:
                        tries.append(f"{coord[0]}.{coord[1]}")
                    series = []
                    for k in tries:
                        try:
                            series = self.client.get_device_history(did, k, hours)
                        except Exception as exc:       # noqa: BLE001
                            log(f"env history {d.name}.{k} failed: {exc!r}")
                            continue
                        if series:
                            break
                    series = self._scale_series(d.props.get(key), series)
                    if series:
                        entry[key] = ([p[0] for p in series], [p[1] for p in series])
                if entry:
                    st.cloud_env[did] = entry
                    fetched += 1
            if fetched:
                log(f"env cloud history: {fetched} sensors updated")
                safe_emit(st.env_changed)
        threading.Thread(target=work, daemon=True).start()

    metric_history_ready = Signal(str, str, object)   # did, metric_key, (times, values)
    metric_props_ready = Signal(str, dict)            # did, {"siid.piid": value}
    probe_ready = Signal(str, object)                 # device_id, {"values","total","failed"}

    def probe_device(self, device_id: str):
        """探测这台设备哪些坐标云端真的会回值。

        小米对一部分型号没有开放 miot 属性读取（路由器 ra80/rd03 的全部坐标
        回 -704002000，部分网关子设备回 -704040003）。照规格渲染，用户看到
        的就是一整页「--」加一堆按了没反应的开关。所以先把能读到值的坐标探出
        来，读不到的整行不渲染——「不下发数据的功能就不显示」。
        """
        st = store()
        dev = st.devices.get(device_id)
        if not dev:
            return
        cached = self._probe_cache.get(device_id)
        if cached is not None:
            safe_emit(self.probe_ready, device_id, cached)
            return
        did = self._split_did(dev)
        if not did:
            return
        coords = self._readable_coords(dev, limit=0)
        if not coords:
            result = {"values": {}, "attempted": [], "total": 0, "failed": False}
            self._probe_cache[device_id] = result
            safe_emit(self.probe_ready, device_id, result)
            return

        def work():
            values: dict = {}
            failed = False
            for i in range(0, len(coords), 80):
                chunk = coords[i:i + 80]
                try:
                    rows = self.client.get_props([(did, s, p) for s, p in chunk])
                except Exception as exc:               # noqa: BLE001
                    log(f"probe {dev.name} failed: {exc!r}")
                    failed = True
                    break
                for r in rows:
                    if r.get("code") == 0 and "value" in r:
                        values[f"{r.get('siid')}.{r.get('piid')}"] = r["value"]
            result = {"values": values,
                      "attempted": [f"{s}.{p}" for s, p in coords],
                      "total": len(coords), "failed": failed}
            if not failed:
                self._probe_cache[device_id] = result
            log(f"probe {dev.name}: {len(values)}/{len(coords)} coords readable")
            safe_emit(self.probe_ready, device_id, result)
        threading.Thread(target=work, daemon=True).start()

    def fetch_metric_history(self, device_id: str, key: str, hours: int = 24):
        """线程拉取任意指标近 N 小时云端历史 → metric_history_ready。
        key 可为语义名（temperature）或规格坐标（"2.1078"）。"""
        st = store()
        dev = st.devices.get(device_id)
        if not dev:
            return
        did = dev.props.get("did")
        if not did:
            return

        def work():
            # 历史接口的 key 因型号而异（见 fetch_all_env_history 注释），
            # 语义名取不到时回退到规格坐标
            tries = [key]
            if key in ("temperature", "humidity"):
                coord = self._climate_coords(dev.props.get("model", "")).get(key)
                if coord:
                    tries.append(f"{coord[0]}.{coord[1]}")
            series = []
            for k in tries:
                try:
                    series = self.client.get_device_history(did, k, hours)
                except Exception as exc:               # noqa: BLE001
                    log(f"metric history {dev.name} {k} failed: {exc!r}")
                    continue
                if series:
                    break
            safe_emit(self.metric_history_ready, device_id, key,
                      ([p[0] for p in series], [p[1] for p in series]))
        threading.Thread(target=work, daemon=True).start()

    def fetch_metric_props(self, device_id: str, coords: list[tuple[int, int]]):
        """按需拉取指定 (siid,piid) 坐标的属性值 → metric_props_ready"""
        st = store()
        dev = st.devices.get(device_id)
        if not dev:
            return
        did = dev.props.get("did")
        if not did:
            return

        def work():
            out: dict = {}
            for i in range(0, len(coords), 80):
                chunk = coords[i:i + 80]
                try:
                    rows = self.client.get_props([(did, s, p) for s, p in chunk])
                except Exception as exc:               # noqa: BLE001
                    log(f"metric props {dev.name} failed: {exc!r}")
                    break
                for r in rows:
                    if r.get("code") == 0 and "value" in r:
                        out[f"{r.get('siid')}.{r.get('piid')}"] = r["value"]
            if out:
                dev.props.update(out)
                safe_emit(st.device_updated, device_id)
            safe_emit(self.metric_props_ready, device_id, out)
        threading.Thread(target=work, daemon=True).start()

    def sync_once(self):
        def work():
            try:
                homes_resp = self.client.get_homes()
                homes = (homes_resp.get("result") or {}).get("homelist") or []
                did_room: dict[str, str] = {}          # 设备 → 房间名（来自 roomlist.dids）
                home_ids: list[tuple[Any, Any]] = []
                self.home_info = {}
                self.room_names = []
                for h in homes:
                    home_ids.append((h.get("id"), self.client.user_id or h.get("uid")))
                    home_name = h.get("name") or "我的家"
                    self.home_info[str(h.get("id"))] = home_name
                    for room in (h.get("roomlist") or h.get("room_list") or []):
                        room_name = room.get("name") or "房间"
                        if room_name not in self.room_names:
                            self.room_names.append(room_name)
                        for did in (room.get("dids") or []):
                            did_room[str(did)] = room_name
                        did_room.setdefault(f"__room_{room.get('id')}", room_name)
                log(f"sync: {len(homes)} homes, {len(did_room)} room bindings")

                # 家庭成员：手机端「我的」页头像组用，同步一次缓存住
                try:
                    self.members = self.client.get_members(homes[0].get("id")) if homes else []
                    for m in self.members:
                        if m.get("icon"):
                            # 自己那份复用主头像文件，别为同一张图存第二份
                            mine = str(m.get("uid")) == str(self.client.user_id)
                            name = "avatar.jpg" if mine else f"avatar_{m.get('uid')}.jpg"
                            m["avatar_path"] = self._cache_avatar(m["icon"], name)
                except Exception as exc:               # noqa: BLE001
                    log(f"members failed: {exc!r}")
                    self.members = []

                total = 0
                cloud_dids: set[str] = set()
                for home_id, owner in home_ids:
                    resp = self.client.get_devices(home_id, owner)
                    devs = (resp.get("result") or {}).get("device_info") or []
                    total += len(devs)
                    cloud_dids.update(str(d.get("did", "")) for d in devs)
                    self._merge_devices(devs, did_room, home_id)
                st = store()
                # 清理云端已不存在/测试残留的设备（保留无 did 的本地数据）
                for did in [d.id for d in st.devices.values()
                            if d.props.get("did") and d.props.get("did") not in cloud_dids]:
                    st.devices.pop(did, None)
                    log(f"sync: removed stale device {did}")
                safe_emit(st.devices_changed)
                log(f"sync ok: {total} devices")
                self._sync_scenes(home_ids)
                self._pull_props()
                st.record_env()
                import time as _time
                self.last_sync_time = _time.strftime("%H:%M:%S")
                self._refresh_profile()
                safe_emit(self.sync_done, total)
                # 每 3 个同步周期刷新一次全屋传感器云端 24h 历史
                self._hist_tick = getattr(self, "_hist_tick", 0) + 1
                if self._hist_tick % 3 == 1:
                    self.fetch_all_env_history()
            except CloudError as exc:
                # serviceToken 过期（小米回 HTTP 426 + SERVICETOKEN_EXPIRED）。
                # 光记日志没用：用户会看到满页「--」，以为是我们把数据弄丢了。
                # 用保存的 passToken 换一份新会话再同步一次，换不到才报「需要重新登录」。
                log(f"sync: session expired ({exc})，尝试用 passToken 续期")
                if self._renew_session():
                    log("sync: 会话续期成功，重新同步")
                    return self.sync_once()
                log("sync: 会话续期失败，需要重新登录")
                safe_emit(self.sync_failed, "登录状态已过期，请重新登录")
            except Exception as exc:                   # noqa: BLE001
                log(f"sync failed: {exc!r}")
                safe_emit(self.sync_failed, str(exc))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ 控制下发
    def _renew_session(self) -> bool:
        """用保存的 passToken 换一份新 serviceToken。

        passToken 的生命周期比 serviceToken 长得多（几个月），所以绝大多数
        「登录过期」其实不需要用户重新扫码。真换不到（passToken 也失效）
        才返回 False，由调用方提示重新登录。
        """
        if not self.client.pass_token:
            return False
        try:
            res = self.client.login_by_pass_token()
        except Exception as exc:                       # noqa: BLE001
            log(f"renew: exception {exc!r}")
            return False
        ok = bool(res.get("ok")) and bool(self.client.service_token)
        log(f"renew: {'ok' if ok else 'failed'} {res.get('message', '')}")
        return ok

    def _refresh_profile(self):
        """同步周期里刷新小米账号昵称/头像（头像下载一次就缓存到本地）"""
        try:
            st = store()
            if st.profile_edited:
                return                       # 用户自己改过，不覆盖
            info = self.client.fetch_profile()
            nick = (info.get("nickname") or "").strip()
            url = (info.get("avatar") or "").strip()
            changed = False
            if nick and nick != st.nickname:
                st.nickname = nick
                changed = True
            if url and url != st.avatar_url:
                st.avatar_url = url
                st.avatar_path = self._cache_avatar(url) or st.avatar_path
                changed = True
            if changed:
                st.save()
        except Exception as exc:                       # noqa: BLE001
            log(f"profile refresh failed: {exc!r}")

    def _cache_avatar(self, url: str, name: str = "avatar.jpg") -> str:
        """把云端头像下载到本地，供 QPixmap 直接加载（离线也能显示）"""
        try:
            from urllib import request as _rq
            from .mi_cloud import APP_UA, DATA_DIR
            target = DATA_DIR / name
            if target.exists() and target.stat().st_size > 0:
                return str(target)          # 头像不会变，下过就不再拉
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            req = _rq.Request(url, headers={"User-Agent": APP_UA})
            with self.client.opener.open(req, timeout=15) as resp:
                target.write_bytes(resp.read())
            return str(target)
        except Exception as exc:                       # noqa: BLE001
            log(f"avatar download failed: {exc!r}")
            return ""

    def _sync_scenes(self, home_ids: list[tuple[Any, Any]]):
        """拉取云端智能场景/自动化，写进 store.scenes / store.automations。

        米家的「智能场景」和「自动化」在云端是同一份 scene_info_list，
        手动场景没有触发项，定时/条件触发的是自动化，按这个拆两栏。
        """
        st = store()
        scenes: dict[str, Scene] = {}
        autos: dict[str, Automation] = {}
        for home_id, _owner in home_ids:
            try:
                raw_list = self.client.get_scenes(home_id)
            except Exception as exc:                   # noqa: BLE001
                log(f"scenes failed for home {home_id}: {exc!r}")
                continue
            for raw in raw_list:
                row = parse_scene(raw)
                if not row["id"]:
                    continue
                icon, colors = scene_style(row["name"])
                if row["manual"]:
                    scenes[row["id"]] = Scene(id=row["id"], name=row["name"],
                                              icon=icon, colors=colors,
                                              actions=[], builtin=False)
                else:
                    autos[row["id"]] = Automation(
                        id=row["id"], name=row["name"], icon="automation",
                        condition=row["trigger"], action=row["action"],
                        enabled=row["enabled"], builtin=False)
        if scenes or autos:
            st.scenes = scenes
            st.automations = autos
            safe_emit(st.scenes_changed)
            safe_emit(st.automations_changed)
            log(f"scenes ok: {len(scenes)} manual, {len(autos)} automations")

    def run_scene_async(self, scene_id: str, on_done=None):
        """执行云端手动场景。自动化由云端定时/条件触发，不在这里跑。"""
        def work():
            err = ""
            try:
                r = self.client.run_scene(scene_id)
                code = r.get("code")
                if code not in (0, None):
                    err = str(r.get("message") or f"code={code}")
            except Exception as exc:                   # noqa: BLE001
                err = f"{type(exc).__name__}: {exc}"
            log(f"run scene {scene_id}: {'ok' if not err else err}")
            if on_done is not None:
                QTimer.singleShot(0, lambda: on_done(err))
        threading.Thread(target=work, daemon=True).start()

    def send_control(self, device, prop: str, value: Any):
        did = device.props.get("did")
        if not did:
            return
        # 分体开关的分身：云端只认父 did（子 did 读写下发都会回 -704083036）
        real_did = self._split_did(device)
        # 通用规格属性："siid.piid" 直接下发
        if "." in prop:
            try:
                siid_s, piid_s = prop.split(".", 1)
                siid, piid = int(siid_s), int(piid_s)
            except ValueError:
                return
            siid = self._real_siid(device, siid)

            def work_generic():
                try:
                    ok = self.client.set_props([(real_did, siid, piid, value)])
                    log(f"control {device.name}[{siid}.{piid}]={value} -> "
                        f"{'ok' if ok else 'failed'}")
                except Exception as exc:               # noqa: BLE001
                    log(f"control failed: {exc!r}")
            threading.Thread(target=work_generic, daemon=True).start()
            return
        mapping = PROP_MAP.get(device.kind, {})
        key = mapping.get(prop)
        if not key:
            # 语义属性在该型号规格里没有登记：静默丢弃会让控制"看起来成功了"，
            # 至少留下可排查的日志（真实读写请走规格页的 siid.piid 通道）
            log(f"control {device.name}.{prop}: 该设备类型无属性映射，已跳过")
            return
        if prop in READ_ONLY:
            return
        coord = self._coord(did, prop, key)
        if not coord:
            log(f"control {device.name}.{prop}: 规格中未找到 {key} 坐标，已跳过")
            return
        siid, piid, _ = coord

        def work():
            try:
                if prop == "power":
                    value_ = bool(value)
                else:
                    value_ = value
                real_siid = self._real_siid(device, siid)
                ok = self.client.set_props([(real_did, real_siid, piid, value_)])
                log(f"control {device.name}.{prop}={value_} -> {'ok' if ok else 'failed'}")
                if ok:
                    self._spec_index.clear()
            except Exception as exc:                   # noqa: BLE001
                log(f"control failed: {exc!r}")
        threading.Thread(target=work, daemon=True).start()

    def _climate_coords(self, model: str) -> dict[str, tuple[int, int]]:
        """按规格找环境温湿度坐标：空调/风扇/净化器/加湿器自带传感器也一并读"""
        if model in self._climate_cache:
            return self._climate_cache[model]
        out: dict[str, tuple[int, int]] = {}
        spec = self.client.spec_for_model(model) if model else None
        for svc in (spec or {}).get("services", []):
            siid = int(svc.get("iid", 0))
            if siid <= 1:                       # siid 1 = 设备信息，没有读数
                continue
            for pr in svc.get("properties", []):
                if "read" not in (pr.get("access") or ["read"]):
                    continue
                segs = (pr.get("type") or "").lower().split(":")
                if len(segs) < 4:
                    continue
                slug = segs[3]                  # property:<slug>:<id>:<name>:<ver>
                for local, slugs in CLIMATE_SLUGS.items():
                    if local in out or slug not in slugs:
                        continue                  # 只认精确类型名：target- / color- 都不算
                    out[local] = (siid, int(pr.get("iid", 0)))
        self._climate_cache[model] = out
        return out

    def _consumable_coords(self, model: str) -> dict[str, tuple[int, int]]:
        """按规格扫耗材属性坐标：滤芯/主刷/滚刷/尘袋/清洁液各品类 slug 不统一"""
        cache = getattr(self, "_consumable_cache", None)
        if cache is None:
            cache = self._consumable_cache = {}
        if model in cache:
            return cache[model]
        out: dict[str, tuple[int, int]] = {}
        spec = self.client.spec_for_model(model) if model else None
        for svc in (spec or {}).get("services", []):
            siid = int(svc.get("iid", 0))
            for pr in svc.get("properties", []):
                if "read" not in (pr.get("access") or ["read"]):
                    continue
                segs = (pr.get("type") or "").lower().split(":")
                if len(segs) < 4:
                    continue
                label = CONSUMABLE_SLUGS.get(segs[3])
                if label and label not in out:
                    out[label] = (siid, int(pr.get("iid", 0)))
        cache[model] = out
        return out

    def _battery_coord(self, model: str):
        """按规格扫电量坐标：只有部分品类在 PROP_MAP 里登记了，其余全漏"""
        cache = getattr(self, "_batt_cache", None)
        if cache is None:
            cache = self._batt_cache = {}
        if model in cache:
            return cache[model]
        found = None
        spec = self.client.spec_for_model(model) if model else None
        for svc in (spec or {}).get("services", []):
            siid = int(svc.get("iid", 0))
            for pr in svc.get("properties", []):
                if "read" not in (pr.get("access") or ["read"]):
                    continue
                segs = (pr.get("type") or "").lower().split(":")
                if len(segs) > 3 and segs[3] in BATTERY_SLUGS:
                    found = (siid, int(pr.get("iid", 0)))
                    break
            if found:
                break
        cache[model] = found
        return found

    def _power_coord(self, model: str):
        """按规格扫实时功率坐标。

        PROP_MAP 里登记的是 ("switch", "electric-power")，但小米规格把功率放在
        power-consumption 服务下，switch 服务只有 on —— 所以那个映射永远查不到，
        带计量的插座也读不回真实瓦数。这里改成按属性 slug 全规格扫。
        扫不到 = 这台设备没有计量能力，调用方据此清掉历史假值。
        """
        cache = getattr(self, "_power_cache", None)
        if cache is None:
            cache = self._power_cache = {}
        if model in cache:
            return cache[model]
        found = None
        spec = self.client.spec_for_model(model) if model else None
        for svc in (spec or {}).get("services", []):
            siid = int(svc.get("iid", 0))
            if siid <= 1:
                continue
            for pr in svc.get("properties", []):
                if "read" not in (pr.get("access") or ["read"]):
                    continue
                segs = (pr.get("type") or "").lower().split(":")
                if len(segs) > 3 and segs[3] in POWER_SLUGS:
                    found = (siid, int(pr.get("iid", 0)))
                    break
            if found:
                break
        cache[model] = found
        return found

    def _pull_props(self):
        """全局同步只拉语义属性（快）；规格页的全量属性由页面按需自拉"""
        st = store()
        plan: list[tuple[str, str, str, int, int]] = []
        seen: set[tuple[str, str]] = set()
        for d in list(st.devices.values()):
            did = self._split_did(d)
            if not did:
                continue
            # 环境温湿度先按规格白名单取（温度/湿度语义统一），
            # 再补品类的控制属性；品类表里同名但服务名写错的一律让位给规格
            for prop, coord in self._climate_coords(d.props.get("model", "")).items():
                plan.append((d.id, prop, did, self._real_siid(d, coord[0]), coord[1]))
                seen.add((d.id, prop))
            for prop, key in PROP_MAP.get(d.kind, {}).items():
                if (d.id, prop) in seen:
                    continue
                if prop == "watts":
                    # 功率单独走规格扫描：PROP_MAP 的 switch.electric-power 永远查不到
                    coord = self._power_coord(d.props.get("model", ""))
                else:
                    coord = self._coord_of(d, did, prop, key)
                if coord:
                    plan.append((d.id, prop, did,
                                 self._real_siid(d, coord[0]), coord[1]))
                elif prop == "watts":
                    # 规格里没有电功率属性 = 这台设备没有计量能力。
                    # 早期 _simulate 会给所有通电插座造一个默认 40W，
                    # 造出来的值会一直留在本地，必须在同步时清掉，否则卡片永远显示假功率。
                    if d.props.pop("watts", None) is not None:
                        safe_emit(st.device_updated, d.id)
                seen.add((d.id, prop))
            # 耗材：规格里的 slug 各品类不统一，统一扫一遍存成 consumable:<名>
            for label, coord in self._consumable_coords(
                    d.props.get("model", "")).items():
                prop = f"consumable:{label}"
                if (d.id, prop) in seen:
                    continue
                plan.append((d.id, prop, did,
                             self._real_siid(d, coord[0]), coord[1]))
                seen.add((d.id, prop))
            # 电量：PROP_MAP 只给传感器/扫地机/门锁登记过，其余品类靠规格兜底
            if (d.id, "battery") not in seen:
                coord = self._battery_coord(d.props.get("model", ""))
                if coord:
                    plan.append((d.id, "battery", did,
                                 self._real_siid(d, coord[0]), coord[1]))
                    seen.add((d.id, "battery"))
        for i in range(0, len(plan), 80):
            chunk = plan[i:i + 80]
            try:
                rows = self.client.get_props([(did, s, p) for _, _, did, s, p in chunk])
            except Exception as exc:                   # noqa: BLE001
                log(f"pull props batch failed: {exc!r}")
                continue
            by_key = {(str(r.get("did")), r.get("siid"), r.get("piid")): r for r in rows}
            for dev_id, prop, did, siid, piid in chunk:
                row = by_key.get((did, siid, piid))
                if not row or row.get("code") != 0 or "value" not in row:
                    continue
                val = row["value"]
                if prop == "power":
                    val = bool(val)
                dev = st.devices.get(dev_id)
                if dev is not None and dev.props.get(prop) != val:
                    dev.props[prop] = val
                    safe_emit(st.device_updated, dev_id)
        log(f"pull props: {len(plan)} coords updated")

    def pull_device_full(self, device_id: str, on_done):
        """按需拉取单台设备的全部可读属性（规格页用）。
        on_done(dict) 在主线程回调（通过 Signal 转发）。"""
        st = store()
        dev = st.devices.get(device_id)
        if not dev:
            return
        did = self._split_did(dev)
        if not did:
            return
        coords = self._readable_coords(dev, limit=20)

        def work():
            out: dict = {}
            for i in range(0, len(coords), 80):
                chunk = coords[i:i + 80]
                try:
                    rows = self.client.get_props([(did, s, p) for s, p in chunk])
                except Exception as exc:               # noqa: BLE001
                    log(f"device full pull failed: {exc!r}")
                    break
                for r in rows:
                    if r.get("code") == 0 and "value" in r:
                        out[f"{r.get('siid')}.{r.get('piid')}"] = r["value"]
            if out:
                dev.props.update(out)
                safe_emit(st.device_updated, device_id)
            log(f"device full pull: {len(out)} props for {dev.name}")
            on_done(out)
        threading.Thread(target=work, daemon=True).start()

    def _readable_coords(self, dev, limit: int = 24) -> list[tuple[int, int]]:
        """从 miot-spec 提取该设备可读标量属性坐标（缓存）

        顺序有讲究：先放**可写枚举**（烹饪模式、风速档位这类），再放其余只读
        读数。原来按服务顺序平铺取前 N 个，电饭煲的 cooking-mode 排在二十几个
        之后就被截掉了，界面上只能显示「--」，也拿不到当前档位去改。
        """
        model = dev.props.get("model", "")
        did = dev.props.get("did", "")
        if not model or not did:
            return []
        cache_key = f"{did}:{model}"
        # 缓存里放全量，按 limit 现切——否则先探测（limit=0）拿到全量后，
        # 之后同步用 limit=20 会直接从缓存取回 20 个以外的坐标，
        # 「每个设备只读 20 个」这个上限就悄悄失效了。
        full = self._readable_cache.get(cache_key)
        if full is None:
            # 分体分身只属于其中一路：读全规格会把别的路的值也灌进这台，
            # 界面上就会出现「顶灯」显示着筒灯的读数
            split = self._split_of(dev)
            only = split[1] if split else 0
            spec = self.client.spec_for_model(model)
            primary: list[tuple[int, int]] = []      # 可写枚举 / 可写布尔：必须先有值
            secondary: list[tuple[int, int]] = []    # 其余读数
            if spec:
                for svc in spec.get("services", []):
                    siid = int(svc.get("iid", 0))
                    if siid <= 1:                           # siid 1 = 设备信息
                        continue
                    if only and siid != only:
                        continue
                    for prop in svc.get("properties", []):
                        access = prop.get("access", [])
                        fmt = (prop.get("format") or "").lower()
                        if "read" not in access:
                            continue
                        if fmt not in ("bool", "uint8", "uint16", "uint32",
                                       "int8", "int16", "int32", "float"):
                            continue
                        piid = int(prop.get("iid", 0))
                        writable = "write" in access
                        has_list = bool(prop.get("value-list") or prop.get("value_list"))
                        if writable and (has_list or fmt == "bool"):
                            primary.append((siid, piid))
                        else:
                            secondary.append((siid, piid))
            full = primary + secondary
            self._readable_cache[cache_key] = full
        return full if limit <= 0 else full[:limit]

    def _split_of(self, dev) -> tuple[str, int] | None:
        """分体开关的分身信息：返回 (父 did, moduleId)。

        米家把四位开关的每一路拆成一台独立设备（did 形如 2081611148.s2），
        但这些 did 不能直读：云端只认「父 did + siid=moduleId」，
        用子 did 读任何坐标都会回 -704083036（坐标不合法）。
        """
        parent = str(dev.props.get("split_parent") or "")
        try:
            module = int(dev.props.get("split_module") or 0)
        except (TypeError, ValueError):
            module = 0
        if parent and module > 0:
            return parent, module
        return None

    def _split_did(self, dev) -> str:
        """读写该设备实际要用的 did（分体分身用父 did）"""
        info = self._split_of(dev)
        return info[0] if info else str(dev.props.get("did") or "")

    def _real_siid(self, dev, siid: int) -> int:
        """分体分身的坐标换算：switch 服务的 siid 换成 moduleId。

        子设备（2081611148.s2）与父设备规格同源，四个 switch 服务是
        siid=2..5。分身只对应其中一路，那就是 siid=moduleId 的那一个——
        实测父 did + siid=moduleId + piid=1 才读得到值。
        非 switch 服务（私有配置项）保持原 siid 不动。
        """
        info = self._split_of(dev)
        if not info:
            return siid
        model = dev.props.get("model", "")
        for svc in (self.client.spec_for_model(model) or {}).get("services", []):
            if int(svc.get("iid", 0)) != siid:
                continue
            return info[1] if _urn_slug(svc.get("type")) == "switch" else siid
        return siid

    def _wire(self, dev, siid: int) -> tuple[str, int]:
        """本地坐标 → 实际下发坐标（分体分身：父 did + moduleId）"""
        return self._split_did(dev), self._real_siid(dev, siid)

    def spec_controls(self, model: str, device=None) -> list[dict]:
        """解析设备规格 → 可渲染的控件描述列表（供规格驱动页）

        device 是分体开关的分身时只渲染它自己那一路：
        否则「顶灯」的页面会照抄父设备的四路开关，看起来像四个开关。
        """
        channel = 0
        if device is not None:
            info = self._split_of(device)
            if info:
                channel = info[1]
        cache_key = f"{model}#{channel}" if channel else model
        if cache_key in self._spec_ctl_cache:
            return self._spec_ctl_cache[cache_key]
        spec = self.client.spec_for_model(model)
        out: list[dict] = []
        if spec:
            for svc in spec.get("services", []):
                siid = int(svc.get("iid", 0))
                svc_type = _urn_slug(svc.get("type"))
                svc_desc = svc.get("description") or svc_type
                if siid <= 1 or "device-information" in svc_type:
                    continue
                if channel and siid != channel:
                    # 分体分身只属于其中一路：别的路的开关和面板级私有服务
                    # 都不该出现在这一路的页面上
                    continue
                props = []
                prop_by_iid: dict[int, dict] = {}
                for prop in svc.get("properties", []):
                    fmt = (prop.get("format") or "string").lower()
                    access = prop.get("access") or ["read"]   # 旧格式规格无 access
                    pdesc = prop.get("description") or ""
                    ptype = _urn_slug(prop.get("type"))
                    item = {
                        "piid": int(prop.get("iid", 0)),
                        "desc": pdesc,
                        "type": ptype,
                        "format": fmt,
                        "access": access,
                        "range": prop.get("value-range"),
                        "list": prop.get("value-list"),
                        "unit": prop.get("unit") or "",
                    }
                    props.append(item)
                    prop_by_iid[item["piid"]] = item
                actions = []
                for a in svc.get("actions", []):
                    # 动作入参（如小爱“朗读文本”的字符串）→ 渲染输入框用
                    params = []
                    for pi in (a.get("in") or []):
                        p = prop_by_iid.get(int(pi))
                        if p:
                            params.append({"piid": p["piid"], "desc": p["desc"],
                                           "type": p["type"], "format": p["format"]})
                    actions.append({
                        "aiid": int(a.get("iid", 0)),
                        "desc": a.get("description") or "",
                        "params": params,
                    })
                if props or actions:
                    # 厂商私有服务（urn:dlx-spec:service:…）和米家标准服务
                    # （urn:miot-spec-v2:service:…）要分开：前者多是继电器、
                    # 背光、联动、面板绑定这类出厂配置，手机米家从不摆到明面上。
                    svc_urn = (svc.get("type") or "").strip().lower()
                    out.append({"siid": siid, "desc": svc_desc, "type": svc_type,
                                "vendor": not svc_urn.startswith("urn:miot-spec-v2:"),
                                "props": props, "actions": actions})
        self._spec_ctl_cache[cache_key] = out
        return out

    # ------------------------------------------------------------ 内部
    def _merge_devices(self, cloud_devices: list[dict], did_room: dict[str, str],
                       home_id):
        st = store()
        has_real = any(d.props.get("did") for d in st.devices.values())
        if cloud_devices and not has_real:
            # 首次同步：清掉演示设备，用真实设备替换
            for did in [d.id for d in st.devices.values()]:
                st.devices.pop(did, None)
            log("sync: demo devices replaced by cloud devices")

        for cd in cloud_devices:
            did = str(cd.get("did", ""))
            if not did:
                continue
            model = cd.get("model", "")
            name = cd.get("name") or model
            urn_type = ""
            st_raw = cd.get("spec_type") or ""
            parts = st_raw.split(":")
            if len(parts) > 3:
                urn_type = parts[3]
            kind = self._detect_kind(model, urn_type)
            room = did_room.get(did) or did_room.get(
                f"__room_{cd.get('roomid', cd.get('room_id', ''))}") or "云端设备"
            exist = self._find_by_did(did)
            extra = {
                "did": did, "model": model, "home_id": str(home_id or ""),
                "online": bool(cd.get("isOnline", cd.get("is_online", True))),
                "token": cd.get("token", ""),
                "urn_type": urn_type,
                # 子设备挂在网关下（Zigbee/Mesh），保留链路供以后做拓扑
                "parent_id": str(cd.get("parent_id") or ""),
                "parent_model": str(cd.get("parent_model") or ""),
            }
            # 分体开关（四位开关等）：master 记录其分身 did，界面按米家逻辑隐藏 master
            raw_extra = cd.get("extra") or {}
            if isinstance(raw_extra, str):
                try:
                    raw_extra = json.loads(raw_extra)
                except Exception:                      # noqa: BLE001
                    raw_extra = {}
            if isinstance(raw_extra, dict):
                split = raw_extra.get("split") or {}
                subs = split.get("subDids") or []
                if subs:
                    extra["split_dids"] = [str(s) for s in subs]
                # 分体开关的分身（如 2081611148.s2）本身没有独立入口：
                # 云端只认「父 did + siid=moduleId」，直接用子 did 读任何坐标
                # 都会回 -704083036。把这两个字段留下来，读写时改拼坐标。
                if split.get("parentId"):
                    extra["split_parent"] = str(split["parentId"])
                    extra["split_module"] = int(split.get("moduleId") or 0)
            # 设备自带属性快照（部分型号会带）
            snap = cd.get("props") or {}
            if exist is None:
                props = default_props(kind) | extra
                for k in ("power", "brightness", "target_temp", "temperature",
                          "humidity", "battery"):
                    if k in snap:
                        props[k] = snap[k]
                if "power" in snap:
                    props["power"] = bool(snap["power"])
                dev = st.add_device(name, room, kind, props)
            else:
                exist.name = name
                exist.room = room
                exist.online = extra["online"]
                if exist.kind != kind:
                    exist.kind = kind       # 修正历史误分类（如开关被标成插座）
                    safe_emit(st.devices_changed)
                exist.props.update(extra)
                dev = exist

            # 传感器只保留官方规格里真实存在的温湿度：人在传感器没有温湿度服务，
            # 云端快照/默认值里的温度湿度是脏数据，一并清掉本地累计历史防污染
            if kind == DeviceKind.SENSOR:
                self._prune_sensor_env(dev)

    def _prune_sensor_env(self, dev) -> None:
        """按 miot-spec 裁剪传感器不存在的温湿度（规格取不到时不裁剪，避免误删）"""
        model = dev.props.get("model", "")
        if not model:
            return
        try:
            spec = self.client.spec_for_model(model)
        except Exception:                              # noqa: BLE001
            return
        if not spec:
            return
        keep_t = any(self.client._kw_match("temperature", p.get("description") or "",
                                           p.get("type") or "")
                     for svc in spec.get("services", [])
                     for p in svc.get("properties", []))
        keep_h = any(self.client._kw_match("humidity", p.get("description") or "",
                                           p.get("type") or "")
                     for svc in spec.get("services", [])
                     for p in svc.get("properties", []))
        st = store()
        changed = False
        if not keep_t and dev.props.pop("temperature", None) is not None:
            changed = True
        if not keep_h and dev.props.pop("humidity", None) is not None:
            changed = True
        if changed:
            hist = st.device_history.get(dev.id)
            if hist:
                hist.pop("temperature", None)
                hist.pop("humidity", None)
            safe_emit(st.devices_changed)
            st.save()
            log(f"pruned phantom env props for {dev.name} ({model})")

    def _find_by_did(self, did: str):
        for d in store().devices.values():
            if d.props.get("did") == did:
                return d
        return None

    @staticmethod
    def _detect_kind(model: str, urn_type: str = "") -> DeviceKind:
        """分类：小米官方 spec_type（URN）优先，model 关键词兜底"""
        if urn_type and urn_type in URN_KIND:
            return URN_KIND[urn_type]
        low = (model or "").lower()
        for hints, kind in MODEL_HINTS:
            if any(h in low for h in hints):
                return kind
        # 未知类型走「规格驱动」通用页（PLUG 即通用页承载）
        return DeviceKind.PLUG

    def _coord(self, did: str, prop: str, key: tuple[str, str]) -> tuple | None:
        # did 是云端设备号（稳定）；本地 id 会因 _seq 复用而串味，不能作缓存键
        cache_key = f"{did}:{prop}"
        if cache_key in self._spec_index:
            return self._spec_index[cache_key]
        dev = self._cloud_devices.get(did) or {}
        model = dev.get("model", "")
        if not model:
            for d in store().devices.values():
                if d.props.get("did") == did:
                    model = d.props.get("model", "")
                    break
        spec = self.client.spec_for_model(model)
        if not spec:
            return None
        found = self.client.find_property(spec, key[0], key[1])
        if not found:
            return None
        self._spec_index[cache_key] = found
        return found

    def _coord_of(self, dev, did: str, prop: str, key: tuple[str, str]) -> tuple | None:
        """按设备本身找坐标（分体分身用父 did 时也能拿到正确的 model）"""
        model = dev.props.get("model", "")
        cache_key = f"{did}:{model}:{prop}"
        if cache_key in self._spec_index:
            return self._spec_index[cache_key]
        spec = self.client.spec_for_model(model) if model else None
        if not spec:
            return None
        found = self.client.find_property(spec, key[0], key[1])
        if not found:
            return None
        self._spec_index[cache_key] = found
        return found
