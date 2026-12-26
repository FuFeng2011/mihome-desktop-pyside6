# -*- coding: utf-8 -*-
"""规格驱动通用设备页

从 miot-spec 解析设备真实支持的全部服务/属性/动作，逐项渲染控件：
- 布尔可写 → 开关
- 枚举(value-list) → 选项 chips
- 数值带范围(value-range) → 滑杆
- 只读数值 → 状态行
- 动作 → 执行按钮
不猜测、不遗漏 —— 与手机米家同源（米家 App 也是按 spec 渲染）。
"""

from __future__ import annotations

import re
import threading

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QVBoxLayout, QWidget)

from .. import icons
from ..theme import C, bold, font, medium
from ..widgets.basic import (Card, MiSwitch, PressButton, toast)
from ..widgets.misc import Chip, SegmentedControl
from ..widgets.sliders import GlowSlider
from .base import Page

# 属性名中文
PROP_CN = {
    "on": "开关", "switch-on": "开关",
    "brightness": "亮度", "color temperature": "色温", "color": "颜色",
    "mode": "模式", "fan level": "风速", "gear fan level": "风速档位",
    "speed level": "转速", "target temperature": "目标温度",
    "relative humidity": "湿度", "temperature": "温度",
    "pm2.5 density": "PM2.5", "battery level": "电量",
    "horizontal swing": "水平摆动", "vertical swing": "垂直摆动",
    "physical control locked": "童锁", "on-delay time": "延时关闭",
    "electric power": "功率", "power consumption": "耗电量",
    "status": "状态", "volume": "音量", "water level": "水位",
    "target humidity": "目标湿度", "motor control": "电机控制",
    "on-off": "开关", "switch on": "开关", "power": "电源",
    "child-lock": "童锁", "light": "灯光", "level": "档位",
    # 路由器/网络
    "download speed": "下载速度", "upload speed": "上传速度",
    "connected device number": "已连接设备数", "ip address": "IP 地址",
    "received signal strength indicator": "信号强度",
    "wifi band combine": "双频合一", "online time": "在线时长",
    "pppoe username": "PPPoE 用户名", "pppoe encrypted password": "PPPoE 加密密码",
    # 小爱音箱
    "playing state": "播放状态", "text content": "文本内容",
    "silent execution": "静默执行", "play text": "朗读文本",
    "play music": "播放音乐", "wake up": "唤醒", "play radio": "播放电台",
    "execute text directive": "执行语音指令", "stop alarm": "停止闹钟",
    "pause": "暂停", "play": "播放", "next": "下一曲", "previous": "上一曲",
    "mute": "静音", "seek time": "进度跳转", "play loop mode": "循环模式",
    "loop mode": "循环模式", "ringtone": "铃声",
    # 香氛机 / 开关长尾
    "anti flicker": "防频闪", "wiring method": "接线方式",
    "fragrance out time": "出香时长", "charging state": "充电状态",
    "switch status": "开关状态", "ambient light": "氛围灯",
    "diffuser": "香氛机", "battery level": "电量",
}

# 服务名中文
SERVICE_CN = {
    "switch": "开关", "outlet": "插座", "indicator-light": "指示灯",
    "physical-control-locked": "童锁", "battery": "电池", "battery-level": "电量",
    "fan": "风扇", "air-conditioner": "空调", "light": "灯光",
    "status": "状态", "on-delay-time": "延时关闭", "countdown": "倒计时",
    "electricity": "用电统计", "temperature": "温度", "humidity": "湿度",
    "pm2.5": "PM2.5", "motor-control": "电机", "curtain": "窗帘",
    "vacuum": "扫地机", "speaker": "音箱", "volume": "音量",
    "router": "路由器", "wan": "广域网", "lan": "局域网", "wlan": "无线网络",
    "network": "网络", "dhcp": "DHCP", "dns": "DNS", "qos": "QoS",
    "bandwidth": "带宽", "parental-control": "家长控制", "system": "系统",
    "play control": "播放控制", "intelligent speaker": "智能音箱",
    "microphone": "麦克风", "clock": "时钟", "media": "媒体",
    "diffuser": "香氛机", "ambient light": "氛围灯", "other": "其他设置",
    "battery": "电池",
    # 真实设备 spec 长尾（54 台实机统计，勿删）
    "switch-sensor": "开关传感器", "jog-delay-time": "点动延时",
    "switch-relay": "开关继电器", "default-state": "默认状态",
    "switch-panel": "开关面板", "flexible-time": "灵活时间",
    "flexible-mode": "灵活模式", "backlight-mode": "背光模式",
    "mutual-control": "联动控制", "panel-add-enable": "面板添加启用",
    "jog-enable": "点动启用", "function": "功能设置", "setting": "设置",
    "alarm": "告警", "data": "数据", "power-consumption": "用电统计",
    "temperature-humidity-sensor": "温湿度传感器",
    "first-switch-config": "一路开关", "second-switch-config": "二路开关",
    "third-switch-config": "三路开关", "fourth-switch-config": "四路开关",
    "all-switch": "总开关", "switch-map": "开关映射",
    "indicator-led": "指示灯", "multi-ctrl-binding": "多控绑定",
    "play-control": "播放控制", "fan-control": "风速控制",
    "physical-controls-locked": "童锁", "environment": "环境",
    "intelligent-speaker": "智能音箱", "custom": "自定义",
    "set": "设置", "auxiliary-switch": "辅助开关", "filter": "滤芯",
    "light-extension": "灯光扩展", "customized-service-for-ble": "蓝牙定制服务",
    "customized-for-wifi": "Wi-Fi 定制服务",
    "mosquito-dispeller": "电蚊香", "no-disturb": "勿扰",
    "brush-cleaner": "滚刷清洁", "air-condition-outlet-matching": "空调伴侣配对",
    "air-condition-outlet": "空调伴侣", "dm-service": "设备管理",
    "quick-cool": "速冷", "log": "日志", "occ-stting": "人体检测设置",
    "nlight": "夜灯", "television": "电视", "message-router": "消息路由",
    "ble-control": "蓝牙控制", "remote-control": "遥控",
    "user-defined": "自定义", "identify": "设备识别",
    "vacuum-map": "清扫地图", "voice-management": "语音管理",
    "detergent-management": "清洁液管理", "dust-bag": "集尘袋",
    "stream-management": "视频流管理", "self-check": "自检",
    "vacuum-standard-map": "标准地图", "roller": "滚刷",
    "imu": "惯性传感器", "ai-small-pictures": "AI 识图",
    "time-management": "时间管理", "device-display-unit": "显示单位",
    "count-down": "倒计时", "history-data": "历史数据",
    "guest-wifi": "访客 Wi-Fi", "off-delay-time": "延时关闭",
    "virtual-service": "虚拟服务", "charger": "充电器",
    "remote-control-management": "遥控管理", "scene": "场景",
    "default": "默认", "rhythmic-function": "律动功能",
    "gateway": "网关", "motion-sensor": "人体传感器",
    "occupancy-sensor": "人体存在传感器", "conn-info": "连接信息",
    "scale": "体脂秤", "user-management": "用户管理",
    "online-data": "在线数据", "offline-data": "离线数据",
    "work-mode": "工作模式", "syncinfo": "同步信息",
    "share-cancel": "取消共享", "magnet-sensor": "门窗传感器",
    "air-conditioner-dev-mode": "空调工程模式", "maintenance": "维护保养",
    "enhance": "增强模式", "machine-state": "机器状态",
    "flag-bit": "标记位", "single-smart-scene": "单个智能场景",
    "like-mode": "喜好模式", "ai-contrrol": "AI 控制",
    "system-parm": "系统参数", "tv-switch": "电视开关",
    "humidifier": "加湿器", "screen": "屏幕", "delay": "延时",
    "clean": "清洁", "air-purifier": "空气净化器",
    "air-purifier-favorite": "净化器最爱模式", "lock": "门锁",
    "door": "门", "doorbell": "门铃", "video-doorbell": "视频门铃",
    "motion-detection": "移动侦测", "p2p-stream": "视频流",
}

