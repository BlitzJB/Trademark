"""Ways one logo can be turned into a confusingly similar one.

Each change takes (image, rng), an RGB image on a plain light background, and
returns a new RGB image.
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

WHITE = (255, 255, 255)
FONT_DIRS = [Path("/usr/share/fonts/truetype/liberation"), Path("/usr/share/fonts/truetype/crosextra")]
FONTS = ["LiberationSans-Bold.ttf", "LiberationSerif-Bold.ttf", "LiberationSerif-BoldItalic.ttf",
         "LiberationSans-BoldItalic.ttf", "Carlito-Bold.ttf", "Caladea-Bold.ttf", "Caladea-Italic.ttf"]
INKS = [(178, 34, 34), (20, 60, 120), (0, 110, 70), (90, 40, 120), (200, 90, 0), (30, 30, 30),
        (0, 120, 140), (150, 20, 80)]


def load(path):
    with Image.open(path) as image:
        image = image.convert("RGB")
    # Scans and JPEGs often have an almost white ground, which would show as a
    # box once the logo is rotated or framed.
    pixels = np.array(image)
    pixels[pixels.min(axis=2) >= 243] = 255
    return Image.fromarray(pixels)


def ink_box(image, threshold=30):
    """The box around everything that is not background, or None."""
    background = Image.new("RGB", image.size, WHITE)
    difference = ImageChops.difference(image, background).convert("L")
    return difference.point(lambda v: 255 * (v > threshold)).getbbox()


def usable_seed(image):
    """Is this a clear logo on a light background, with room to change it?"""
    box = ink_box(image)
    if not box:
        return False
    width, height = box[2] - box[0], box[3] - box[1]
    if min(width, height) < 110 or max(width, height) > 3 * min(width, height):
        return False
    small = np.asarray(image.resize((64, 64)).convert("L"))
    border = np.concatenate([small[0], small[-1], small[:, 0], small[:, -1]])
    ink = (small < 225).mean()
    return bool((border > 235).mean() > 0.95 and 0.04 < ink < 0.75 and small.std() > 25)


def on_square(image, size=400, margin=0.08):
    """Centre the inked part of a logo on a white square."""
    box = ink_box(image)
    logo = image.crop(box) if box else image
    room = int(size * (1 - 2 * margin))
    logo = ImageOps.contain(logo, (room, room), Image.Resampling.LANCZOS)
    square = Image.new("RGB", (size, size), WHITE)
    square.paste(logo, ((size - logo.width) // 2, (size - logo.height) // 2))
    return square


def _rotate(image, degrees):
    return image.rotate(degrees, Image.Resampling.BICUBIC, expand=True, fillcolor=WHITE)


def small_rotation(image, rng):
    return _rotate(image, rng.choice([-1, 1]) * rng.uniform(8, 25))


def large_rotation(image, rng):
    return _rotate(image, rng.choice([45, 90, 135, 180, 225, 270]))


def mirror(image, rng):
    return ImageOps.mirror(image)


def recolour(image, rng):
    hsv = np.array(image.convert("HSV"))
    if (hsv[..., 1] > 60).mean() < 0.02:  # black and white: give it one colour
        return ImageOps.colorize(image.convert("L"), rng.choice(INKS[:5]), WHITE)
    hsv[..., 0] = hsv[..., 0] + np.uint8(rng.randrange(60, 196))
    return Image.fromarray(hsv, "HSV").convert("RGB")


def one_colour(image, rng):
    colours = [c for c in INKS if max(c) - min(c) > 30]  # not black, which may be what it was
    grey = ImageOps.autocontrast(image.convert("L"))
    return ImageOps.colorize(grey, rng.choice(colours), WHITE)


def one_colour_of(image, other):
    """One logo's artwork in the main ink colour of another logo."""
    pixels = np.asarray(other).reshape(-1, 3)
    ink = pixels[pixels.min(axis=1) < 200]
    colour = tuple(int(c) for c in np.median(ink, axis=0)) if len(ink) else (30, 30, 30)
    return ImageOps.colorize(ImageOps.autocontrast(image.convert("L")), colour, WHITE)


def reversed_out(image, rng):
    """Light artwork on a solid dark ground."""
    return ImageOps.colorize(ImageOps.invert(image.convert("L")), rng.choice(INKS), WHITE)


def outline(image, rng):
    edges = image.convert("L").filter(ImageFilter.GaussianBlur(1)).filter(ImageFilter.FIND_EDGES)
    edges = ImageOps.crop(edges, 2).filter(ImageFilter.MaxFilter(3))
    return ImageOps.invert(ImageOps.autocontrast(edges)).convert("RGB")


def stretch(image, rng):
    factor = rng.choice([rng.uniform(0.55, 0.72), rng.uniform(1.4, 1.8)])
    return image.resize((int(image.width * factor), image.height), Image.Resampling.LANCZOS)


