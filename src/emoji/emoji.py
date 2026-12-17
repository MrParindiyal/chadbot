import os
from PIL import Image, ImageDraw, ImageFont
from src.config import PROJECT_ROOT

dim = 128
colors = {
    "green": (4, 110, 0),
    "yellow": (138, 131, 0),
    "grey": (48, 48, 48),
    "unexplored": (138, 138, 138),
}

os.makedirs(PROJECT_ROOT / "src" / "emoji" / "emoji_output", exist_ok=True)

for color in colors:
    for char_idx in range(26):
        img = Image.new("RGB", (dim, dim), color=colors[color])
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype(
                PROJECT_ROOT / "src" / "font" / "ARLRDBD.TTF", 128
            )
        except IOError:
            print("Falling to default")
            font = ImageFont.load_default(size=140)
        text = chr(65 + char_idx)
        draw.text(
            (dim / 2, dim / 2), text, fill=(255, 255, 255), font=font, anchor="mm"
        )
        img.save(
            PROJECT_ROOT / "src" / "emoji" / "emoji_output" / f"{color}_{text}.png"
        )
