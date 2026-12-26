# -*- coding: utf-8 -*-
"""生成应用图标 assets/app.ico 与 assets/app_icon.png。

源图是官方米家 App 图标 assets/mi_home_512.png（小米应用商店 512×512）。
官方原图的圆角很小，缩到 16~64px 会显成直角方块，所以这里把外轮廓补成
手机图标那套大圆角（半径约 22%），白色 M 图形原样保留。

改图标只换这张源图，然后重跑本脚本 + build_exe.bat。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "assets" / "mi_home_512.png"

CANVAS = 512
RADIUS_RATIO = 0.22      # 与 iOS/Android 自适应图标接近的圆角比例


def rounded(img):
    """套一个圆角遮罩（带抗锯齿），返回同样尺寸的 RGBA 图"""
    from PIL import Image, ImageDraw

    mask = Image.new("L", (CANVAS * 4, CANVAS * 4), 0)   # 4 倍超采样再缩，边上不出锯齿
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle(
        [0, 0, CANVAS * 4 - 1, CANVAS * 4 - 1],
        radius=int(CANVAS * 4 * RADIUS_RATIO), fill=255)
    mask = mask.resize((CANVAS, CANVAS), Image.LANCZOS)

    out = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def main():
    from PIL import Image

    if not MASTER.exists():
        raise SystemExit(f"缺少官方源图：{MASTER}")
    img = Image.open(MASTER).convert("RGBA")
    if img.size != (CANVAS, CANVAS):
        img = img.resize((CANVAS, CANVAS), Image.LANCZOS)
    img = rounded(img)

    out_dir = ROOT / "assets"
    png = out_dir / "app_icon.png"
    img.resize((256, 256), Image.LANCZOS).save(png)

    ico = out_dir / "app.ico"
    img.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                         (64, 64), (128, 128), (256, 256)])

    # 窗口图标也用圆角版，和 exe/桌面图标保持一致
    img.save(out_dir / "mi_home_rounded.png")
    print("icon saved:", ico)


if __name__ == "__main__":
    main()