# 词级翻译（长尾属性名按词翻，未识别的词保留原文）
WORD_CN = {
    "speed": "速度", "download": "下载", "upload": "上传", "connected": "已连接",
    "device": "设备", "number": "数量", "network": "网络", "connection": "连接",
    "type": "类型", "ip": "IP", "address": "地址", "status": "状态",
    "fault": "故障", "pppoe": "PPPoE", "username": "用户名", "password": "密码",
    "encrypted": "加密", "static": "静态", "subnet": "子网", "mask": "掩码",
    "gateway": "网关", "dns": "DNS", "auto": "自动", "mode": "模式",
    "access": "接入", "received": "接收", "signal": "信号", "strength": "强度",
    "indicator": "指示", "wifi": "Wi-Fi", "band": "频段", "combine": "合一",
    "online": "在线", "time": "时间", "current": "当前", "voltage": "电压",
    "power": "功率", "consumption": "耗电", "energy": "电量", "level": "档位",
    "fan": "风扇", "brightness": "亮度", "color": "颜色", "temperature": "温度",
    "humidity": "湿度", "switch": "开关", "lock": "锁定", "child": "童锁",
    "light": "灯", "delay": "延时", "off": "关闭", "on": "开启",
    "countdown": "倒计时", "volume": "音量", "battery": "电池", "target": "目标",
    "swing": "摆动", "vertical": "垂直", "horizontal": "水平", "filter": "滤芯",
    "life": "寿命", "usage": "使用", "weight": "重量", "body": "体脂",
    "fat": "脂肪", "muscle": "肌肉", "water": "水量", "mist": "雾",
    "grain": "米", "cook": "烹饪", "keep": "保温", "warm": "保温",
    "date": "日期", "week": "周", "day": "天", "hour": "小时",
    "minute": "分钟", "second": "秒", "encryption": "加密方式",
    # 洗衣机 / 厨电长尾（厂商拼写错误 Rinsh 也照收）
    "rinsh": "漂洗", "rinse": "漂洗", "spin": "脱水", "drum": "筒",
    "wash": "洗涤", "washed": "已洗", "reservation": "预约",
    "remaining": "剩余", "run": "运行", "times": "次数",
    "heavy": "大件", "stain": "去渍", "quilt": "被褥",
    "steam": "蒸汽", "disinfection": "除菌", "aromatherapy": "香薰",
    "clothes": "衣物", "new": "新", "plewed": "免熨", "finish": "结束",
    "start": "开始", "pause": "暂停", "door": "门", "high": "高",
    "waterquantity": "水量", "water quantity": "水量",
    "has washed": "已洗", "high water quantity": "高水量",
    "cooking": "烹饪", "recipe": "菜谱", "keepwarm": "保温",
    "soak": "浸泡", "preheat": "预热", "steamoven": "蒸烤箱",
    "machine": "机器", "washer": "洗衣机",
    "channel": "信道", "frequency": "频率", "quality": "质量",
    "firmware": "固件", "version": "版本", "reboot": "重启",
    "reset": "重置", "led": "指示灯", "wired": "有线", "wireless": "无线",
    "total": "总", "average": "平均", "max": "最大", "min": "最小",
    "rssid": "RSSI", "snr": "信噪比", "ping": "时延", "loss": "丢包",
    "rate": "速率", "ssid": "SSID", "mac": "MAC", "link": "链路",
    "negotiation": "协商", "duplex": "双工", "mtu": "MTU",
    "encryption": "加密方式", "client": "客户端",
    "host": "主机", "block": "拉黑", "blacklist": "黑名单",
    # Wi-Fi 服务长尾（米家 spec 原文含拼写错误 Managerment）
    "wi-fi managerment": "Wi-Fi 管理", "wi-fi management": "Wi-Fi 管理",
    "wifi managerment": "Wi-Fi 管理", "wifi management": "Wi-Fi 管理",
    "wi-fi service set identifier": "Wi-Fi 名称",
    "wifi service set identifier": "Wi-Fi 名称",
    "wi-fi ssid hidden": "隐藏 Wi-Fi", "wifi ssid hidden": "隐藏 Wi-Fi",
    "wi-fi ssid": "Wi-Fi 名称", "wifi ssid": "Wi-Fi 名称",
    "wi-fi bandwidth": "Wi-Fi 带宽", "wifi bandwidth": "Wi-Fi 带宽",
    "guest wi-fi": "访客 Wi-Fi", "guest wifi": "访客 Wi-Fi",
    "guest network": "访客网络", "wi-fi": "Wi-Fi", "wifi": "Wi-Fi",
    "managerment": "管理", "management": "管理", "guest": "访客",
    "hidden": "隐藏", "bandwidth": "带宽", "identifier": "标识",
    "flow": "流量", "saturability": "饱和度",
    "panel": "面板", "flexible": "灵活", "jog": "点动", "relay": "继电器",
    "backlight": "背光", "mutual": "联动", "wiring": "接线",
    "button": "按键", "default": "默认", "state": "状态",
    "add": "添加", "enable": "启用", "sensor": "传感器", "method": "方式",
    "control": "控制", "speed control": "速率控制", "flow control": "流控",
    "encryption strength": "加密强度", "signal strength": "信号强度",
    "subnet mask": "子网掩码", "access mode": "接入模式",
    "dns auto mode": "DNS 自动模式", "auto mode": "自动模式",
    # 墙开/面板类长尾（dlx 等厂商 spec）
    "wiring method": "接线方式", "button type": "按键类型",
    "switch sensor": "开关传感器", "mutual control": "联动控制",
    "switch relay": "开关继电器", "default state": "默认状态",
    "backlight mode": "背光模式", "flexible mode": "灵活模式",
    "jog delay time": "点动延时", "jog enable": "点动启用",
    "flexible time": "灵活时间", "switch panel": "开关面板",
    "panel add enable": "面板添加启用",
    # 54 台实机的高频长尾（保持按频次从高到低，勿删）
    "alarm": "闹钟", "sleep mode": "睡眠模式", "no disturb": "勿扰模式",
    "match state": "配对状态", "timer": "定时", "unit": "单位",
    "illumination": "光照度", "electric current": "电流",
    "brush life level": "刷头寿命", "brush left time": "刷头剩余时间",
    "cleaning area": "清扫面积", "cleaning time": "清扫时间",
    "clean times": "清扫次数", "last clean time": "上次清扫时间",
    "mop status": "拖布状态", "sweep type": "清扫类型",
    "sweep mop type": "扫拖类型", "room information": "房间信息",
    "zone ids": "分区编号", "vacuum room ids": "房间编号",
    "restricted sweep areas": "禁区", "restricted walls": "虚拟墙",
    "carpet boost": "地毯增压", "carpet cleaning method": "地毯清洁方式",
    "carpet avoidance": "地毯避让", "carpet deep cleaning": "深度地毯清洁",
    "carpet discriminate": "地毯识别", "carpet display": "地毯显示",
    "auto mop dry": "自动烘干拖布", "auto dust arrest": "自动集尘",
    "auto wash roller": "自动清洗滚刷", "auto water change": "自动换水",
    "auto night fill light": "自动夜灯", "cleaning area": "清扫面积",
    "current physical control lock": "童锁状态",
    "enable time period": "生效时间段", "remote control list": "遥控器列表",
    "remote control addable": "可添加遥控", "remote id": "遥控器编号",
    "ac work mode": "空调工作模式", "ac state": "空调状态",
    "ac type": "空调类型", "ac ctrl library": "空调码库",
    "brand id": "品牌编号", "audio id": "音频编号",
    "tv input control": "电视信号源", "vacuum frameware version": "固件版本",
    "mop water output level": "拖布水量", "clean": "清洁",
    "alarm": "闹钟", "alarm": "闹钟", "setting": "设置",
    "request": "请求", "response": "响应", "unit": "单位",
    "common params": "通用参数", "press duration": "按压时长",
    "set device": "设置设备", "beat mode set": "节拍模式",
    "breathing mode set": "呼吸模式", "breathing rhythm": "呼吸律动",
    "body composition": "身体成分", "always favorite on": "始终最爱",
    "detergent self delivery": "洗涤剂自动投放",
    "fat": "脂肪", "bmi": "BMI", "bmr": "基础代谢",
    "mop": "拖布", "carpet": "地毯", "vacuum": "扫地机",
    "zone": "分区", "room": "房间", "area": "面积",
    "remote": "遥控", "tv": "电视", "ac": "空调",
    "illuminance": "光照度", "detergent": "洗涤剂",
    "base": "基站", "station": "基站", "tank": "水箱",
    "brush": "刷头", "roller": "滚刷", "dust": "灰尘",
    "bag": "尘袋", "dry": "干燥", "wash": "清洗",
    "clean": "清洁", "sweep": "清扫", "water": "水量",
    "output": "输出", "remain": "剩余", "left": "剩余",
    "addable": "可添加", "library": "码库", "ctrl": "控制",
    "composition": "成分", "alarm": "闹钟", "timer": "定时",
    "period": "时段", "physical": "物理", "match": "配对",
    "current": "当前", "presence": "存在", "duration": "时长",
    "sleep status": "睡眠状态", "location status": "位置状态",
    "order": "顺序", "break": "暂停", "drying": "烘干",
    "drying time": "烘干时间", "dirt": "污渍", "detection": "检测",
    "lift": "抬升", "hot": "热水", "use": "使用",
    "sweep break switch": "清扫暂停开关", "use detergent": "使用洗涤剂",
    "dirt detection": "污渍检测", "mop auto lift": "拖布自动抬升",
    "drying": "烘干", "hot water mop wash": "热水洗拖布",
    "water output for washing mop": "洗拖布水量",
    "sleep status": "睡眠状态", "location status": "位置状态",
    # 扫地机/空调/传感器长尾（202 词实机统计）
    "map": "地图", "customized": "自定义", "argument": "参数",
    "outdoor": "室外", "rhythm": "律动", "no": "否", "user": "用户",
    "info": "信息", "indoor": "室内", "cleaning": "清扫", "id": "编号",
    "object": "对象", "obj": "对象", "check": "检测", "list": "列表",
    "position": "位置", "press": "按压", "favorite": "最爱",
    "cooling": "制冷", "heating": "制热", "noise": "噪音",
    "reduction": "降噪", "temp": "温度", "ai": "AI", "action": "动作",
    "result": "结果", "statistical": "统计", "progress": "进度",
    "real": "实时", "name": "名称", "stop": "停止", "voice": "语音",
    "self": "自", "data": "数据", "offline": "离线", "online": "在线",
    "count": "次数", "wind": "风", "operation": "操作",
    "breathing": "呼吸", "one": "一", "two": "二", "three": "三",
    "four": "四", "five": "五", "six": "六", "thr": "三", "fou": "四",
    "dialog": "弹窗", "define": "自定义", "furniture": "家具",
    "route": "路径", "ids": "编号", "outswing": "向外摆风",
    "scene": "场景", "record": "记录", "cloud": "云端", "video": "视频",
    "start": "开始", "included": "包含", "angle": "角度",
    "screen": "屏幕", "night": "夜间", "eco": "节能", "heater": "加热",
    "effect": "效果", "air": "空气", "pipe": "管路", "lever": "拨杆",
    "valve": "阀门", "mach": "机器", "serial": "序列", "motion": "移动",
    "working": "工作", "complete": "完成", "arrest": "收集",
    "exit": "退出", "config": "配置", "cfg": "配置",
    "installed": "已安装", "edge": "沿边", "plugin": "插件",
    "remind": "提醒", "depletion": "耗尽", "reminder": "提醒",
    "notice": "通知", "obstacle": "障碍物", "avoidance": "避让",
    "strategy": "策略", "first": "一", "third": "三",
    "fourth": "四", "outer": "外", "times": "次数", "repeat": "重复",
    "capture": "抓拍", "wake": "唤醒", "up": "开", "sewage": "污水",
    "sill": "门槛", "for": "用于", "automation": "自动化",
    "cmd": "指令", "flag": "标记", "params": "参数",
    "trajectory": "轨迹", "dimensional": "立体", "backup": "备份",
    "restore": "恢复", "disturb": "勿扰", "cur": "当前", "url": "地址",
    "flash": "闪光", "recording": "录像", "warnings": "告警",
    "visible": "可见", "shared": "共享",
    # 连字符复合词（须在逐词前命中，否则会被拆坏）
    "serial no": "序列号", "bk serial no": "备用序列号",
    "external serial no": "外部序列号", "firmwareversion": "固件版本",
    "firmware version": "固件版本", "fourway valve switch": "四通阀开关",
    "fourway valve": "四通阀", "expansion valve": "膨胀阀",
    "compressor frequency": "压缩机频率", "fade time": "渐变时间",
    "balance time": "平衡时间", "detect mode": "检测模式",
    "beat mode set": "节拍模式", "always favorite on": "始终最爱",
    "automatic heating": "自动制热", "lightactivated level": "光控档位",
    "contact state": "门磁状态", "door state": "门状态",
    "occupancy status": "有人状态", "guard mode": "安防模式",
    "heart rate detection": "心率检测", "has someone duration": "有人时长",
    "abnormal condition": "异常状态", "overwet protect": "过湿保护",
    "virtual param": "虚拟参数", "dryer": "烘干机",
    "flex switch": "灵动开关", "connect device ids": "已连接设备",
    "examine": "检测", "examine": "检测",
    "worry free clean mode": "无忧清洁",
    "image distortion correction": "图形畸变校正",
}

