"""室外天气：Open-Meteo（无需 API Key，国内可直连）。

只做两件事——把城市名换成经纬度，按经纬度取当前气温。
首页右上角那个「🌙 21°」在没设置位置时用的是室内传感器均值，
设置之后才是真正的室外天气。
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

TIMEOUT = 12

_GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
_FORECAST = "https://api.open-meteo.com/v1/forecast"

# WMO weather code → (白天图标, 夜间图标)
_CODES = {
    0: ("☀️", "🌙"), 1: ("🌤", "🌙"),
    2: ("⛅", "☁️"), 3: ("☁️", "☁️"),
    45: ("🌫", "🌫"), 48: ("🌫", "🌫"),
    51: ("🌦", "🌧"), 53: ("🌦", "🌧"), 55: ("🌦", "🌧"),
    56: ("🌧", "🌧"), 57: ("🌧", "🌧"),
    61: ("🌦", "🌧"), 63: ("🌧", "🌧"), 65: ("🌧", "🌧"),
    66: ("🌧", "🌧"), 67: ("🌧", "🌧"),
    71: ("🌨", "🌨"), 73: ("🌨", "🌨"), 75: ("❄️", "❄️"), 77: ("🌨", "🌨"),
    80: ("🌦", "🌧"), 81: ("🌧", "🌧"), 82: ("⛈", "⛈"),
    85: ("🌨", "🌨"), 86: ("❄️", "❄️"),
    95: ("⛈", "⛈"), 96: ("⛈", "⛈"), 99: ("⛈", "⛈"),
}


def _get(url: str) -> dict | None:
    """绕开系统代理（用户机器上 Hiddify 会把请求 RST 掉）"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={"User-Agent": "MiHomeDesktop/1.0"})
    try:
        with opener.open(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:                                   # noqa: BLE001
        return None


def geocode(name: str) -> dict | None:
    """城市名 → {"name","lat","lon"}，取第一个匹配"""
    name = (name or "").strip()
    if not name:
        return None
    q = urllib.parse.urlencode(
        {"name": name, "count": 1, "language": "zh", "format": "json"})
    data = _get(f"{_GEOCODE}?{q}")
    results = (data or {}).get("results") or []
    if not results:
        return None
    hit = results[0]
    label = hit.get("name") or name
    admin = hit.get("admin1") or ""
    if admin and admin != label:
        label = f"{label} · {admin}"
    return {"name": label, "lat": hit["latitude"], "lon": hit["longitude"]}


def current(lat: float, lon: float) -> dict | None:
    """当前室外气温 → {"temp": 21.4, "code": 0, "is_day": True}"""
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,weather_code,is_day",
        "timezone": "auto",
    })
    data = _get(f"{_FORECAST}?{q}")
    cur = (data or {}).get("current") or {}
    if "temperature_2m" not in cur:
        return None
    return {
        "temp": float(cur["temperature_2m"]),
        "code": int(cur.get("weather_code") or 0),
        "is_day": bool(cur.get("is_day", 1)),
    }


def icon_for(code: int, is_day: bool) -> str:
    day, night = _CODES.get(int(code), ("🌡", "🌡"))
    return day if is_day else night


# ---------------------------------------------------------------- 行政区划
_REGIONS: list | None = None


def regions() -> list:
    """省 / 市 / 区 / 街道 四级行政区划（assets/china_regions.json，31 省）。

    结构：[["北京市", [["市辖区", [["东城区", [["东华门街道", []], ...]], ...]], ...]], ...]
    首次调用才读文件（862 KB），之后走模块级缓存。
    """
    global _REGIONS
    if _REGIONS is not None:
        return _REGIONS
    base = (Path(getattr(sys, "_MEIPASS", "")) if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[2])
    try:
        raw = (base / "assets" / "china_regions.json").read_text(encoding="utf-8")
        _REGIONS = json.loads(raw)
    except Exception:                                   # noqa: BLE001
        _REGIONS = []
    return _REGIONS


def city_for_geocode(province: str, city: str) -> str:
    """把行政区名换成 Open-Meteo 认得的城市名。

    直辖市的市级节点叫「市辖区」，拿它去查必然查不到，退回省名（北京/上海/天津/重庆）。
    """
    city = (city or "").replace("市辖区", "").replace("省直辖县级行政区划", "")
    if city.endswith("市"):
        city = city[:-1]
    if city:
        return city
    return (province or "").replace("省", "").replace("市", "").replace("自治区", "")

