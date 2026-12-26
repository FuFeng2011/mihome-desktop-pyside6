"""室外天气自检：地理编码、实时气温、图标、首页切换、设置入口。

跑法：QT_QPA_PLATFORM=offscreen python tools/test_weather.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication   # noqa: E402

app = QApplication([])

from app.core import weather as wx          # noqa: E402
from app.core.store import DATA_FILE        # noqa: E402

ok = 0


def check(name, cond, extra=""):
    global ok
    assert cond, f"{name} 失败 {extra}"
    ok += 1
    print(f"  ✓ {name}")


print("[1] 地理编码")
hit = wx.geocode("北京")
check("geocode 返回经纬度", hit and 39 < hit["lat"] < 41 and 115 < hit["lon"] < 118, hit)
check("geocode 中文标签", hit and "北京" in hit["name"], hit)

print("[2] 空/无效城市")
check("空城市返回 None", wx.geocode("") is None)
check("乱码城市返回 None", wx.geocode("zzzzqqqxxx") is None)

print("[3] 实时气温")
cur = wx.current(hit["lat"], hit["lon"])
check("current 返回温度", cur and isinstance(cur["temp"], float), cur)
check("current 温度合理", cur and -60 < cur["temp"] < 60, cur)
check("current 含天气码", cur and isinstance(cur["code"], int), cur)

print("[4] 图标")
check("晴天白天 ☀️", wx.icon_for(0, True) == "☀️")
check("晴天夜间 🌙", wx.icon_for(0, False) == "🌙")
check("雷暴 ⛈", wx.icon_for(95, True) == "⛈")
check("未知码有兜底", wx.icon_for(999, True) == "🌡")

print("[5] 行政区划")
regions = wx.regions()
check("31 个省级行政区", len(regions) == 31, len(regions))
names = [r[0] for r in regions]
check("含北京市", "北京市" in names)
check("含新疆维吾尔自治区", any("新疆" in n for n in names), names[:5])
bj = next(r for r in regions if r[0] == "北京市")
check("北京 → 市辖区", bj[1][0][0] == "市辖区", bj[1][0][0])
check("市辖区 16 个区", len(bj[1][0][1]) == 16, len(bj[1][0][1]))
chaoyang = next(a for a in bj[1][0][1] if a[0].startswith("朝阳"))
check("朝阳区有街道", len(chaoyang[1]) > 20, len(chaoyang[1]))
check("街道名是中文", all(len(s[0]) >= 2 and not s[0].isascii() for s in chaoyang[1]),
      [s[0] for s in chaoyang[1][:3]])

print("[6] 行政区名 → 可查询的城市名")
check("北京市/市辖区 → 北京", wx.city_for_geocode("北京市", "市辖区") == "北京")
check("浙江省/杭州市 → 杭州", wx.city_for_geocode("浙江省", "杭州市") == "杭州")
check("直辖市缺市名退回省", wx.city_for_geocode("北京市", "") == "北京")
for q in ("北京", "杭州", "深圳"):
    check(f"geocode({q}) 有结果", wx.geocode(q) is not None)

print("[7] store 持久化")
from app.core.store import store as _store_factory   # noqa: E402
store = _store_factory()
store.weather_place = "北京市 市辖区"
store.weather_lat = 39.9075
store.weather_lon = 116.39723
store.save()
import json
raw = json.loads(Path(DATA_FILE).read_text(encoding="utf-8"))
check("weather_place 落盘", raw.get("weather_place") == "北京市 市辖区", raw.get("weather_place"))
check("weather_lat 落盘", abs(raw.get("weather_lat", 0) - 39.9075) < 1e-6)
check("weather_lon 落盘", abs(raw.get("weather_lon", 0) - 116.39723) < 1e-6)

print("[8] 首页：设置位置后走室外分支")
import main                                  # noqa: E402
win = main.MainWindow()
win.resize(1280, 850)
win.show()
for _ in range(20):
    app.processEvents()
    time.sleep(0.01)

hp = win.home_page
# MainWindow 初始化时已发过一次请求，等它落地再手动触发，否则被 _wx_busy 拦下
t0 = time.time()
while time.time() - t0 < 15 and hp._wx_busy:
    app.processEvents()
    time.sleep(0.05)
hp._wx_at = 0.0
hp._update_weather()
t0 = time.time()
while time.time() - t0 < 15 and hp._wx_busy:
    app.processEvents()
    time.sleep(0.05)
for _ in range(30):
    app.processEvents()
    time.sleep(0.02)
text = hp.weather.text()
check("首页显示真实气温", "°" in text and "--" not in text, text)
check("首页图标不是月亮占位", text.split()[0] in ("☀️", "🌙", "🌤", "⛅", "☁️", "🌫", "🌦",
                                                 "🌧", "🌨", "❄️", "⛈", "🌡"), text)

print("[7] 节流")
t0 = time.time()
while time.time() - t0 < 15 and hp._wx_busy:
    app.processEvents()
    time.sleep(0.05)
before = hp._wx_at
hp._update_weather()
check("10 分钟内不重复请求", hp._wx_at == before)

print("[8] 清空后回到室内均值")
store.weather_place = ""
store.save()
hp._update_weather()
check("清空后不再请求", hp._wx_busy is False)

print("[9] 滚筒选择器")
from app.widgets.picker import ITEM_H, WHEEL_H, WheelPicker   # noqa: E402
pick = WheelPicker([("省", ["甲", "乙", "丙", "丁", "戊", "己", "庚"])])
pick.resize(400, WHEEL_H)
pick.show()
app.processEvents()
col = pick.column(0)
check("默认选第一项", col.value() == "甲", col.value())
check("列表有上下留白", col.count() == 9, col.count())
check("首项贴中间", col.verticalScrollBar().value() == 0)
col.select(3)
app.processEvents()
check("选中第 4 项", col.value() == "丁", col.value())
check("滚动位置 = index * ITEM_H", col.verticalScrollBar().value() == 3 * ITEM_H,
      col.verticalScrollBar().value())
col.select(6)
app.processEvents()
check("能滚到末项", col.value() == "庚", col.value())
check("末项也停在中间", col.verticalScrollBar().value() == 6 * ITEM_H,
      col.verticalScrollBar().value())
# 拖动后不吸附到整格，松手要拉回最近一项
col.verticalScrollBar().setValue(3 * ITEM_H + 17)
check("偏移时按最近一项算", col.value() == "丁", col.value())
col._snap()
for _ in range(20):
    app.processEvents()
    time.sleep(0.02)
check("松手吸附回整格", col.verticalScrollBar().value() == 3 * ITEM_H,
      col.verticalScrollBar().value())
pick.close()

print("[10] 天气位置面板是滚轮不是按钮墙")
src = Path(__file__).resolve().parents[1] / "app" / "pages" / "profile.py"
body = src.read_text(encoding="utf-8")
start = body.index("def _weather_place")
end = body.index("def _consumables")
snippet = body[start:end]
check("面板里用 WheelPicker", "WheelPicker(" in snippet)
check("不再用横向按钮条", "HorizontalScroll" not in snippet)
check("四列：省/市/区/街道", snippet.count('("省"') == 1 and '"街道"' in snippet)

print("[11] 天气位置面板：四列一次填满")
import main as _main                       # noqa: E402
from app.widgets.picker import WheelPicker as _WP    # noqa: E402
win2 = _main.MainWindow()
win2.resize(1280, 850)
win2.show()
for _ in range(25):
    app.processEvents()
    time.sleep(0.02)
win2.switch_tab(2)
for _ in range(20):
    app.processEvents()
    time.sleep(0.02)
win2.profile_page._weather_place()
for _ in range(35):
    app.processEvents()
    time.sleep(0.03)
wp = [p for p in win2.findChildren(_WP) if p.isVisible()][-1]
visible = [c for c in wp._cols if c.isVisible()]
check("打开就有四列", len(visible) == 4, [(c.isVisible(), len(c._items)) for c in wp._cols])
check("每列都有内容", all(c._items for c in visible),
      [len(c._items) for c in visible])
check("每列都选了值", all(c.value() for c in visible), [c.value() for c in visible])
# 改省要连带刷新市/区/街道
prov = wp.column(0)
zhe = prov._items.index("浙江省")
prov.select(zhe)
for _ in range(10):
    app.processEvents()
    time.sleep(0.02)
vals = [c.value() for c in wp._cols]
check("换省后市跟着变", vals[1] == "杭州市", vals)
check("换省后区跟着变", vals[2] and vals[2] != "东城区", vals)
check("换省后街道跟着变", vals[3] and vals[3] != "东华门街道", vals)
check("面包屑是四级", win2.profile_page is not None and len([v for v in vals if v]) == 4, vals)
win2.close()

print(f"\n全部 {ok} 项通过")