# 连字符复合词：先于逐词翻译命中，避免 "bk-serial-no" 拆成 "序列否"
COMPOUND_CN = {
    "always-favorite-on": "始终最爱", "automatic-heating": "自动制热",
    "balance-time": "平衡时间", "beat-mode-set": "节拍模式",
    "breathing-mode-set": "呼吸模式", "bk-serial-no": "备用序列号",
    "external-serial-no": "外部序列号", "compressor-frequency": "压缩机频率",
    "detect-mode": "检测模式", "expansion-valve": "膨胀阀",
    "fade-time": "渐变时间", "fan-percent": "风速百分比",
    "fault-value": "故障值", "fourway-valve-switch": "四通阀开关",
    "humidity-range": "湿度范围", "lightactivated-level": "光控档位",
    "longitude-latitude": "经纬度", "lowest-brightness": "最低亮度",
    "off-to-center": "关闭到居中", "offline-msg-cnt": "离线消息数",
    "only-upload-count": "仅上传次数", "outdoor-exhaust-temp": "室外排气温度",
    "pluginversion": "插件版本", "radar-performance": "雷达性能",
    "realindoor-fan-lever": "室内风速档", "rec-three": "录制三",
    "report-offline-data": "上报离线数据", "room-size": "房间面积",
    "running-duration": "运行时长", "screen-save-time": "息屏时间",
    "set-device": "设置设备", "set-parameter-one": "设置参数一",
    "set-parameter-two": "设置参数二", "share-user-list": "共享用户列表",
    "stay-duration": "停留时长", "swing-all": "全部摆风",
    "user-age": "用户年龄", "user-bfp": "用户体脂率",
    "user-height": "用户身高", "user-sex": "用户性别",
    "userinfolist": "用户信息", "ver-lock-detail": "版本锁定详情",
    "sn": "序列号", "miid": "设备编号", "child lcok": "童锁",
    "temperature display unit": "温度显示单位",
    "wind direction": "风向", "wind sensation": "风感",
    "detection sensitivity": "检测灵敏度",
    "device inactive time": "设备离线时长",
    "filter used time": "滤芯使用时长",
    "hour system": "小时制", "night shot": "夜视",
    "self check items": "自检项目", "self check results": "自检结果",
    "visible to shared users": "对共享用户可见",
    "customized property-1": "自定义属性一",
    "ac ctrl library crc32": "空调码库校验",
}

# 长尾单字（补齐后空格分词也能整句成中文）
WORD_CN.update({
    "sensitivity": "灵敏度", "system": "制", "stop": "停",
    "shot": "抓拍", "items": "项目", "item": "项目", "results": "结果",
    "display": "显示", "unit": "单位", "users": "用户", "user": "用户",
    "to": "至", "direction": "方向", "sensation": "感",
    "lcok": "锁", "crc32": "校验", "property": "属性",
    "soft": "柔", "inactive": "离线", "used": "已用",
    "improve": "改善", "tar": "目标", "relieve": "缓解",
    "deflector": "导风板", "condensation": "凝露",
    "heat": "制热", "end": "结束",
})

# 四路开关服务名
_SWITCH_SVC = {
    "first": "一路", "second": "二路", "third": "三路", "fourth": "四路",
    "fifth": "五路", "sixth": "六路",
}

# 枚举值中文
VALUE_CN = {
    "on": "开", "off": "关", "auto": "自动", "sleep": "睡眠", "quiet": "安静",
    "standard": "标准", "strong": "强力", "max": "全速", "favorite": "最爱",
    "cool": "制冷", "heat": "制热", "dry": "除湿", "fan": "送风",
    "low": "低", "mid": "中", "medium": "中", "high": "高",
    "manual": "手动", "idle": "待机", "charging": "充电中",
    "sweeping": "清扫中", "paused": "已暂停", "docked": "回充中",
    "automatic": "自动", "connected": "已连接", "disconnected": "未连接",
    "enabled": "启用", "disabled": "禁用", "dhcp": "DHCP",
    "pppoe": "PPPoE", "static": "静态", "unknown": "未知",
    "normal": "正常", "fault": "故障", "kilogram": "千克",
    "half kilogram": "斤", "celsius": "摄氏度", "fahrenheit": "华氏度",
    # 开关/传感器枚举（bull.switch 等）
    "wired and wireless": "有线与无线", "wireless": "无线", "wired": "有线",
    "no faults": "无故障", "load faults": "负载故障",
    "no neutral": "单火", "neutral wire": "零火",
    "not charging": "未充电", "not chargeable": "不支持充电",
    "playing": "播放中", "default": "默认",
    # 开关面板配置
    "scene switch": "场景开关", "flexible switch": "灵动开关",
    "inching switch": "点动开关", "local": "本地按键", "remote": "遥控按键",
    # 洗衣机模式：厂商 desc 里中英混写，整句收录才对得上
    "heavy 清洗": "大件洗", "heavy": "大件",
    "drum 清洁": "筒清洁", "drum": "筒清洁",
    "new-clothes 清洗": "新衣洗", "new-clothes": "新衣",
    "plewed 清洗干燥": "免熨洗烘", "plewed": "免熨",
    "stain 清洗": "去渍洗", "stain": "去渍",
    "steam disinfection 清洗": "蒸汽除菌", "steam disinfection": "蒸汽除菌",
    "aromatherapy 清洗": "香薰洗", "aromatherapy": "香薰",
    "干燥空气清洗": "空气洗",
    "制冷 quilt": "被褥", "quilt": "被褥",
    "finish 清洗": "结束洗衣", "finish": "结束",
    "start 清洗": "开始洗衣",
    # 常见状态值
    "running": "运行中", "standby": "待机", "finished": "已完成",
    "door open": "门未关", "door closed": "门已关",
    "no water": "缺水", "full": "已满", "empty": "空",
}

# 属性 type slug → 中文。比逐词翻译可靠，也决定这条属性值不值得显示
SLUG_CN = {
    "on": "开关", "switch": "开关", "brightness": "亮度", "mode": "模式",
    "fault": "故障", "battery-level": "电量", "mute": "静音",
    "temperature": "温度", "relative-humidity": "湿度", "volume": "音量",
    "alarm": "报警", "color-temperature": "色温", "color": "颜色",
    "fan-level": "风速", "vertical-swing": "上下摆风",
    "horizontal-swing": "左右摆风", "swing": "摆风", "status": "状态",
    "playing-state": "播放状态", "text-content": "文本内容",
    "physical-controls-locked": "童锁", "child-lock": "童锁",
    "current-physical-control-lock": "童锁状态", "no-disturb": "免打扰",
    "eco": "节能模式", "sleep-mode": "睡眠模式", "anti-flicker": "防闪断",
    "wiring-method": "接线方式", "default-power-on-state": "通电默认状态",
    "default-one": "默认状态", "default-state": "默认状态",
    "press-duration": "按压时长", "jog-delay-time": "回弹延时",
    "electric-power": "功率", "power-consumption": "用电量",
    "electricity": "用电量", "voltage": "电压", "electric-current": "电流",
    "illumination": "照度", "guard-mode": "布防模式",
    "target-temperature": "目标温度", "target-humidity": "目标湿度",
    "filter-life-level": "滤芯剩余", "brush-life-level": "主刷寿命",
    "brush-left-time": "主刷剩余", "saturability": "饱和度",
    "speed-level": "风速档位", "fragrance-out-time": "扩香时长",
    "play-loop-mode": "循环模式", "detergent-self-delivery": "洗涤剂自动投放",
    "silent-execution": "静默执行", "button-type": "按键类型",
    "switch-status": "开关状态", "delay": "延时", "timer": "定时",
    "heart-rate-detection": "心率检测", "ringtone": "铃声",
    "wifi-ssid": "WiFi 名称", "wifi-encrypted-password": "WiFi 密码",
    "wifi-channel": "WiFi 信道", "wifi-bandwidth": "WiFi 频宽",
    "signal-strength": "信号强度", "encrypted-strength": "信号强度",
    "remote-control-addable": "可添加遥控", "connected-device-number": "连接设备数",
    "download-speed": "下载速度", "upload-speed": "上传速度",
    "charging-state": "充电状态", "contact-state": "开合状态",
    "motion-detection": "移动侦测", "switch-relay": "继电器模式",
    "flexible-time": "灵动时长", "playing-state": "播放状态",
    # 开关面板 / 路由 / 香氛机等设备的杂项设置项
    "baby-mode": "婴儿模式", "auto-fragrance": "自动香氛",
    "backlight-detect": "背光检测", "interlocking-mode": "互锁模式",
    "device-language": "设备语言", "count-down-setting": "倒计时设置",
    "backlight-mode-i": "背光模式一", "backlight-mode-ii": "背光模式二",
    "backlight-mode-iii": "背光模式三", "backlight-mode-iiii": "背光模式四",
    "c-one-countdown-time": "倒计时一时间", "c-two-countdown-time": "倒计时二时间",
    "c-three-down-time": "倒计时三时间",
    "flexible-mode-a": "灵活模式甲", "flexible-mode-b": "灵活模式乙",
    "flexible-mode-c": "灵活模式丙",
    "jog-enable-a": "点动启用甲", "jog-enable-b": "点动启用乙",
    "jog-enable-c": "点动启用丙", "jog-enable-d": "点动启用丁",
    "panel-add-enable-a": "面板接入甲", "panel-add-enable-b": "面板接入乙",
    "panel-add-enable-d": "面板接入丁",
    "mutual-control-i": "联动控制一", "mutual-control-ii": "联动控制二",
    "mutual-control-iii": "联动控制三", "mutual-control-iiii": "联动控制四",
    "ip-address": "IP 地址", "static-ip-address": "静态 IP 地址",
    "gateway-ip-address": "网关 IP 地址", "dns-ip-address": "DNS 地址",
    "dns-auto-mode": "自动获取 DNS", "ppp-username": "宽带账号",
    "ppp-encrypted-password": "宽带密码",
    "usb-a-always-on": "USB 常供电", "usb-a-countdown-time": "USB 倒计时",
}

