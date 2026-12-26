# -*- coding: utf-8 -*-
"""图标层：全部由 icons_native 手绘，不依赖字体/第三方图标包

历史：以前这里用 qtawesome 渲染 Material Design 图标，第一次 qta.icon()
会加载整套 MDI 字体（约 +44 MB 常驻）。手绘图元补齐 82 个语义名之后
整块去掉，省下这部分内存和打包体积。
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

# 语义名清单（自检/枚举用；真正的绘制在 icons_native._NAME_MAP）
_ICON_MAP: dict[str, str] = {
    # 导航 / 通用
    "home": "首页", "automation": "智能", "user": "用户",
    "back": "返回", "chevron": "箭头", "down": "下箭头",
    "close": "关闭", "more": "更多", "plus": "加", "minus": "减",
    "search": "搜索", "bell": "通知", "star": "收藏", "star_off": "未收藏",
    "edit": "编辑", "check": "勾选", "cog": "设置", "info": "信息",
    "shield": "隐私", "wifi": "网络", "refresh": "刷新", "update": "更新",
    "power": "电源", "timer": "定时", "calendar": "日历", "leaf": "叶子",
    "eye": "查看", "lock": "锁", "lock_dev": "门锁", "wallet": "钱包",
    "cart": "购物", "people": "成员", "room": "房间", "history": "历史",
    "alert": "警告", "logout": "退出", "share": "分享", "delete": "删除",
    "qrcode": "二维码", "chart": "图表", "chart_bar": "柱状图", "map": "地图",
    "arrow_right": "右箭头", "help": "帮助", "sun": "太阳", "moon": "月亮",
    "microphone": "麦克风", "speaker": "音箱", "gift": "礼物",
    "sensor": "传感器", "temp": "温度", "humidity": "湿度",
    "water": "水", "pm25": "PM2.5",
    "light": "灯", "light_on": "灯亮",
    "humidifier": "加湿器", "fan": "风扇", "ac": "空调", "vacuum": "扫地机",
    "purifier": "净化器", "curtain": "窗帘", "plug": "插座",
    "kettle": "水壶", "tv": "电视", "cam": "摄像头",
    "scene_home": "回家", "scene_out": "离家",
    "scene_sleep": "睡眠", "scene_wake": "起床",
    "scene_movie": "观影", "scene_read": "阅读",
    "scene_party": "派对", "scene_bath": "洗浴",
    "check_circle": "已完成",
    "play": "播放", "pause": "暂停",
    "skip_next": "下一首", "skip_prev": "上一首",
    # 天气 / 系统
    "auto_mode": "自动模式", "battery": "电池", "bulb": "灯泡",
    "drop": "水滴", "exit": "退出", "snow": "雪花",
    "sun_heat": "制热", "tray": "托盘", "wind": "风",
    # 设备图标
    "dev_lamp": "台灯", "dev_ceiling": "吸顶灯", "dev_downlight": "筒灯",
    "dev_strip": "灯带", "dev_ac": "空调", "dev_fan": "风扇",
    "dev_purifier": "净化器", "dev_humidifier": "加湿器",
    "dev_vacuum": "扫地机", "dev_speaker": "音箱",
    "dev_speaker_touch": "触屏音箱", "dev_lock": "门锁",
    "dev_presence": "人体传感器", "dev_gateway": "网关", "dev_tv": "电视",
    "dev_monitor": "显示器", "dev_printer": "打印机", "dev_scale": "体重秤",
    "dev_aroma": "香氛机", "dev_switch": "开关", "dev_plug": "插座",
    "dev_charger": "充电器", "dev_door": "门", "dev_window": "窗",
    "dev_thermo": "温湿度计", "dev_mosquito": "电蚊香",
}


def icon(name: str, color: str = "#17191E", size: int = 24) -> QIcon:
    """返回着色 QIcon"""
    return QIcon(pixmap(name, color, size))


@lru_cache(maxsize=256)
def _render(name: str, color: str, size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    from . import icons_native
    rect = QRectF(size * 0.06, size * 0.06, size * 0.88, size * 0.88)
    if not icons_native.paint(p, name, rect, color):
        # 未知名字：画个实心圆点，至少不是空白
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawEllipse(3, 3, size - 6, size - 6)
    p.end()
    return pm


def pixmap(name: str, color="#17191E", size: int = 24) -> QPixmap:
    """语义名 → 着色 QPixmap（按 name/color/size 缓存，图标是纯函数）

    color 可以是字符串或 QColor；QColor 不可哈希，先归一成 "#aarrggbb"
    再进缓存，否则 lru_cache 会抛 TypeError。
    """
    if not isinstance(color, str):
        color = QColor(color).name(QColor.HexArgb)
    return _render(name, color, size)
