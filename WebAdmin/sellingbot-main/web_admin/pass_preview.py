"""Public product artwork for listings that use the store's CSS pass design."""
import textwrap
from functools import lru_cache
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

PALETTE = {
    "telegram": "#106599", "surfshark": "#066d72",
    "spotify": "#12563f", "youtube": "#992731", "netflix": "#992731",
    "nordvpn": "#193f89", "capcut": "#52328f", "lovable": "#982052",
    "chatgpt": "#095b46", "canva": "#0b5476",
}


@lru_cache(maxsize=64)
def pass_image(name, group, brand, term):
    # All inputs are public descriptive fields. Never include account prices or stock.
    base = PALETTE.get(brand.casefold(), "#124d42")
    image = Image.new("RGB", (1200, 800), "#f4f5f2")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((62, 60, 1138, 740), 58, fill=base)
    ink = tuple(int(base[i:i+2], 16) for i in (1, 3, 5))
    line = tuple(round(c * .78 + 255 * .22) for c in ink)
    for x in range(25):
        draw.arc((686+x*9, 10+x*12, 1270+x*9, 540+x*7), 104, 235, fill=line, width=3)
    draw.rectangle((0, 741, 1199, 799), fill="#f4f5f2")
    draw.rounded_rectangle((62, 575, 1138, 740), 58, fill="#111b22")
    draw.rectangle((62, 575, 1138, 645), fill="#111b22")
    for x in (62, 1138):
        draw.ellipse((x-24, 551, x+24, 599), fill="#f4f5f2")
    for x in range(112, 1094, 24):
        draw.line((x, 575, x+10, 575), fill="#c2d2cf", width=3)

    def label(x, y, value, size, width, **style):
        font = ImageFont.load_default(size=size)
        while size > 16 and draw.textlength(value, font=font) > width:
            size -= 2
            font = ImageFont.load_default(size=size)
        draw.text((x, y), value, font=font, fill="#ffffff", **style)

    label(132, 126, group.upper().replace("›", "/"), 36, 930)
    # Use a shorter headline when the pass footer already carries the duration.
    if term and name.lower().endswith(" · " + term.lower()):
        name = name[:-len(term)-3]
    lines = textwrap.wrap(name, 22, max_lines=3, placeholder="...")
    for i, title in enumerate(lines):
        label(128, 330 - (len(lines)-1)*53 + i*106, title, 88, 940, stroke_width=1)
    label(132, 631, term or "Digital pass", 45, 660)
    label(132, 498, "STOCK MARKKY    /    DIGITAL PASS", 24, 820)
    for i in range(35):
        x = 828 + 7*i
        draw.line((x, 626, x, 689), fill="#effaf6", width=(i*i % 5)+1)
    output = BytesIO()
    image.save(output, format="WEBP", quality=90)
    return output.getvalue()