# 动作描述 → 中文（Toggle 这类和开关重复，直接不显示）
ACTION_CN = {
    "toggle": "", "play": "播放", "pause": "暂停",
    "previous": "上一曲", "next": "下一曲", "stop": "停止",
    "all-on": "全部开启", "all-off": "全部关闭",
    "match-code": "配对遥控器", "clear-code": "清除配对",
    "restore-factory": "恢复出厂设置",
    # 插座/开关的辅助功能
    "normal-mode": "普通模式", "mixed-mode": "混合模式",
    "follow-led": "跟随指示灯", "opposition-led": "反向指示灯",
    "led-cofig-on": "指示灯联动开启", "led-cofig-off": "指示灯联动关闭",
    "local-timing-on": "开启本地定时", "local-timing-off": "关闭本地定时",
    "cycle-timing-on": "开启循环定时", "cycle-timing-off": "关闭循环定时",
    "overcharging-on": "开启过充保护", "overcharging-off": "关闭过充保护",
    "turn-on": "开启", "turn-off": "关闭", "tv-switchon": "开机",
    "wakeup-device": "唤醒设备", "end-of-reception": "接收结束",
    "update-user": "更新用户", "del-user": "删除用户",
    "del-share-users": "删除共享用户", "query-update-user": "查询用户更新",
    "requset-user-list": "获取用户列表",
    "update-base-weight": "更新基站重量",
    "one-clear-code": "清除配对一", "two-clear-code": "清除配对二",
    "three-clear-code": "清除配对三", "four-clear-code": "清除配对四",
    "one-match-code": "配对一", "two-match-code": "配对二",
    "three-match-code": "配对三", "four-match-code": "配对四",
    # 灯 / 风扇 / 开关：手机端真实可点的控制项（原先未收录，被整条过滤）
    "all-open": "全部开启", "all-close": "全部关闭",
    "brightness-up": "调亮", "brightness-down": "调暗",
    "toggle-light-mode": "切换灯光模式", "toggle-mode": "切换模式",
    "loop-mode": "循环模式", "loop-gear": "循环档位",
    "seek": "跳转进度", "fragrance-delivery": "释放香氛",
    # 扫地机器人：清扫 / 建图 / 地图 / 回充（get-* / set-map 等内部 RPC 仍不显示）
    "start-sweep-mop": "扫拖一体", "start-vacuum-room-sweep": "按房间清扫",
    "start-only-sweep": "仅清扫", "start-sweep-before-mopping": "先扫后拖",
    "start-custom-sweep": "开始自定义清扫",
    "temporary-cleaning-room": "临时清扫房间",
    "temporary-cleaning-zone": "临时清扫区域",
    "spot-cleaning": "定点清扫", "start-patrol": "开始巡逻",
    "pause-sweeping": "暂停清扫", "stop-sweeping": "停止清扫",
    "continue-sweep": "继续清扫", "start-charge": "开始充电",
    "stop-and-gocharge": "停止并回充",
    "start-build-map": "开始建图", "pause-build-map": "暂停建图",
    "continue-build-map": "继续建图",
    "stop-build-map-and-gocharge": "停止建图并回充",
    "save-map": "保存地图", "clear-map": "清除地图",
    "delete-map": "删除地图", "merge-rooms": "合并房间",
    "split-room": "分割房间",
    # 基站 / 维护：修正逐词直译的生硬 label（停 X → 停止 X）
    "start-base-station-cleaning": "开始基站清洁",
    "start-mop-wash": "开始拖布清洗", "stop-mop-wash": "停止拖布清洗",
    "start-self-clean": "开始自清洁", "stop-self-clean": "停止自清洁",
    "start-wash-roller": "开始清洗滚刷", "stop-wash-roller": "停止清洗滚刷",
    "start-dry": "开始干燥", "stop-dry": "停止干燥",
    "start-dust-arrest": "开始集尘",
    "start-water-self-check": "开始水量自检",
    "stop-working": "停止工作",
    "reset-detergent-management-level": "重置洗涤剂档位",
    # 传感器 / 体脂秤同步（厂商 synic 拼写照收）
    "start-synic": "开始同步", "stop-synic": "停止同步", "sync": "同步",
}

# 服务名（未收录的走 _cn 逐词翻译，仍译不出就整组不显示）
SERVICE_CN.update({
    "switch": "开关", "switch-sensor": "按键", "power-consumption": "用电数据",
    "setting": "设置", "function": "功能设置", "data": "", "time": "",
    "auxiliary-switch": "辅助开关", "all-switch": "总控", "indicator-led": "指示灯",
    "switch-map": "开关映射", "multi-ctrl-binding": "多控绑定",
    "gateway": "网关", "alarm": "报警", "light": "指示灯",
    "motion-sensor": "人体感应", "mosquito-dispeller": "驱蚊",
    "diffuser": "香氛", "count-down": "倒计时", "delay": "延时",
})

# 用电类属性在顶部做成数据块，不在下面重复成行
KPI_TYPES = ("power-consumption", "electric-power", "voltage", "electric-current")
KPI_UNIT = {"power-consumption": "kWh", "electric-power": "W",
            "voltage": "V", "electric-current": "mA"}

# 厂商塞私有数据的属性：满量程 uint32、内部 ctrl/config、时间戳等
_JUNK_TYPE = {"ctrl", "config", "logdata", "log", "number", "state",
              "time", "unix", "clock", "current-time", "time-zone",
              "local-timing", "seek-time", "common-params", "syncinfo"}
_JUNK_PREFIX = ("data-", "panel-mac-", "customized-", "rec-", "set-parameter-",
                "log-", "encrypt", "remote-control-list", "enable-time-period",
                "history-data", "online-data", "offline-data",
                "system-parm", "flag-bit")


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def _has_latin_word(text: str) -> bool:
    """还残留成词英文（单个字母后缀 a/ii 不算，IP/USB 之类由词表显式给出）"""
    return bool(re.search(r"[A-Za-z]{2,}", text or ""))


def _is_healthy_fault(prop: dict, value) -> bool:
    """故障类只读属性处于「正常」→ 没有信息量，米家也不显示"""
    t = (prop.get("type") or "").lower()
    if t not in ("fault", "faults") and "故障" not in prop_label(prop):
        return False
    if "write" in (prop.get("access") or []):
        return False
    if value is None:
        return True
    items = prop.get("list") or []
    if items:
        for item in items:
            if str(item.get("value")) == str(value):
                return item.get("value") in (0, "0", False)
        return False
    if isinstance(value, bool):
        return not value
    if prop.get("format") == "string":
        return str(value).strip() in ("", "0", "none", "None")
    try:
        return float(value) == 0
    except (TypeError, ValueError):
        return False


def prop_label(prop: dict) -> str:
    """属性中文名；译不出中文返回 ""（宁可不显示，也不露英文）"""
    t = _label(PROP_CN, prop.get("desc") or "", prop.get("type") or "")
    if not t:
        t = SLUG_CN.get((prop.get("type") or "").lower(), "")
    if not t:
        # 逐词拼凑：只要还残留整词英文，说明没译全，宁可不显示
        t = _cn(PROP_CN, (prop.get("type") or "").replace("-", " "))
        if _has_latin_word(t):
            return ""
    return t if _has_cjk(t) else ""


def ui_prop(prop: dict) -> bool:
    """这条规格属性是否该出现在界面上"""
    t = (prop.get("type") or "").lower()
    if not t or t in _JUNK_TYPE or any(t.startswith(p) for p in _JUNK_PREFIX):
        return False
    rng = prop.get("range")
    known = t in KPI_TYPES or t in SLUG_CN
    if (rng and len(rng) >= 2 and float(rng[1]) >= 2 ** 31
            and not known):
        return False                        # 满量程 uint32 且说不出含义 = 数据容器
    return bool(prop_label(prop))


def ui_action(act: dict) -> bool:
    slug = re.sub(r"[ _]+", "-", (act.get("desc") or "").strip().lower())
    if not slug:
        return False
    if slug in ACTION_CN and not ACTION_CN[slug]:
        return False                        # 显式收录为空 → 与开关重复，不显示
    if slug in _JUNK_TYPE or any(slug.startswith(p) for p in _JUNK_PREFIX):
        return False                        # 私有数据服务的动作，同属性一样丢弃
    return bool(action_label(act))


