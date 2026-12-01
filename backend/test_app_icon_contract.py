"""The Nuqati logo is built into the apps: the launcher icon has no box or edge, and the logo inside the apps is drawn by code.

Before this, the Android launcher icon was made from a 110 x 95 picture with transparent rounded corners (it looked like a small photo
with an edge, and blurred on large screens) and the sign-in screens showed that picture in a tinted tile. Now:

* Android 8+ builds the icon from a navy colour plus the mark alone on a transparent square, so every phone shape is filled edge to edge.
* Old Androids and iOS use the full-size square.
* Inside the apps the mark is a widget (`NuqatiMark`) that paints the shapes: no picture, no tile, sharp at any size.
* The browser tab uses the same mark as a vector.

All of them come from one set of measurements (ops/brand/make_app_icons.py). These tests keep the files, the configuration and the
hand-written Dart copies of those measurements in agreement. The pictures are also checked on a real render by CI (`flutter build`
generates the icons; driver_app/test/nuqati_mark_test.dart paints the widget and compares it with the iOS icon).
"""
import importlib.util
import math
import re
import struct
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
APPS = ("driver_app", "manager_app")


def _script():
    spec = importlib.util.spec_from_file_location("make_app_icons", ROOT / "ops" / "brand" / "make_app_icons.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _painter(source: str) -> str:
    start = source.index("class NuqatiMarkPainter")
    return source[start:]


def test_foreground_icons_are_the_mark_alone_on_a_transparent_square():
    script = _script()
    first = (ROOT / APPS[0] / "assets" / "nuqati_icon_foreground.png").read_bytes()
    assert first == (ROOT / APPS[1] / "assets" / "nuqati_icon_foreground.png").read_bytes(), "both apps use the same icon"
    assert first[:8] == b"\x89PNG\r\n\x1a\n"
    width, height, depth, color_type = struct.unpack(">IIBB", first[16:26])
    assert (width, height) == (1024, 1024)
    assert color_type == 6, "the foreground needs an alpha channel (6 = RGBA): the navy comes from the icon background colour"
    image = Image.open(ROOT / APPS[0] / "assets" / "nuqati_icon_foreground.png").convert("RGBA")
    alpha = image.getchannel("A")
    for corner in ((0, 0), (1023, 0), (0, 1023), (1023, 1023), (512, 40), (512, 983)):
        assert alpha.getpixel(corner) == 0, f"{corner} must be transparent: nothing may be drawn around the mark"
    # The ring holes stay open (transparent), the bars are solid lime.
    cx, cy = (script.BOX_LEFT + script.BOX_RIGHT) / 2, (script.BOX_TOP + script.BOX_BOTTOM) / 2

    def at(x, y):
        scale = script.FOREGROUND_SCALE
        return round(512 + (x - cx) * scale), round(512 + (y - cy) * scale)

    assert alpha.getpixel(at(*script.TOP_RING)) == 0
    assert alpha.getpixel(at(*script.BOTTOM_RING)) == 0
    solid = at(510, script.MIDDLE_Y)
    assert alpha.getpixel(solid) == 255
    red, green, blue, _ = image.getpixel(solid)
    assert (red, green, blue) == tuple(int(script.LIME[i:i + 2], 16) for i in (1, 3, 5))


def test_the_mark_stays_inside_the_circle_every_android_phone_shows():
    """Android draws an adaptive icon on 108 dp and shows at most a 66 dp circle of it; anything outside is cut off by some launchers."""
    image = Image.open(ROOT / APPS[0] / "assets" / "nuqati_icon_foreground.png").convert("RGBA")
    alpha = image.getchannel("A")
    safe = 1024 * 66 / 108 / 2
    far = 0.0
    for y in range(0, 1024, 2):
        for x in range(0, 1024, 2):
            if alpha.getpixel((x, y)) > 40:
                far = max(far, math.hypot(x - 512, y - 512))
    assert 150 < far < safe, f"farthest opaque pixel is {far:.0f} px from the centre; the safe radius is {safe:.0f} px"


def test_the_foreground_is_the_same_mark_as_the_ios_icon():
    """The icon the owner already had (nuqati_icon_ios.png) is the reference; the foreground is that mark scaled into the safe zone."""
    script = _script()
    reference = Image.open(ROOT / APPS[0] / "assets" / "nuqati_icon_ios.png").convert("RGB")
    foreground = Image.open(ROOT / APPS[0] / "assets" / "nuqati_icon_foreground.png").convert("RGBA")
    flat = Image.new("RGBA", foreground.size, (0x0B, 0x1C, 0x30, 255))
    flat.alpha_composite(foreground)
    flat = flat.convert("RGB")
    s = script.FOREGROUND_SCALE
    cx, cy = (script.BOX_LEFT + script.BOX_RIGHT) / 2, (script.BOX_TOP + script.BOX_BOTTOM) / 2
    scaled = reference.transform(reference.size, Image.AFFINE, (1 / s, 0, cx - 512 / s, 0, 1 / s, cy - 512 / s),
                                 resample=Image.BICUBIC, fillcolor=(0x0B, 0x1C, 0x30))
    wrong = sum(1 for a, b in zip(flat.convert("L").tobytes(), scaled.convert("L").tobytes()) if abs(a - b) > 90)
    assert wrong < 1500, f"{wrong} pixels of the foreground differ from the iOS icon: the two marks no longer match"


def test_the_ios_icon_and_the_background_colour_are_the_same_navy():
    script = _script()
    reference = Image.open(ROOT / APPS[0] / "assets" / "nuqati_icon_ios.png").convert("RGB")
    assert reference.getpixel((5, 5)) == tuple(int(script.NAVY[i:i + 2], 16) for i in (1, 3, 5)), "the full-size icon is edge-to-edge navy"
    assert reference.getpixel((1018, 1018)) == reference.getpixel((5, 5))


def test_launcher_icons_are_built_as_adaptive_icons_in_every_app_and_workflow():
    for app in APPS:
        pubspec = _text(ROOT / app / "pubspec.yaml")
        block = pubspec[pubspec.index("flutter_launcher_icons:"):]
        assert "image_path: assets/nuqati_icon_ios.png" in block, app
        assert 'adaptive_icon_background: "#0B1C30"' in block, app
        assert "adaptive_icon_foreground: assets/nuqati_icon_foreground.png" in block, app
        assert "nuqati_icon.png" not in pubspec, f"{app}: the old small icon is gone; nothing may list it as an asset"
    for name in ("build-android.yml", "build-driver-release.yml"):
        workflow = _text(ROOT / ".github" / "workflows" / name)
        generated = workflow[workflow.index("cat > flutter_launcher_icons_android.yaml"):workflow.index("ICONCONFIG\n", workflow.index("ICONCONFIG"))]
        assert "image_path: assets/nuqati_icon_ios.png" in generated, name
        assert 'adaptive_icon_background: "#0B1C30"' in generated, name
        assert "adaptive_icon_foreground: assets/nuqati_icon_foreground.png" in generated, name
        assert "mipmap-anydpi-v26/ic_launcher.xml" in workflow, f"{name}: the build must prove the adaptive icon was generated"
    for name in ("build-manager-android.yml", "build-manager-release-fixed-version.yml"):
        workflow = _text(ROOT / ".github" / "workflows" / name)
        assert "test -s assets/nuqati_icon_foreground.png" in workflow and "test -s assets/nuqati_icon_ios.png" in workflow, name


def test_nothing_refers_to_the_removed_small_icon_picture():
    assert not (ROOT / "driver_app" / "assets" / "nuqati_icon.png").exists()
    assert not (ROOT / "manager_app" / "assets" / "nuqati_icon.png").exists()
    for path in [*ROOT.glob("*_app/*.dart"), *ROOT.glob("*_app/pubspec.yaml"), *(ROOT / ".github").rglob("*.yml")]:
        text = _text(path)
        assert "assets/nuqati_icon.png" not in text, f"{path.relative_to(ROOT)} still names the removed picture"
        assert "Image.asset('assets/nuqati_icon" not in text, f"{path.relative_to(ROOT)}: the logo is drawn by NuqatiMark, not loaded as a picture"


def test_the_dart_logo_uses_the_same_measurements_as_the_generator():
    script = _script()
    expected = [script.TOP_BAR_START, script.TOP_RING[1], script.LEFT_X, script.MIDDLE_Y, script.RIGHT_X, script.BOTTOM_RING[1],
                script.BOTTOM_BAR_START, script.TOP_RING[0], script.BOTTOM_RING[0], script.TURN_RADIUS, script.RING_CENTRE_RADIUS,
                script.STROKE, script.BOX_LEFT, script.BOX_TOP, script.BOX_RIGHT, script.BOX_BOTTOM]
    painters = []
    for source in (ROOT / "driver_app" / "nuqati_adaptive.dart", ROOT / "manager_app" / "main.dart"):
        code = _painter(_text(source))
        painters.append(code)
        for number in expected:
            assert re.search(rf"(?<![\d.]){re.escape(f'{number:g}')}(?![\d])", code), f"{source.name}: {number:g} is missing from the painter"
    assert painters[0] == painters[1], "the two apps must paint the mark identically"


def test_the_apps_draw_the_logo_with_code_on_their_sign_in_screens():
    driver = _text(ROOT / "driver_app" / "main.dart")
    manager = _text(ROOT / "manager_app" / "main.dart")
    assert "const NuqatiMark(size:88,color:lime)" in driver
    assert manager.count("const NuqatiMark(size:90,color:lime)") == 2
    assert "class NuqatiMark extends StatelessWidget" in _text(ROOT / "driver_app" / "nuqati_adaptive.dart")
    assert "class NuqatiMark extends StatelessWidget" in manager
    # latlong2 exports a class called Path; without `hide Path` the painter's Path() is that one and the manager app does not compile.
    assert "import 'package:latlong2/latlong.dart' hide Path;" in manager


def test_the_browser_tab_uses_the_same_mark_as_a_vector():
    script = _script()
    assert _text(ROOT / "web" / "public" / "favicon.svg") == script.favicon_svg()
    html = _text(ROOT / "web" / "index.html")
    assert '<link rel="icon" type="image/svg+xml" href="/favicon.svg" />' in html