def warp(image, rng):
    """Bend the shapes, as if someone had redrawn the logo by hand."""
    across, down = 5, 5
    width, height = image.size
    reach = 0.045 * min(width, height)
    points = [[(x * width / across + (rng.uniform(-reach, reach) if 0 < x < across else 0),
                y * height / down + (rng.uniform(-reach, reach) if 0 < y < down else 0))
               for x in range(across + 1)] for y in range(down + 1)]
    mesh = []
    for y in range(down):
        for x in range(across):
            target = (x * width // across, y * height // down,
                      (x + 1) * width // across, (y + 1) * height // down)
            a, b, c, d = points[y][x], points[y + 1][x], points[y + 1][x + 1], points[y][x + 1]
            mesh.append((target, (*a, *b, *c, *d)))
    return image.transform(image.size, Image.Transform.MESH, mesh, Image.Resampling.BICUBIC, fillcolor=WHITE)


def crop(image, rng):
    """Keep about two thirds of the logo: one side or corner is missing."""
    box = ink_box(image) or (0, 0, *image.size)
    left, top, right, bottom = box
    dx, dy = int((right - left) * rng.uniform(0.25, 0.35)), int((bottom - top) * rng.uniform(0.25, 0.35))
    side = rng.choice(["left", "right", "top", "bottom"])
    return image.crop({"left": (left + dx, top, right, bottom), "right": (left, top, right - dx, bottom),
                       "top": (left, top + dy, right, bottom), "bottom": (left, top, right, bottom - dy)}[side])


def frame(image, rng):
    """Put the logo inside a badge."""
    size = 400
    colour = rng.choice(INKS)
    badge = Image.new("RGB", (size, size), WHITE)
    draw = ImageDraw.Draw(badge)
    if rng.random() < 0.5:
        draw.ellipse((8, 8, size - 8, size - 8), outline=colour, width=16)
        room = 250
    else:
        draw.rounded_rectangle((8, 8, size - 8, size - 8), 50, outline=colour, width=16)
        room = 310
    box = ink_box(image)
    logo = ImageOps.contain(image.crop(box) if box else image, (room, room))
    badge.paste(logo, ((size - logo.width) // 2, (size - logo.height) // 2))
    return badge


def _font(rng, size):
    name = rng.choice(FONTS)
    for folder in FONT_DIRS:
        if (folder / name).exists():
            return ImageFont.truetype(str(folder / name), size)
    raise FileNotFoundError(f"{name} is not in {', '.join(map(str, FONT_DIRS))}")


def text_image(text, rng, ink=None, width=560):
    """Set a name in type, on one line or broken over several."""
    ink = ink or rng.choice(INKS)
    if len(text) > 14 and " " in text:
        text = text.replace(" ", "\n")
    font = _font(rng, 90)
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    box = probe.multiline_textbbox((0, 0), text, font=font, align="center")
    image = Image.new("RGB", (int(box[2] - box[0]) + 40, int(box[3] - box[1]) + 40), WHITE)
    ImageDraw.Draw(image).multiline_text((20 - box[0], 20 - box[1]), text, fill=ink, font=font, align="center")
    return image if image.width <= width else ImageOps.contain(image, (width, width), Image.Resampling.LANCZOS)


def with_other_name(image, rng, name):
    """The same artwork used above somebody else's name."""
    logo = on_square(image, 300, 0.02)
    label = ImageOps.contain(text_image(name, rng), (380, 90))
    canvas = Image.new("RGB", (400, 400), WHITE)
    canvas.paste(logo, (50, 0))
    canvas.paste(label, ((400 - label.width) // 2, 305))
    return canvas


def poor_scan(image, rng):
    small = image.resize((max(24, image.width // 5), max(24, image.height // 5)), Image.Resampling.BILINEAR)
    grey = np.asarray(small.resize(image.size, Image.Resampling.BICUBIC).convert("L"), dtype=np.int16)
    noise = np.random.default_rng(rng.getrandbits(32)).normal(0, 14, grey.shape)
    return Image.fromarray(np.clip(grey * 0.85 + 25 + noise, 0, 255).astype(np.uint8)).convert("RGB")


def combined(image, rng):
    out = small_rotation(recolour(image, rng), rng)
    return rng.choice([frame, warp, crop])(out, rng)


# category: (change, difficulty from 1, easy, to 3, hard)
LOGO_CHANGES = {
    "logo/small-rotation": (small_rotation, 1),
    "logo/large-rotation": (large_rotation, 2),
    "logo/mirror": (mirror, 2),
    "logo/recolour": (recolour, 1),
    "logo/one-colour": (one_colour, 1),
    "logo/reversed-out": (reversed_out, 2),
    "logo/outline": (outline, 3),
    "logo/stretch": (stretch, 1),
    "logo/warp": (warp, 2),
    "logo/crop": (crop, 2),
    "logo/frame": (frame, 2),
    "logo/other-name": (with_other_name, 3),
    "logo/poor-scan": (poor_scan, 1),
    "logo/combined": (combined, 3),
}
SHAPE_ONLY = {"logo/small-rotation", "logo/large-rotation", "logo/mirror"}


def looks_changed(before, after):
    """False when a change did nothing visible, such as mirroring a circle."""
    a, b = (np.asarray(on_square(i, 64).convert("L").filter(ImageFilter.GaussianBlur(1)), dtype=np.int16)
            for i in (before, after))
    ink = max((a < 225).mean(), 0.02)
    return bool((np.abs(a - b) > 50).mean() / ink > 0.12)


def change_logo(category, image, rng, **options):
    """A changed logo, or None when the change would not be visible."""
    change, _ = LOGO_CHANGES[category]
    out = change(image, rng, **options)
    if category in SHAPE_ONLY and not looks_changed(image, out):
        return None
    return out


def name_logo(text, rng):
    """A logo made only of a name: set in type, on a plain, solid or framed ground."""
    ink = rng.choice(INKS)
    image = text_image(text, rng, ink)
    style = rng.choice(["plain", "reversed", "framed", "tilted"])
    if style == "reversed":
        image = ImageOps.colorize(ImageOps.invert(image.convert("L")), ink, WHITE)
    elif style == "framed":
        framed = Image.new("RGB", (image.width + 60, image.height + 60), WHITE)
        framed.paste(image, (30, 30))
        ImageDraw.Draw(framed).rounded_rectangle((5, 5, framed.width - 6, framed.height - 6), 24, outline=ink, width=7)
        image = framed
    elif style == "tilted":
        image = _rotate(image, rng.uniform(-14, 14))
    return image
