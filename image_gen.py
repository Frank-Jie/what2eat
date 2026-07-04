# -*- coding: utf-8 -*-
"""本地生成菜品配图（SVG 插画）。

后续接入 LLM 生图 API 后，只需把生成的图片以相同文件名写入
static/images/ 覆盖即可，数据库中的 image_path 不用改。
"""
import os
import hashlib

IMAGES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "images")

# 每个分类一套配色：(背景渐变起, 背景渐变止, 盘子色, 点缀色)
PALETTES = {
    "荤菜": ("#fff3e6", "#ffd9b3", "#fffaf3", "#e07a3f"),
    "素菜": ("#eef9ec", "#cdeec6", "#f8fff5", "#5a9e4b"),
    "汤":   ("#e8f4fb", "#c5e3f5", "#f5fbff", "#3f7fb5"),
}
DEFAULT_PALETTE = ("#f3f0fb", "#ddd4f2", "#faf8ff", "#7a5fb5")

SVG_TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{bg1}"/>
      <stop offset="1" stop-color="{bg2}"/>
    </linearGradient>
    <radialGradient id="plate" cx="0.5" cy="0.42" r="0.65">
      <stop offset="0" stop-color="{plate}"/>
      <stop offset="0.85" stop-color="{plate}"/>
      <stop offset="1" stop-color="{bg2}"/>
    </radialGradient>
  </defs>
  <rect width="800" height="600" fill="url(#bg)"/>
  <circle cx="150" cy="80" r="46" fill="{accent}" opacity="0.10"/>
  <circle cx="690" cy="130" r="70" fill="{accent}" opacity="0.08"/>
  <circle cx="90" cy="480" r="60" fill="{accent}" opacity="0.08"/>
  <circle cx="710" cy="500" r="40" fill="{accent}" opacity="0.10"/>
  <ellipse cx="400" cy="480" rx="250" ry="38" fill="{accent}" opacity="0.12"/>
  <circle cx="400" cy="300" r="195" fill="url(#plate)"/>
  <circle cx="400" cy="300" r="195" fill="none" stroke="{accent}" stroke-opacity="0.25" stroke-width="4"/>
  <circle cx="400" cy="300" r="158" fill="none" stroke="{accent}" stroke-opacity="0.15" stroke-width="2"/>
  <text x="400" y="352" font-size="170" text-anchor="middle">{emoji}</text>
  <text x="400" y="548" font-size="36" text-anchor="middle" font-weight="bold" font-style="italic"
        fill="{accent}" font-family="Georgia,'Microsoft YaHei','PingFang SC',serif">{title}</text>
  <text x="400" y="584" font-size="20" text-anchor="middle" opacity="0.6"
        fill="{accent}" font-family="'Microsoft YaHei','PingFang SC',sans-serif">{subtitle}</text>
</svg>
"""


def image_filename(name: str) -> str:
    """用菜名 hash 生成稳定的文件名，避免中文文件名带来的编码问题。"""
    digest = hashlib.md5(name.encode("utf-8")).hexdigest()[:12]
    return f"dish_{digest}.svg"


def generate_dish_image(name: str, category: str, emoji: str = "🍽️",
                        fancy_name: str = None) -> str:
    """生成一张菜品插画，返回相对 URL 路径（存入数据库用）。
    图片主标题优先用洋气菜名（fancy_name），家常名作为小字副标题。"""
    os.makedirs(IMAGES_DIR, exist_ok=True)
    bg1, bg2, plate, accent = PALETTES.get(category, DEFAULT_PALETTE)
    title = fancy_name or name
    subtitle = name if fancy_name else ""
    svg = SVG_TEMPLATE.format(bg1=bg1, bg2=bg2, plate=plate, accent=accent,
                              emoji=emoji, title=title, subtitle=subtitle)
    filename = image_filename(name)
    with open(os.path.join(IMAGES_DIR, filename), "w", encoding="utf-8") as f:
        f.write(svg)
    return f"/images/{filename}"