def action_label(act: dict) -> str:
    slug = re.sub(r"[ _]+", "-", (act.get("desc") or "").strip().lower())
    if slug in ACTION_CN:
        return ACTION_CN[slug]
    t = prop_label({"desc": act.get("desc") or "", "type": slug})
    return "" if _has_latin_word(t) else t


def enum_items(prop: dict) -> list[tuple[object, str]]:
    """值的 (原始值, 中文名) 列表；译不出的选项丢弃"""
    out = []
    for item in prop.get("list") or []:
        val = item.get("value")
        text = _cn(VALUE_CN, item.get("description") or str(val))
        if not _has_cjk(text):
            text = _cn(PROP_CN, f"gear {val}") or ""
        if _has_cjk(text):
            out.append((val, text))
    return out


def service_title(svc: dict) -> str:
    stype = (svc.get("type") or "").strip().lower()
    if stype in SERVICE_CN:
        return SERVICE_CN[stype]
    t = _label(SERVICE_CN, svc.get("desc") or "", stype)
    if not t:
        t = _cn(SERVICE_CN, stype.replace("-", " "))
    # 多路开关：Left/Middle/Right Switch Service → 左路开关
    m = re.match(r"^(left|middle|right)[ \-]switch[ \-]service$",
                 (svc.get("desc") or "").strip().lower())
    if m:
        t = {"left": "左路开关", "middle": "中路开关", "right": "右路开关"}[m.group(1)]
    return t if _has_cjk(t) else ""


SKIP_SERVICES = {"device-information", "firmware-upgrade", "event", "time",
                 "zigbee", "wifi", "bluetooth", "multi-ctrl-binding",
                 "virtual-service", "switch-map"}

# 页面上还能操作的行不足这个数、只读行却很多时，把只读行整体收进折叠卡。
# 手机米家只把能点的摆在明面上，状态数字收在「更多设置」里。
FOLD_MIN_ROWS = 8


def _is_cjk(ch: str) -> bool:
    return "一" <= ch <= "鿿"


def _cn(mapping: dict, en: str) -> str:
    """先查整句映射，再查双词组合，最后逐词翻译；未识别词保留原文"""
    text = (en or "").strip()
    if not text:
        return ""
    key = text.lower()
    if key in mapping:
        return mapping[key]
    if key in WORD_CN:
        return WORD_CN[key]
    # 连字符复合词整句命中（compressor-frequency → 压缩机频率）
    norm = re.sub(r"[ _]+", "-", key)
    if norm in COMPOUND_CN:
        return COMPOUND_CN[norm]
    # 空格分词后所有段都收录 → 整句归一（Detection Sensitivity）
    seg = [s for s in re.split(r"[\s\-_]+", key) if s]
    if len(seg) > 1 and all(s in WORD_CN for s in seg):
        return "".join(WORD_CN[s] for s in seg)
    # 四路开关服务名：First Switch Service → 一路开关
    m = re.match(r"^(first|second|third|fourth|fifth|sixth)[ \-]switch[ \-]service$", key)
    if m:
        return f"{_SWITCH_SVC[m.group(1)]}开关"
    words = re.split(r"\s+", key)
    # 双词组合整查（"network connection type" 这类长尾）
    if len(words) >= 2:
        for n in (len(words), len(words) - 1, 2):
            combo = " ".join(words[:n])
            hit = mapping.get(combo) or WORD_CN.get(combo)
            if hit:
                rest = " ".join(words[n:])
                if not rest:
                    return hit
                tail = _cn(mapping, rest)
                # 中英边界补空格（Wi-Fi 信道），中文相邻不补（子网掩码）
                cjk = lambda ch: "一" <= ch <= "鿿"  # noqa: E731
                return hit + (" " if cjk(hit[-1]) != cjk(tail[0]) else "") + tail
    out = ""
    for w in text.split():
        lw = w.lower().strip("-_/")
        tok = WORD_CN.get(lw)
        if tok is None and ("-" in lw or "_" in lw):
            # 连字符类型串：flexible-mode → 灵活模式；无词可译则保留原串
            parts = [p for p in re.split(r"[-_]+", lw) if p]
            # 丢弃尾部无意义单字符段（flexible-mode-d 的 "d"）
            while len(parts) > 1 and len(parts[-1]) == 1 and parts[-1] not in WORD_CN:
                parts.pop()
            sub_parts = [WORD_CN.get(p, p) for p in parts]
            if any(sp != p for sp, p in zip(sub_parts, parts)):
                sub = ""
                for p, pt in zip(parts, sub_parts):
                    if sub and not (_is_cjk(sub[-1]) and _is_cjk(pt[0])):
                        sub += " "
                    sub += pt
                tok = sub
        if tok is None:
            tok = w
        if out and not (_is_cjk(out[-1]) and _is_cjk(tok[0])):
            out += " "
        out += tok
    return out


_JUNK_DESC = re.compile(
    r"^(?:"
    r"[a-z]{2,8}-[a-z0-9]{2,10}"                                  # dlx-md04k
    r"|toggle-[a-z]"                                              # toggle-a
    r"|msg[a-z]"                                                  # msga / msgb
    r"|(?:rec|set|function)-[a-z]+(?:[- ](?:one|two|three|four|five|six|thr|fou|fiv))?"
    r")$"
)   # 厂商占位串：不显示，避免界面露出无意义英文


def _label(mapping: dict, en: str, fallback: str = "") -> str:
    """翻译描述；厂商垃圾串（dlx-md04k 这类）回退到 spec type slug；仍无解返回空"""
    text = (en or "").strip()
    t = _cn(mapping, text)
    if t != text or not text:
        return t
    if fallback and _JUNK_DESC.match(text):
        t = _cn(mapping, fallback)
        if t != fallback:
            return t
    return "" if _JUNK_DESC.match(text) else t


def _fmt_value(prop: dict, value) -> str:
    if value is None:
        return "--"
    fmt = prop.get("format", "")
    desc = (prop.get("desc") or "").lower()
    # 枚举：value-list 里查中文（云端可能返回字符串数字，统一按 str 比较）
    vl = prop.get("list") or []
    if vl:
        for item in vl:
            if str(item.get("value")) == str(value):
                return _cn(VALUE_CN, item.get("description") or str(value))
        return str(value)
    if fmt == "bool" or isinstance(value, bool):
        truthy = value in (True, 1, "1", "true", "True")
        if "fault" in desc:
            return "故障" if truthy else "无故障"
        return "开" if truthy else "关"
    if fmt == "float":
        try:
            return f"{float(value):.1f}"
        except (TypeError, ValueError):
            return str(value)
    return str(value)


_UNIT_CN = {
    "celsius": "°C", "percentage": "%", "seconds": "秒", "minutes": "分钟",
    "hours": "小时", "ms": "毫秒", "watts": "W", "watt": "W", "kWh": "kWh",
    "V": "V", "mA": "mA", "lux": "lx", "kelvin": "K", "rgb": "", "none": "",
}


def _unit(prop: dict) -> str:
    return _UNIT_CN.get(prop.get("unit") or "", "")


def _fmt_kpi(prop: dict, value) -> str:
    """顶部数据块：功率/电压/电流取整，用电量两位小数"""
    if value is None:
        return "--"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "--"
    kind = prop.get("type")
    if kind == "power-consumption":
        return f"{v:.2f}"
    if kind == "electric-power":
        return f"{v:.0f}" if v >= 10 else f"{v:.1f}"
    return f"{v:.0f}"


