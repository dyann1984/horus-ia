"""Web versions of the official HORUS IA / ANURYX SYSTEMS logo. The artwork is only cropped and scaled, never redrawn.

    python brand/build.py        (needs Pillow; brand/horus-ia-original.webp is the file supplied by ANURYX SYSTEMS)
"""
import os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "web", "public", "brand")
logo = Image.open(os.path.join(HERE, "horus-ia-original.webp")).convert("RGBA")
# the export left near-invisible specks around the artwork: below 5 % opacity they are dropped
logo.putalpha(logo.getchannel("A").point(lambda a: 0 if a < 13 else a))


def cut(name, box, width, **save):
    part = logo.crop(box)
    part = part.crop(part.getbbox())
    part = part.resize((width, round(part.height * width / part.width)), Image.LANCZOS)
    part.save(os.path.join(OUT, name), **save)
    print(name, part.size, os.path.getsize(os.path.join(OUT, name)))
    return part


os.makedirs(OUT, exist_ok=True)
W, H = logo.size
cut("logo.webp", (0, 0, W, H), 900, quality=88, method=6)
cut("emblem.webp", (0, 0, W, 890), 640, quality=88, method=6)
cut("emblem-small.webp", (0, 0, W, 890), 128, quality=90, method=6)
cut("wordmark.webp", (0, 895, W, H), 560, quality=90, method=6)
cut("horus.webp", (0, 895, W, 1080), 480, quality=90, method=6)
cut("anuryx.webp", (0, 1085, W, 1160), 480, quality=90, method=6)

# letterheads of the Word and Excel reports: the same artwork on its obsidian ground, since the silver letters need a dark one
DOCS = os.path.join(os.path.dirname(HERE), "amonra", "brand")
os.makedirs(DOCS, exist_ok=True)
bird, word = (p.crop(p.getbbox()) for p in (logo.crop((0, 0, W, 890)), logo.crop((0, 895, W, H))))
for name, width, height, fill, words in (("banner.png", 1400, 260, 0.80, 0.50), ("cover.png", 2070, 520, 0.86, 0.46)):
    band = Image.new("RGBA", (width, height), (11, 27, 51, 255))
    b = bird.resize((round(bird.width * fill * height / bird.height), round(fill * height)), Image.LANCZOS)
    w = word.resize((round(word.width * words * height / word.height), round(words * height)), Image.LANCZOS)
    gap = round(height * 0.22)
    left = gap if name == "banner.png" else (width - b.width - gap - w.width) // 2
    band.alpha_composite(b, (left, (height - b.height) // 2))
    band.alpha_composite(w, (left + b.width + gap, (height - w.height) // 2))
    if name == "banner.png":
        band = band.crop((0, 0, left + b.width + gap + w.width + gap, height))
    band.convert("RGB").quantize(200, dither=Image.Dither.NONE).save(os.path.join(DOCS, name), optimize=True)
    print(name, band.size, os.path.getsize(os.path.join(DOCS, name)))

# tab and home-screen icons: the emblem centred on the obsidian ground
falcon = logo.crop((225, 60, 1000, 885))
for size, path in ((64, os.path.join(OUT, "..", "..", "app", "icon.png")), (180, os.path.join(OUT, "..", "..", "app", "apple-icon.png"))):
    tile = Image.new("RGBA", (size, size), (4, 6, 11, 255))
    k = 0.94 * size / max(falcon.size)
    f = falcon.resize((round(falcon.width * k), round(falcon.height * k)), Image.LANCZOS)
    tile.alpha_composite(f, ((size - f.width) // 2, (size - f.height) // 2))
    tile.convert("RGB").save(os.path.abspath(path))
