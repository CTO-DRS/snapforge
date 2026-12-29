"""Generate SnapForge app icon (PNG + multi-size ICO)."""
from pathlib import Path
from PIL import Image, ImageDraw

SIZE = 512
img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# gradient rounded-square background (violet -> teal)
c1, c2 = (124, 92, 255), (34, 195, 174)
grad = Image.new("RGBA", (SIZE, SIZE))
gd = ImageDraw.Draw(grad)
for y in range(SIZE):
    t = y / SIZE
    gd.line([(0, y), (SIZE, y)], fill=(
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t), 255))
mask = Image.new("L", (SIZE, SIZE), 0)
md = ImageDraw.Draw(mask)
md.rounded_rectangle([32, 32, SIZE - 32, SIZE - 32], radius=110, fill=255)
img.paste(grad, (0, 0), mask)

# camera body
d.rounded_rectangle([112, 176, 400, 368], radius=44, fill=(255, 255, 255, 255))
# camera hump
d.rounded_rectangle([196, 136, 316, 190], radius=30, fill=(255, 255, 255, 255))
# lens outer
d.ellipse([216, 212, 336, 332], fill=(30, 32, 48, 255))
d.ellipse([240, 236, 312, 308], fill=(124, 92, 255, 255))
# lens shine
d.ellipse([252, 246, 276, 270], fill=(230, 230, 255, 255))
# record dot
d.ellipse([396, 120, 440, 164], fill=(255, 92, 122, 255))
# small flash
d.ellipse([128, 148, 160, 180], fill=(255, 255, 255, 200))

out = Path(__file__).resolve().parents[1] / "assets"
out.mkdir(exist_ok=True)
img.save(out / "icon.png")
img.resize((256, 256), Image.LANCZOS).save(
    out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                             (64, 64), (128, 128), (256, 256)])
print("icons written to", out)