class SpecDevicePage(Page):
    """按设备真实规格渲染全部功能"""
    _specReady = Signal(object, str)      # 跨线程回主线程（工作线程无事件循环，QTimer 无效）
    _probeReady = Signal(object)

    def __init__(self, win, device_id: str):
        super().__init__(win)
        self.device_id = device_id
        self.device = self.store.device(device_id)
        self._controls: list[tuple[str, QWidget, str]] = []  # (prop_key, widget, kind)
        self._kpi_refs: dict[str, tuple[int, int, dict]] = {}
        self._kpi_labels: dict[str, QLabel] = {}
        self._status_label = None
        self._watts_label = None
        self._power_btn = None
        # 云端真的会回值的坐标；None 表示不按探测结果过滤（本地设备/探测未跑）
        self._live_coords: set[str] | None = None
        self._probe_tried: set[str] = set()
        self._live_total = 0
        self._probe_done = False
        self._probe_hooked = False
        self._specReady.connect(self._on_spec_ready)
        self._probeReady.connect(self._on_probe_ready)

        from ..widgets.basic import NavHeader, ScrollPage
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        d = self.device
        self.nav = NavHeader(d.name, f"{d.room} · {d.kind_label}")
        self.nav.back_clicked.connect(win.pop_page)
        from ..widgets.basic import IconButton
        star = IconButton("star" if d.favorite else "star_off", size=40,
                          bg="#EFF1F5", icon_size=19,
                          fg=C.ORANGE if d.favorite else C.TEXT_2)
        star.clicked.connect(lambda: self._toggle_star())
        self.nav.right.addWidget(star)
        root.addWidget(self.nav)

        self.scroll = ScrollPage(self)
        self.scroll.body.setSpacing(16)
        loading = QLabel("正在加载设备规格…")
        loading.setFont(font(13))
        loading.setStyleSheet(f"color:{C.TEXT_2}")
        loading.setAlignment(Qt.AlignCenter)
        loading.setFixedHeight(160)
        self.scroll.body.addWidget(loading)
        root.addWidget(self.scroll, 1)

        self.store.device_updated.connect(self._on_updated)
        QTimer.singleShot(0, self._load_spec)

    # ------------------------------------------------------------ 规格加载
    def _on_spec_ready(self, controls: list, err: str = ""):
        """工作线程结果的统一入口：页面可能已经在返回动画里被销毁。

        直接把信号连到 `_build` 时，用户点开设备页立刻按 Esc 返回，后台
        线程仍在拉规格；晚到的结果会在 `_clear_scroll()` 里触到已删除的
        C++ 对象，日志留下 `RuntimeError: wrapped C/C++ object of type
        SpecDevicePage has been deleted`。此时结果已无接收方，静默丢弃。
        """
        try:
            self._build(controls, err)
        except RuntimeError:
            return

    def _is_live(self, siid: int, piid: int) -> bool:
        """这个坐标云端会回值吗。

        `_live_coords` 为 None 表示不做过滤（本地设备、或还没探测）。探测完成
        后它是一组「试过且真的回了值」的坐标；`_probe_tried` 是这次探测实际
        问过云端的坐标。只有「问过但没回值」的才剔掉——探测覆盖不到的坐标
        （字符串参数、动作入参等）保持原样，不能因为没问过就当成读不到。
        """
        if self._live_coords is None:
            return True
        key = f"{siid}.{piid}"
        if key not in self._probe_tried:
            return True
        return key in self._live_coords

    def _nothing_live(self) -> bool:
        """探测完成且一个坐标都读不到：这台设备云端没开读取通道。"""
        return self._probe_done and self._live_coords is not None \
            and not self._live_coords

    def _on_probe_ready(self, result):
        """云端探测结果回来了：记下真正会回值的坐标，再渲染。"""
        try:
            if not isinstance(result, dict):
                return
            if result.get("failed"):
                # 探测本身出错（断网、接口异常）不等于「云端不给数据」。
                # 这时按规格照常渲染，不能因为一次网络失败就把整页功能藏掉。
                self._probe_done = False
                self._live_coords = None
                self._probe_tried = set()
                self._load_controls()
                return
            values = result.get("values") or {}
            self._probe_done = True
            self._live_coords = set(values.keys())
            self._probe_tried = set(result.get("attempted") or [])
            self._live_total = int(result.get("total") or 0)
            # 顺手把拿到的真实值写进设备，顶部卡片的状态才不是 "--"
            if values and self.device is not None:
                for key, val in values.items():
                    if self.device.props.get(key) != val:
                        self.device.props[key] = val
        except RuntimeError:
            return
        self._load_controls()

    def _load_spec(self):
        """先探云端会回哪些坐标，再渲染——探测不到的行一律不显示。

        小米没有对全部型号开放 miot 属性读取：路由器 ra80/rd03 的所有坐标回
        -704002000，部分网关子设备回 -704040003。照规格渲染的结果是整页「--」
        加一堆按了不响应的开关，用户只会问「这还是啥也没有」。所以先问一次
        云端，只把真能读到值的功能摆出来。
        """
        bridge = getattr(self.win, "bridge", None)
        model = self.device.props.get("model", "")
        if bridge is None or not model:
            self._build_error("无法获取设备规格（云端模块不可用）")
            return
        if not self.device.props.get("did"):
            # 本地设备没有云端通道，探测无意义，照规格渲染全部
            self._live_coords = None
            self._load_controls()
            return
        if self._live_coords is None:
            if not self._probe_hooked:
                self._probe_hooked = True

                def relay(device_id, result):
                    # probe_ready 是桥上的全局信号，所有设备共用；只接自己那条。
                    # 工作线程 emit → 这里可能已经不在同一线程，转回自身信号派发。
                    if device_id != self.device_id:
                        return
                    try:
                        self._probeReady.emit(result)
                    except RuntimeError:
                        pass

                bridge.probe_ready.connect(relay)
            bridge.probe_device(self.device_id)
            return
        self._load_controls()

    def _load_controls(self):
        bridge = getattr(self.win, "bridge", None)
        model = self.device.props.get("model", "")
        if bridge is None or not model:
            self._build_error("无法获取设备规格（云端模块不可用）")
            return
        cached = bridge._spec_ctl_cache.get(
            f"{model}#{int(self.device.props.get('split_module') or 0)}"
            if self.device.props.get("split_parent") else model)
        if cached is not None:
            self._build(cached)
            return

        def emit_result(ctl, err):
            # Signal 源对象随页面 deleteLater 销毁后，emit 本身会抛
            # `RuntimeError: Signal source has been deleted`。工作线程里
            # 没有事件循环，只能就地吞掉。
            try:
                self._specReady.emit(ctl, err)
            except RuntimeError:
                pass

        def work():
            try:
                controls = bridge.spec_controls(model, self.device)
            except Exception as exc:                   # noqa: BLE001
                emit_result([], str(exc))
                return
            emit_result(controls, "")
        threading.Thread(target=work, daemon=True).start()

    def _clear_scroll(self):
        lay = self.scroll.body
        # _Body 末尾压着一个弹性占位块，它不能跟着一起删：删了之后
        # 下一次 addWidget 的 _pin() 会去 indexOf 一个已销毁的 C++ 对象，
        # 抛 RuntimeError: Internal C++ object already deleted。
        tail = getattr(lay, "_tail", None)
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is None or w is tail:
                continue
            w.deleteLater()
        if tail is not None:
            lay.addWidget(tail, 0)

    def _build_error(self, msg: str):
        self._clear_scroll()
        lab = QLabel(msg)
        lab.setFont(font(13))
        lab.setStyleSheet(f"color:{C.TEXT_2}")
        lab.setAlignment(Qt.AlignCenter)
        lab.setFixedHeight(160)
        self.scroll.body.addWidget(lab)

    # ------------------------------------------------------------ 渲染
    def _build(self, controls: list, err: str = ""):
        self._clear_scroll()
        self._controls.clear()
        self._kpi_refs = {}
        self._kpi_labels = {}
        self._power_btn = None
        if not controls:
            self._build_error(err or "该设备未提供可用规格（可能不支持云端控制）")
            return
        # 云端一个坐标都不回值：这台型号没开放 miot 读取（如路由器 ra80/rd03
        # 全部回 -704002000）。与其铺一整页「--」和按不动的开关，不如直说。
        if self._nothing_live():
            self._build_error("小米没有对这台设备开放云端读取，"
                              "暂时只能显示基本信息")
            return

        # 主开关 + 用电数据（从真实规格里挑，其余属性照常渲染）
        power_ref = None
        for svc in controls:
            for prop in svc["props"]:
                if not self._is_live(svc["siid"], prop["piid"]):
                    continue        # 云端读不到：既不能显示读数，也不该给个按不动的键
                t = (prop.get("type") or "").lower()
                if t in KPI_TYPES and t not in self._kpi_refs and \
                        "read" in prop["access"]:
                    self._kpi_refs[t] = (svc["siid"], prop["piid"], prop)
                if power_ref is None and prop["format"] == "bool" and \
                        "write" in prop["access"] and t in ("on", "switch", "power"):
                    power_ref = (svc["siid"], prop["piid"], prop)
        self._build_hero(power_ref)

        # 播放控制（音箱）→ 媒体英雄卡：上一曲 / 播放暂停 / 下一曲
        media_svc = next(
            (s for s in controls
             if {"play", "pause"} <=
             {(a["desc"] or "").strip().lower() for a in s["actions"]}),
            None)
        if media_svc:
            self._build_media_hero(media_svc)

        # 顶部已展示的属性不再重复成行
        used = {f"{s}.{p}" for s, p, _ in self._kpi_refs.values()}
        if getattr(self, "_power_key", None):
            used.add(self._power_key)

        # 先把每个服务的属性分成「能按的」和「只读的」两类：只读项如果足够多，
        # 一律收进页尾的折叠卡里。手机米家也是这么做的——明面上只放能操作的，
        # 状态数字收在「更多」里；逐条摊开就会变成面板调试界面，用户看不懂。
        plan: list[tuple[dict, list[dict], list[dict], list[dict]]] = []
        read_rows_total = 0
        force_fold = False
        for svc in controls:
            svc_type = (svc.get("type") or "").lower()
            if svc_type in SKIP_SERVICES:
                continue
            props = [p for p in svc["props"]
                     if ui_prop(p) and f"{svc['siid']}.{p['piid']}" not in used
                     and self._is_live(svc["siid"], p["piid"])]
            is_media = media_svc is not None and svc["siid"] == media_svc["siid"]
            actions = [] if is_media else [a for a in svc["actions"] if ui_action(a)]
            if not props and not actions:
                continue
            live = [p for p in props if "write" in (p.get("access") or "")]
            readonly = [p for p in props if p not in live]
            # 开关服务只留「开关」：模式（有线与无线）和接线方式是接线时的
            # 一次性配置，摆到明面上只会让四路开关看起来像调试面板。
            if svc_type == "switch":
                keep = [p for p in live
                        if (p.get("type") or "").lower() in ("on", "switch", "power")]
                moved = [p for p in live if p not in keep]
                if moved:
                    live = keep
                    readonly = moved + readonly
                    force_fold = True
            if not svc.get("vendor"):       # 私有配置本来就折叠，别把计数算进来
                read_rows_total += len(readonly)
            plan.append((svc, live, readonly, actions))
        fold_readonly = force_fold or read_rows_total >= FOLD_MIN_ROWS

        seen_titles: dict[str, int] = {}
        trailing: list[QWidget] = []
        advanced: list[QWidget] = []
        for svc, live, readonly, actions in plan:
            action_rows = []
            for act in actions:
                params = act.get("params") or []
                if params and all(p["format"] in ("string", "bool") for p in params):
                    action_rows.append(
                        self._action_input_row(svc["siid"], act, params))
                else:
                    action_rows.append(self._action_row(
                        action_label(act),
                        lambda s=svc["siid"], a=act["aiid"]:
                        self._run_action(s, a)))

            # 厂商私有服务（继电器 / 背光 / 联动 / 面板绑定 / 点动延时 …）
            # 一律收进页尾「高级设置」，默认收起。手机米家也从不把这些摆到
            # 明面上——四路开关的页面就该只有四路开关。
            if svc.get("vendor"):
                for prop in list(live) + list(readonly):
                    row = self._prop_row(svc["siid"], prop)
                    if row is not None:
                        advanced.append(row)
                advanced.extend(action_rows)
                continue

            shown = [] if fold_readonly else readonly
            title = service_title(svc)
            if (live or shown or actions) and title:
                n = seen_titles.get(title, 0) + 1
                seen_titles[title] = n
                if n > 1:
                    title = f"{title} {n}"
                self.scroll.body.addWidget(self._section(title))
            card = Card(radius=20, padding=6)
            for prop in list(live) + list(shown):
                row = self._prop_row(svc["siid"], prop)
                if row is not None:
                    card.body.addWidget(row)
            if fold_readonly:
                for prop in readonly:
                    row = self._prop_row(svc["siid"], prop)
                    if row is not None:
                        trailing.append(row)
            for i, w in enumerate(action_rows):
                if i:
                    card.body.addWidget(self._divider())
                card.body.addWidget(w)
            if card.body.count():
                self.scroll.body.addWidget(card)

        # 只读项折叠区：默认收起，点标题展开
        if trailing:
            self.scroll.body.addWidget(self._fold_card(trailing, "更多设置"))
        # 厂商私有配置：同样折叠，但换一个名字，避免和上面的「更多设置」重名
        if advanced:
            self.scroll.body.addWidget(self._fold_card(advanced, "高级设置"))

        self.scroll.body.addStretch(1)      # 卡片按内容高度排布，别把空卡拉满整屏

        # 打开即按需拉取该设备全量可读属性，并在页面存活期间每 4 秒刷新真实值
        bridge = getattr(self.win, "bridge", None)
        if bridge is not None and self.device.props.get("did"):
            bridge.pull_device_full(self.device_id, lambda _out: None)
            if getattr(self, "_poll", None) is None:
                self._poll = QTimer(self)
                self._poll.setInterval(4000)
                self._poll.timeout.connect(
                    lambda: bridge.pull_device_full(self.device_id, lambda _o: None))
                self._poll.start()

    def _section(self, title: str) -> QWidget:
        w = QWidget()
        w.setStyleSheet("background:transparent;")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(4, 8, 4, 2)
        t = QLabel(title)
        t.setFont(bold(15))
        t.setStyleSheet(f"color:{C.TEXT}")
        lay.addWidget(t)
        lay.addStretch()
        return w

    def _divider(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(1)
        w.setStyleSheet(f"background:{C.DIVIDER};")
        return w

    def _action_row(self, text: str, on_click) -> QWidget:
        """动作行：左侧名称 + 右侧箭头，和米家的设置项一样，不用大按钮"""
        row = QWidget()
        row.setStyleSheet("background:transparent;")
        row.setFixedHeight(48)
        row.setCursor(Qt.PointingHandCursor)
        rl = QHBoxLayout(row)
        rl.setContentsMargins(16, 0, 16, 0)
        lab = QLabel(text)
        lab.setFont(bold(13.5))
        lab.setStyleSheet(f"color:{C.TEXT}")
        rl.addWidget(lab)
        rl.addStretch()
        chev = QLabel()
        chev.setPixmap(icons.pixmap("chevron", C.TEXT_3, 15))
        rl.addWidget(chev)
        row.mouseReleaseEvent = lambda _e: on_click()
        return row

    def _fold_card(self, rows: list[QWidget], title: str = "更多设置") -> QWidget:
        """折叠卡：标题行可点，展开才逐条显示"""
        card = Card(radius=20, padding=6)
        head = QWidget()
        head.setStyleSheet("background:transparent;")
        head.setCursor(Qt.PointingHandCursor)
        head.setFixedHeight(48)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(16, 0, 16, 0)
        lab = QLabel(f"{title} · {len(rows)} 项")
        lab.setFont(bold(13.5))
        lab.setStyleSheet(f"color:{C.TEXT}")
        hl.addWidget(lab)
        hl.addStretch()
        chev = QLabel()
        chev.setPixmap(icons.pixmap("chevron", C.TEXT_3, 15))
        hl.addWidget(chev)
        card.body.addWidget(head)

        body = QWidget()
        body.setStyleSheet("background:transparent;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        for i, row in enumerate(rows):
            if i:
                bl.addWidget(self._divider())
            bl.addWidget(row)
        body.setVisible(False)                  # 默认收起
        card.body.addWidget(body)

        def _toggle(_e=None):
            shown = not body.isVisible()
            body.setVisible(shown)
            chev.setPixmap(icons.pixmap("down" if shown else "chevron",
                                        C.TEXT_3, 15))
            lab.setText(f"{title} · {len(rows)} 项")
        head.mouseReleaseEvent = _toggle
        return card

    def _build_hero(self, power_ref):
        """顶部总览：设备图标 + 名称/状态 + 电源键 + 用电数据"""
        d = self.device
        on = False
        if power_ref:
            siid, piid, _prop = power_ref
            self._power_key = f"{siid}.{piid}"
            on = bool(d.props.get(self._power_key))

        card = Card(radius=24, padding=22)
        row = QHBoxLayout()
        row.setSpacing(16)
        icon = QLabel()
        icon.setPixmap(icons.pixmap(d.icon_name, C.ACCENT if on else C.TEXT_3, 46))
        row.addWidget(icon)

        texts = QVBoxLayout()
        texts.setSpacing(3)
        name = QLabel(d.name)
        name.setFont(bold(19))
        name.setStyleSheet(f"color:{C.TEXT}")
        texts.addWidget(name)
        self._status_label = QLabel(d.status_text())
        self._status_label.setFont(font(12.5))
        self._status_label.setStyleSheet(f"color:{C.TEXT_2}")
        texts.addWidget(self._status_label)
        row.addLayout(texts, 1)

        if power_ref:
            from .device_pages import PowerCircle
            btn = PowerCircle(on, size=88, color_=C.ACCENT)
            btn.clicked.connect(lambda: self._toggle_power(self._power_key))
            row.addWidget(btn)
            self._power_btn = btn
        card.body.addLayout(row)

        if self._kpi_refs:
            card.body.addWidget(self._divider())
            strip = QHBoxLayout()
            strip.setSpacing(0)
            for t in [k for k in KPI_TYPES if k in self._kpi_refs]:
                siid, piid, prop = self._kpi_refs[t]
                col = QVBoxLayout()
                col.setSpacing(2)
                val = QLabel(f"{_fmt_kpi(prop, d.props.get(f'{siid}.{piid}'))} "
                             f"{KPI_UNIT[t]}")
                val.setFont(bold(17))
                val.setStyleSheet(f"color:{C.TEXT}")
                val.setAlignment(Qt.AlignCenter)
                cap = QLabel(prop_label(prop))
                cap.setFont(font(11.5))
                cap.setStyleSheet(f"color:{C.TEXT_2}")
                cap.setAlignment(Qt.AlignCenter)
                col.addWidget(val)
                col.addWidget(cap)
                strip.addLayout(col, 1)
                self._kpi_labels[t] = val
            card.body.addLayout(strip)
        self.scroll.body.addWidget(card)

    def _build_media_hero(self, svc):
        """播放控制英雄卡：曲目状态 + 上一曲/播放暂停/下一曲（米家同款布局）"""
        siid = svc["siid"]
        acts = {(a["desc"] or "").strip().lower(): a["aiid"]
                for a in svc["actions"]}
        state_prop = next((p for p in svc["props"]
                           if p["desc"].strip().lower() == "playing state"), None)
        state_key = f"{siid}.{state_prop['piid']}" if state_prop else None
        state_val = self.device.props.get(state_key) if state_key else None
        playing = state_val == 1

        card = Card(radius=24, padding=24)
        v = QVBoxLayout()
        v.setSpacing(10)

        self._media_state = QLabel("正在播放" if playing else "已暂停")
        self._media_state.setFont(bold(17))
        self._media_state.setStyleSheet(f"color:{C.TEXT}")
        self._media_state.setAlignment(Qt.AlignCenter)
        v.addWidget(self._media_state)
        self._media_key = state_key
        if state_key:
            self._controls.append((state_key, self._media_state, "media_state"))

        btns = QHBoxLayout()
        btns.setSpacing(34)
        btns.addStretch()
        from ..widgets.basic import IconButton
        prev = IconButton("skip_prev", size=54, bg="#EFF1F5",
                          icon_size=24, fg=C.TEXT)
        if "previous" in acts:
            prev.clicked.connect(
                lambda: self._run_action(siid, acts["previous"]))
        nxt = IconButton("skip_next", size=54, bg="#EFF1F5",
                         icon_size=24, fg=C.TEXT)
        if "next" in acts:
            nxt.clicked.connect(lambda: self._run_action(siid, acts["next"]))
        center = IconButton("pause" if playing else "play", size=88,
                            bg="#20242B", fg="#FFFFFF", icon_size=38)

        def _toggle():
            cur = self.device.props.get(state_key) if state_key else None
            aiid = acts.get("pause") if cur == 1 else acts.get("play")
            if aiid:
                self._run_action(siid, aiid)
                # 乐观刷新：立即翻转本地状态，下轮轮询校正
                if state_key:
                    self.store.set_prop(
                        self.device_id, state_key,
                        0 if cur == 1 else 1)

        center.clicked.connect(_toggle)
        btns.addWidget(prev)
        btns.addWidget(center)
        btns.addWidget(nxt)
        btns.addStretch()
        v.addLayout(btns)
        card.body.addLayout(v)
        self._media_btn = center
        self.scroll.body.addWidget(card)

    def _action_input_row(self, siid: int, act: dict, params: list) -> QWidget:
        """带输入参数的动作（对小爱说/执行指令）→ 文本框 + 执行按钮"""
        from ..widgets.basic import IconButton
        row = QWidget()
        row.setStyleSheet("background:transparent;")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(16, 8, 16, 8)
        rl.setSpacing(10)

        stack = QVBoxLayout()
        stack.setSpacing(6)
        title = QLabel(action_label(act) or "执行")
        title.setFont(medium(13.5))
        title.setStyleSheet(f"color:{C.TEXT}")
        stack.addWidget(title)

        edits: dict[int, QLineEdit] = {}
        for p in params:
            if p["format"] == "string":
                ed = QLineEdit()
                ed.setPlaceholderText(
                    f"输入{_cn(PROP_CN, p['desc']) or '内容'}…")
                ed.setMinimumWidth(260)
                ed.setStyleSheet(
                    "QLineEdit{background:#F2F4F8;border:none;border-radius:10px;"
                    "padding:9px 12px;font-size:13px;color:#1B1B1F;}")
                edits[p["piid"]] = ed
                stack.addWidget(ed)
        # bool 参数（如静默执行）→ 开关
        switches = {}
        for p in params:
            if p["format"] == "bool":
                sw = MiSwitch(bool(self.device.props.get(
                    f"{siid}.{p['piid']}")))
                switches[p["piid"]] = sw
                lbl = QLabel(_cn(PROP_CN, p["desc"]) or "静默执行")
                lbl.setFont(font(12))
                lbl.setStyleSheet(f"color:{C.TEXT_2}")
                sl = QHBoxLayout()
                sl.addWidget(lbl)
                sl.addStretch()
                sl.addWidget(sw)
                stack.addLayout(sl)
        rl.addLayout(stack, 1)

        send = IconButton("arrow_right", size=44, bg=C.ACCENT, fg="#FFF",
                          icon_size=20)

        def _send(_=False):
            in_list = []
            text_missing = False
            for p in params:
                if p["format"] == "string":
                    val = edits[p["piid"]].text().strip()
                    if not val:
                        text_missing = True
                        continue
                    in_list.append(val)
                elif p["format"] == "bool":
                    in_list.append(bool(switches[p["piid"]].checked))
            if text_missing:
                toast(self, "请输入内容")
                return
            self._run_action(siid, act["aiid"], in_list)

        send.clicked.connect(_send)
        rl.addWidget(send, alignment=Qt.AlignBottom)
        return row

    def _row(self, height: int = 0) -> tuple[QWidget, QHBoxLayout]:
        row = QWidget()
        row.setStyleSheet("background:transparent;")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(16, 11, 16, 11)
        lay.setSpacing(12)
        if height:
            row.setMinimumHeight(height)
        return row, lay

    def _label_widget(self, text: str) -> QLabel:
        t = QLabel(text)
        t.setFont(medium(13.5))
        t.setStyleSheet(f"color:{C.TEXT}")
        return t

    def _value_label(self, text: str) -> QLabel:
        t = QLabel(text)
        t.setFont(medium(13))
        t.setStyleSheet(f"color:{C.TEXT_2}")
        return t

    def _prop_row(self, siid: int, prop: dict) -> QWidget | None:
        label = prop_label(prop)
        if not label:
            return None
        key = f"{siid}.{prop['piid']}"
        fmt = prop["format"]
        value = self.device.props.get(key)
        can_write = "write" in prop["access"]
        if _is_healthy_fault(prop, value):
            return None                 # 没故障就别占一行（米家同样不显示）

        # 布尔 → 开关
        if fmt == "bool":
            row, lay = self._row(46)
            lay.addWidget(self._label_widget(label))
            lay.addStretch()
            if can_write:
                sw = MiSwitch(bool(value))
                sw.toggled.connect(lambda v, k=key: self._set_prop(k, v))
                lay.addWidget(sw)
                self._controls.append((key, sw, "bool"))
            else:
                vlab = self._value_label(_fmt_value(prop, value))
                lay.addWidget(vlab)
                self._controls.append((key, vlab, "text"))
            return row

        # 枚举 → 分段控件（≤4 项）或下拉框
        items = enum_items(prop)
        if items and can_write:
            row, lay = self._row(50)
            lay.addWidget(self._label_widget(label), 1)
            idx = next((i for i, (v, _t) in enumerate(items)
                        if str(v) == str(value)), 0)
            if len(items) <= 4:
                seg = SegmentedControl([t for _v, t in items], index=idx, height=34)
                seg.setFixedWidth(min(320, 86 * len(items)))
                seg.valueChanged.connect(
                    lambda i, k=key, its=items: self._set_prop(k, its[i][0]))
                lay.addWidget(seg)
                self._controls.append((key, (seg, items), "seg"))
            else:
                box = QComboBox()
                box.addItems([t for _v, t in items])
                box.setCurrentIndex(idx)
                box.setFixedWidth(190)
                box.setStyleSheet(
                    "QComboBox{background:#F2F4F8;border:none;border-radius:10px;"
                    "padding:7px 12px;font-size:13px;color:#17191E;}"
                    "QComboBox::drop-down{border:none;width:22px;}"
                    "QComboBox QAbstractItemView{background:#FFFFFF;"
                    "border:1px solid #EDF0F3;selection-background-color:#EAF1FF;"
                    "selection-color:#17191E;outline:none;}")
                box.currentIndexChanged.connect(
                    lambda i, k=key, its=items: self._set_prop(k, its[i][0]))
                lay.addWidget(box)
                self._controls.append((key, (box, items), "combo"))
            return row

        # 有范围的可写数值 → 滑杆（满量程 uint32 是厂商数据块，拖也没意义）
        rng = prop.get("range")
        if (can_write and rng and len(rng) >= 2
                and 0 < float(rng[1]) - float(rng[0]) <= 100000):
            lo, hi = float(rng[0]), float(rng[1])
            cur = lo if value is None else max(lo, min(hi, float(value)))
            row = QWidget()
            row.setStyleSheet("background:transparent;")
            v = QVBoxLayout(row)
            v.setContentsMargins(16, 10, 16, 12)
            v.setSpacing(2)
            head = QHBoxLayout()
            head.addWidget(self._label_widget(label))
            head.addStretch()
            vlab = self._value_label(f"{_fmt_value(prop, value)}{_unit(prop)}")
            head.addWidget(vlab)
            v.addLayout(head)
            slider = GlowSlider(lo, hi, cur, height=36)
            slider.valueCommit.connect(
                lambda v_, k=key, p=prop: self._commit(k, p, v_))
            v.addWidget(slider)
            self._controls.append((key, (slider, vlab, prop), "range"))
            return row

        # 其余（只读）→ 状态行
        row, lay = self._row(44)
        lay.addWidget(self._label_widget(label))
        lay.addStretch()
        vlab = self._value_label(
            _fmt_value(prop, value) + (_unit(prop) if value is not None else ""))
        lay.addWidget(vlab)
        self._controls.append((key, vlab, "text"))
        return row

    # ------------------------------------------------------------ 交互
    def _toggle_power(self, key: str):
        cur = bool(self.device.props.get(key))
        self._set_prop(key, not cur)

    def _set_prop(self, key: str, value):
        self.store.set_prop(self.device_id, key, value)

    def _commit(self, key: str, prop: dict, value: float):
        if not str(prop.get("format", "")).startswith("float"):
            value = int(round(value))
        self._set_prop(key, value)

    def _run_action(self, siid: int, aiid: int, in_list: list | None = None):
        bridge = getattr(self.win, "bridge", None)
        d = self.device
        did = d.props.get("did")
        real_did = did
        if bridge and d.props.get("split_parent"):
            info = bridge._split_of(d)
            if info:
                real_did = info[0]
        if bridge and real_did:
            real_siid = siid
            if d.props.get("split_parent"):
                real_siid = bridge._real_siid(d, siid)

            def work():
                try:
                    bridge.client.call_action(real_did, real_siid, aiid,
                                              list(in_list or []))
                    from ..cloud.mi_cloud import log
                    log(f"action {d.name}[{siid}.{aiid}] ok in={in_list or []}")
                    # 执行后拉一次全量，刷新播放状态/文本内容
                    bridge.pull_device_full(self.device_id, lambda _o: None)
                except Exception as exc:               # noqa: BLE001
                    from ..cloud.mi_cloud import log
                    log(f"action failed: {exc!r}")
            threading.Thread(target=work, daemon=True).start()
        toast(self, "已执行")

    def _toggle_star(self):
        self.store.toggle_favorite(self.device_id)
        d = self.store.device(self.device_id)
        self.nav.right.itemAt(0).widget().set_icon(
            "star" if d.favorite else "star_off",
            C.ORANGE if d.favorite else C.TEXT_2)

    # ------------------------------------------------------------ 状态刷新
    def _on_updated(self, device_id: str):
        try:
            if device_id != self.device_id:
                return
        except RuntimeError:      # 页面已在返回动画里销毁，信号晚到
            return
        self.device = self.store.device(device_id)
        if self.device is None:
            return
        for key, widget, kind in self._controls:
            value = self.device.props.get(key)
            try:
                if kind == "bool":
                    widget.set_checked(bool(value), animate=False, notify=False)
                elif kind == "seg":
                    seg, items = widget
                    i = next((i for i, (v, _t) in enumerate(items)
                              if str(v) == str(value)), None)
                    if i is not None:
                        seg.set_index(i, animate=False, notify=False)
                elif kind == "combo":
                    box, items = widget
                    i = next((i for i, (v, _t) in enumerate(items)
                              if str(v) == str(value)), None)
                    if i is not None:
                        box.blockSignals(True)
                        box.setCurrentIndex(i)
                        box.blockSignals(False)
                elif kind == "range":
                    slider, vlab, prop = widget
                    if value is not None:
                        slider.set_value(float(value), animate=False, notify=False)
                        vlab.setText(f"{_fmt_value(prop, value)}{_unit(prop)}")
                elif kind == "media_state":
                    playing = value == 1
                    widget.setText("正在播放" if playing else "已暂停")
                    if getattr(self, "_media_btn", None) is not None:
                        self._media_btn.set_icon("pause" if playing else "play")
                else:
                    widget.setText(str(value) if value is not None else "--")
            except RuntimeError:
                pass
        # 主开关同步
        if self._power_btn is not None and getattr(self, "_power_key", None):
            self._power_btn.set_on(bool(self.device.props.get(self._power_key)))
        self._refresh_kpis()

    def _refresh_kpis(self):
        """刷新顶部用电数据与状态文案"""
        for t, (siid, piid, prop) in self._kpi_refs.items():
            lab = self._kpi_labels.get(t)
            if lab is not None:
                lab.setText(
                    f"{_fmt_kpi(prop, self.device.props.get(f'{siid}.{piid}'))} "
                    f"{KPI_UNIT[t]}")
        if self._status_label is not None:
            self._status_label.setText(self.device.status_text())
