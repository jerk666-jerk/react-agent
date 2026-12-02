"""生成 CSDN 封面：1200x675（16:9）与 1200x750（16:10）两个版本。"""
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

SS = 2
W = 1200
BASE_H = 675  # 内容按 675 高度排版，其他比例上下补边

BG_TOP = (9, 15, 30)
BG_BOT = (17, 26, 46)
WHITE = (248, 250, 252)
SUB = (148, 163, 184)
DIM = (100, 116, 139)
ACCENT = (56, 189, 248)
CARD = (13, 22, 40)
BORDER = (30, 41, 59)

F_TITLE = "C:/Windows/Fonts/msyhbd.ttc"
F_BODY = "C:/Windows/Fonts/msyh.ttc"

LINES = [
    ("Thought:", " 需要计算这个四则运算表达式。", (56, 189, 248)),
    ("Action:", ' {"tool": "calculator", "args": {"expr": "(23*7+15)/2"}}', (52, 211, 153)),
    ("Observation:", " 88.0", (251, 191, 36)),
    ("Thought:", " 计算结果是 88.0，可以直接回答。", (56, 189, 248)),
    ("Final Answer:", " (23*7+15)/2 = 88", (244, 114, 182)),
]


def font(path, size):
    return ImageFont.truetype(path, size * SS)


def gradient(w, h):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        c = tuple(int(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)
    return img


def glow(w, h, cx, cy, r, color):
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse(
        [cx - r, cy - r, cx + r, cy + r], fill=color + (46,))
    return layer.filter(ImageFilter.GaussianBlur(r * 0.55))


def spaced(d, cx, y, text, fnt, fill, gap):
    """字间距 + 水平居中，小字更透气。"""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    x = cx - (sum(widths) + gap * (len(text) - 1)) / 2
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill, anchor="lm")
        x += w + gap


def render(H):
    h = H * SS
    img = gradient(W * SS, h)
    img = Image.alpha_composite(img.convert("RGBA"),
                                glow(W * SS, h, W * SS // 2, 120 * SS, 300 * SS, ACCENT))
    img = Image.alpha_composite(img, glow(W * SS, h, 160 * SS, h - 60 * SS, 260 * SS, (59, 130, 246)))
    d = ImageDraw.Draw(img)

    dy = (H - BASE_H) / 2 * SS
    cx = W * SS // 2

    spaced(d, cx, 78 * SS + dy, "AI AGENT · 从零实现", font(F_BODY, 21), ACCENT, 3 * SS)

    d.text((cx, 168 * SS + dy), "不到 100 行", font=font(F_TITLE, 82), fill=WHITE, anchor="mm")
    d.text((cx, 268 * SS + dy), "手写一个 ReAct Agent", font=font(F_TITLE, 74), fill=WHITE, anchor="mm")
    d.text((cx, 340 * SS + dy), "零框架 · 零依赖 · Python 标准库 · DeepSeek 实测",
           font=font(F_BODY, 24), fill=SUB, anchor="mm")

    # 终端卡片
    x0, y0 = 92 * SS, (388 * SS + dy)
    x1, y1 = (W - 92) * SS, (618 * SS + dy)
    d.rounded_rectangle([x0, y0, x1, y1], radius=14 * SS, fill=CARD, outline=BORDER, width=2 * SS)
    for i, c in enumerate([(239, 68, 68), (245, 158, 11), (34, 197, 94)]):
        d.ellipse([(x0 + (22 + i * 22) * SS), y0 + 16 * SS,
                   (x0 + (30 + i * 22) * SS), y0 + 24 * SS], fill=c)
    d.text((x0 + 110 * SS, y0 + 20 * SS), "terminal — python agent.py",
           font=font(F_BODY, 14), fill=DIM, anchor="lm")
    d.line([x0, y0 + 40 * SS, x1, y0 + 40 * SS], fill=BORDER, width=2 * SS)

    fcode = font(F_BODY, 16)
    ty = y0 + 66 * SS
    for pre, rest, color in LINES:
        tx = x0 + 22 * SS
        d.text((tx, ty), pre, font=fcode, fill=color, anchor="lm")
        tx += d.textlength(pre, font=fcode)
        d.text((tx, ty), rest, font=fcode, fill=(226, 232, 240), anchor="lm")
        ty += 33 * SS

    return img.resize((W, H), Image.LANCZOS)


os.makedirs("assets", exist_ok=True)
render(675).save("assets/cover-16x9.png", optimize=True)
render(750).save("assets/cover-16x10.png", optimize=True)
print("saved assets/cover-16x9.png, assets/cover-16x10.png")
