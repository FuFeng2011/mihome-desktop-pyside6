"""监听手机米家 App 的图标请求，落盘到 tools/icon_urls.txt。

用法：
  1. python tools/sniff_icons.py
  2. 手机 Wi-Fi 代理设为 <本机局域网 IP>:8080，浏览器打开 http://mitm.it 装证书
  3. 在手机米家 App 里逐个点开设备页
  4. Ctrl+C 结束，查看 tools/icon_urls.txt
"""
import os
import re
import sys

from mitmproxy import http
from mitmproxy.tools.main import mitmdump

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "icon_urls.txt")

# 图标文件名通常长这样：xxx.png / xxx_icon / device-icon / plugin 里的 assets
HIT = re.compile(
    r"(icon|logo|assets?/.*\.(png|webp|svg|jpg)|\.(png|webp|svg)$)", re.I
)
SEL = re.compile(r"(icon|device|plugin|spec)", re.I)
seen = set()


def response(flow: http.HTTPFlow):
    url = flow.request.pretty_url
    if not HIT.search(url):
        return
    if not SEL.search(url) and not SEL.search(flow.request.path):
        return
    ct = flow.response.headers.get("content-type", "") if flow.response else ""
    if "image" not in ct and not url.lower().endswith((".png", ".webp", ".svg", ".jpg")):
        return
    if url in seen:
        return
    seen.add(url)
    line = f"{len(flow.response.content) if flow.response else 0}\t{ct}\t{url}"
    print("[ICON]", line, flush=True)
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(line + "\n")


if __name__ == "__main__":
    os.makedirs(HERE, exist_ok=True)
    print(f"输出 -> {OUT}")
    print("手机 Wi-Fi 代理设为 <本机局域网 IP>:8080，浏览器访问 http://mitm.it 装证书")
    sys.argv = ["mitmdump", "--listen-port", "8080", "-s", __file__]
    mitmdump()
