"""生成文章配图：ReAct 循环示意图（自己画，避免引用他人素材）。"""
import os
from PIL import Image, ImageDraw, ImageFont

S = 2  # 2 倍超采样后再缩小，边缘更干净
W, H = 1280, 680
BG = "#ffffff"
INK = "#18181b"
MUTED = "#52525b"
LINE = "#3f3f46"
BLUE, BLUE_BG = "#2563eb", "#eff6ff"
GREEN, GREEN_BG = "#15803d", "#f0fdf4"
GRAY_BG, GRAY_BD = "#fafafa", "#d4d4d8"

FONT = "C:/Windows/Fonts/msyh.ttc"
FONT_BD = "C:/Windows/Fonts/msyhbd.ttc"


def font(size, bold=False):
    return ImageFont.truetype(FONT_BD if bold else FONT, size * S)


img = Image.new("RGB", (W * S, H * S), BG)
d = ImageDraw.Draw(img)


def box(x, y, w, h, title, body, color, bg, border=GRAY_BD):
    d.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S],
                        radius=16 * S, fill=bg, outline=border, width=2 * S)
    cx = (x + w / 2) * S
    d.text((cx, (y + 26) * S), title, font=font(24, True), fill=color, anchor="mm")
    d.multiline_text((cx, (y + h - 34) * S), body, font=font(17), fill=MUTED,
                     anchor="mm", align="center", spacing=6 * S)


def arrow(points, label=None, label_at=None, color=LINE):
    pts = [(px * S, py * S) for px, py in points]
    d.line(pts, fill=color, width=3 * S, joint="curve")
    (x1, y1), (x2, y2) = pts[-2], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    n = (dx * dx + dy * dy) ** 0.5 or 1
    ux, uy = dx / n, dy / n
    px, py = -uy, ux
    L, Wd = 16 * S, 7 * S
    d.polygon([(x2, y2), (x2 - ux * L + px * Wd, y2 - uy * L + py * Wd),
               (x2 - ux * L - px * Wd, y2 - uy * L - py * Wd)], fill=color)
    if label:
        lx, ly = (label_at[0] * S, label_at[1] * S)
        tw = d.textlength(label, font=font(15))
        d.rectangle([lx - tw / 2 - 8 * S, ly - 14 * S, lx + tw / 2 + 8 * S, ly + 14 * S], fill=BG)
        d.text((lx, ly), label, font=font(15), fill=MUTED, anchor="mm")


d.text((60 * S, 44 * S), "ReAct 循环：推理 → 行动 → 观察 → 再推理", font=font(34, True), fill=INK)
d.text((60 * S, 96 * S), "mini-react-agent · 95 行核心代码 · 零第三方依赖", font=font(18), fill=MUTED)

box(480, 150, 320, 84, "用户问题", "例如：(23*7+15)/2 等于多少", BLUE, BLUE_BG, "#bfdbfe")
box(450, 300, 380, 132, "LLM（DeepSeek）", "生成 Thought 与 Action\n不直接回答，先决定用什么工具", BLUE, BLUE_BG, "#bfdbfe")
box(900, 300, 300, 132, "解析并执行", "提取 JSON → 查工具表\n异常也转成观察结果", GREEN, GREEN_BG, "#bbf7d0")
box(900, 500, 300, 96, "Observation", "工具返回值，超长截断", GREEN, GREEN_BG, "#bbf7d0")
box(70, 500, 330, 96, "Final Answer", "模型判断信息足够，直接作答", INK, "#f4f4f5", GRAY_BD)

arrow([(640, 234), (640, 300)])
arrow([(830, 366), (900, 366)], "Action", (865, 340))
arrow([(1050, 432), (1050, 500)])
arrow([(1050, 596), (1050, 630), (640, 630), (640, 432)], "回灌上下文，最多 8 步", (845, 618))
arrow([(450, 366), (235, 366), (235, 500)], "不再调用工具时", (342, 342))

os.makedirs("assets", exist_ok=True)
img.resize((W, H), Image.LANCZOS).save("assets/react-loop.png", optimize=True)
print("saved assets/react-loop.png")
