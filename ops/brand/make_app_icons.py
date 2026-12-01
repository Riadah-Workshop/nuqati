"""Draws the Nuqati mark for the places that need a picture of it, from one set of measurements.

The mark is geometry: a lime route line that turns twice and ends in two rings. The apps and the dashboard draw it with code (Flutter
`NuqatiMark`, the SVG favicon) so it has no box, no edge and no blur at any size. Two files still have to be pictures because Android
reads them at install time:

  <app>/assets/nuqati_icon_foreground.png   the mark alone on a transparent 1024 px square, inside the adaptive-icon safe zone. Android
                                            puts it on the navy background colour (`adaptive_icon_background`) and cuts it to the shape
                                            the phone uses (circle, rounded square, squircle), so the icon fills its whole shape.
  web/public/favicon.svg                    the same mark as a vector for the browser tab.

The 1024 px opaque iOS icon (`nuqati_icon_ios.png`) is made by ops/ios/make_ios_icon.py from the same measurements.

    python3 ops/brand/make_app_icons.py     # rewrites the foreground PNG of both apps and web/public/favicon.svg

Replace these with a designer's artwork whenever one exists: keep the file names and the tests keep passing.
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
NAVY = "#0B1C30"
LIME = "#A8D941"

# Measurements on a 1024 x 1024 canvas (the same as ops/ios/make_ios_icon.py).
STROKE = 46
RING_OUTER, RING_INNER = 98, 52
RING_CENTRE_RADIUS = (RING_OUTER + RING_INNER) / 2  # 75; drawn as a stroke of width 46, so the hole stays open
TOP_RING = (668.0, 330.0)
BOTTOM_RING = (363.0, 687.0)
LEFT_X, RIGHT_X = 380.0, 640.0                       # where the two horizontals turn
TOP_BAR_START = TOP_RING[0] - RING_OUTER + 20        # inside the ring band, so no butt end shows
BOTTOM_BAR_START = BOTTOM_RING[0] + RING_OUTER - 20
MIDDLE_Y = (TOP_RING[1] + BOTTOM_RING[1]) / 2
TURN_RADIUS = (MIDDLE_Y - TOP_RING[1]) / 2           # centre-line radius of both turns

# The tight box around the mark, used by the Flutter widget.
BOX_LEFT = BOTTOM_RING[0] - RING_OUTER
BOX_TOP = TOP_RING[1] - RING_OUTER
BOX_RIGHT = TOP_RING[0] + RING_OUTER
BOX_BOTTOM = BOTTOM_RING[1] + RING_OUTER

# Android draws an adaptive icon on 108 dp and shows at most a 66 dp circle of it, whatever mask the phone uses. 0.85 keeps the farthest
# point of the mark at about 92 % of that circle.
FOREGROUND_SCALE = 0.85
SAFE_RADIUS = 1024 * 66 / 108 / 2
SUPER = 4


def _mark_mask(transform) -> Image.Image:
    """White where the mark is, black elsewhere, on a SUPER-times canvas. `transform` maps canvas coordinates to pixels."""
    mask = Image.new("L", (1024 * SUPER, 1024 * SUPER), 0)
    draw = ImageDraw.Draw(mask)
    width = round(STROKE * FOREGROUND_SCALE * SUPER)

    def px(x, y):
        return transform(x, y)

    def bar(x1, x2, y):
        draw.line([px(x1, y), px(x2, y)], fill=255, width=width)

    def turn(cx, cy, start, end):
        # PIL draws an arc inwards from the box edge, so the box is the outer edge of the stroke.
        outer = TURN_RADIUS + STROKE / 2
        (left, top), (right, bottom) = px(cx - outer, cy - outer), px(cx + outer, cy + outer)
        draw.arc([left, top, right, bottom], start, end, fill=255, width=width)

    bar(TOP_BAR_START, LEFT_X, TOP_RING[1])
    turn(LEFT_X, (TOP_RING[1] + MIDDLE_Y) / 2, 90, 270)
    bar(LEFT_X, RIGHT_X, MIDDLE_Y)
    turn(RIGHT_X, (MIDDLE_Y + BOTTOM_RING[1]) / 2, -90, 90)
    bar(BOTTOM_BAR_START, RIGHT_X, BOTTOM_RING[1])
    for cx, cy in (TOP_RING, BOTTOM_RING):
        (left, top), (right, bottom) = px(cx - RING_OUTER, cy - RING_OUTER), px(cx + RING_OUTER, cy + RING_OUTER)
        draw.ellipse([left, top, right, bottom], fill=255)
        (left, top), (right, bottom) = px(cx - RING_INNER, cy - RING_INNER), px(cx + RING_INNER, cy + RING_INNER)
        draw.ellipse([left, top, right, bottom], fill=0)
    return mask


def foreground() -> Image.Image:
    """The mark alone, centred, scaled into the adaptive-icon safe zone, on a transparent 1024 px square."""
    cx, cy = (BOX_LEFT + BOX_RIGHT) / 2, (BOX_TOP + BOX_BOTTOM) / 2

    def transform(x, y):
        return ((512 + (x - cx) * FOREGROUND_SCALE) * SUPER, (512 + (y - cy) * FOREGROUND_SCALE) * SUPER)

    mask = _mark_mask(transform).resize((1024, 1024), Image.LANCZOS)
    lime = tuple(int(LIME[i:i + 2], 16) for i in (1, 3, 5))
    image = Image.new("RGBA", (1024, 1024), lime + (0,))
    image.putalpha(mask)
    return image


def favicon_svg() -> str:
    """The mark on the navy tile, as a vector. A strokes-only drawing: the ring holes stay open."""
    top_x, top_y = TOP_RING
    bottom_x, bottom_y = BOTTOM_RING
    r = TURN_RADIUS
    path = (f"M{TOP_BAR_START:g} {top_y:g}H{LEFT_X:g}A{r:g} {r:g} 0 0 0 {LEFT_X:g} {MIDDLE_Y:g}H{RIGHT_X:g}"
            f"A{r:g} {r:g} 0 0 1 {RIGHT_X:g} {bottom_y:g}H{BOTTOM_BAR_START:g}")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">\n'
        f'  <rect width="1024" height="1024" rx="200" fill="{NAVY}"/>\n'
        f'  <g fill="none" stroke="{LIME}" stroke-width="{STROKE}">\n'
        f'    <path d="{path}"/>\n'
        f'    <circle cx="{top_x:g}" cy="{top_y:g}" r="{RING_CENTRE_RADIUS:g}"/>\n'
        f'    <circle cx="{bottom_x:g}" cy="{bottom_y:g}" r="{RING_CENTRE_RADIUS:g}"/>\n'
        "  </g>\n"
        "</svg>\n"
    )


if __name__ == "__main__":
    image = foreground()
    for app in ("driver_app", "manager_app"):
        destination = ROOT / app / "assets" / "nuqati_icon_foreground.png"
        image.save(destination, optimize=True)
        print("wrote", destination.relative_to(ROOT), image.size, image.mode)
    svg = ROOT / "web" / "public" / "favicon.svg"
    svg.write_text(favicon_svg(), encoding="utf-8")
    print("wrote", svg.relative_to(ROOT))
