"""
Christmas animated drawing mode.

Provides nine cozy 64x64 pixel-art holiday scenes (`tree`, `snowflakes`,
`snowman`, `sleigh`, `fireplace`, `wreath`, `gift`, `gingerbread`, `snowglobe`)
plus a `cycle` mode that smoothly crossfades through all of them. Every scene
is a pure function of `(fb, t, snow)`, so preview rendering and tests are
completely deterministic and require no external assets.
"""

# pylint: disable=too-many-locals,too-many-branches,too-many-statements,too-many-arguments,too-many-positional-arguments,invalid-name,global-statement

import math
import random

from PIL import Image, ImageDraw

from backend.modes import TICK_HZ

WIDTH = 64
HEIGHT = 64
TICK_STEP = 6  # 20 FPS on TICK_HZ = 120; smooth and light on a Pi Zero 2 W
TRANSITION_SECONDS = 0.45

# Reusable scratch buffers (zero per-frame allocations)
_scratch_img = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
_scratch_draw = ImageDraw.Draw(_scratch_img)
_fade_black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))

# Deterministic seeded layout data
_rng = random.Random(1225)
_STARS = tuple(
    (
        _rng.randint(1, 62),
        _rng.randint(1, 38),
        _rng.uniform(0.0, math.tau),
        _rng.uniform(1.4, 3.6),
        _rng.choice(((255, 248, 214), (210, 232, 255), (255, 224, 240))),
    )
    for _ in range(24)
)
_SNOW_OVERLAY = tuple(
    (
        _rng.uniform(0.0, 64.0),
        _rng.uniform(0.0, 64.0),
        _rng.uniform(4.5, 11.5),
        _rng.uniform(0.0, math.tau),
        _rng.uniform(0.6, 2.0),
        _rng.choice((0, 0, 0, 1)),  # 0 = 1px mote, 1 = bright flake
    )
    for _ in range(26)
)
_CRYSTALS = tuple(
    (
        _rng.uniform(5.0, 59.0),
        _rng.uniform(0.0, 74.0),
        _rng.uniform(5.5, 12.5),
        _rng.uniform(0.0, math.tau),
        _rng.uniform(1.0, 3.2),
        kind,
        color,
    )
    for kind, color in (
        ("large", (235, 248, 255)),
        ("large", (150, 232, 255)),
        ("large", (230, 210, 255)),
        ("med", (255, 255, 255)),
        ("med", (145, 235, 255)),
        ("med", (255, 205, 230)),
        ("med", (200, 245, 255)),
        ("med", (215, 205, 255)),
        ("small", (240, 250, 255)),
        ("small", (130, 225, 255)),
        ("small", (255, 215, 235)),
        ("small", (195, 250, 230)),
        ("small", (255, 248, 210)),
        ("small", (210, 225, 255)),
    )
)
_GLOBE_SNOW = tuple(
    (
        _rng.uniform(-1.0, 1.0),
        _rng.uniform(0.0, 1.0),
        _rng.uniform(0.22, 0.52),
        _rng.uniform(0.0, math.tau),
        _rng.uniform(0.8, 1.8),
        _rng.choice(((255, 255, 255), (195, 240, 255), (255, 235, 245))),
    )
    for _ in range(22)
)
_WREATH_TUFTS = tuple(
    (
        a * math.tau / 42.0 + _rng.uniform(-0.08, 0.08),
        _rng.uniform(13.2, 18.8),
        _rng.choice(((10, 74, 30), (16, 108, 42), (24, 138, 52), (34, 162, 66))),
        _rng.randint(2, 4),
    )
    for a in range(42)
)
_CONFETTI = tuple(
    (
        _rng.uniform(-22.0, 22.0),  # vx
        _rng.uniform(-34.0, -16.0),  # vy
        _rng.uniform(0.0, 0.25),  # delay
        _rng.choice(
            (
                (255, 70, 95),
                (255, 214, 58),
                (86, 238, 178),
                (108, 215, 255),
                (255, 132, 220),
                (255, 250, 220),
            )
        ),
        _rng.choice((0, 0, 1, 2)),  # 0=dot, 1=2x2, 2=plus sparkle
    )
    for _ in range(22)
)
_BOKEH = tuple(
    (
        _rng.randint(2, 61),
        _rng.randint(2, 61),
        _rng.uniform(0.0, math.tau),
        _rng.uniform(0.8, 2.0),
        _rng.choice(((180, 140, 45), (160, 60, 80), (60, 140, 110), (110, 130, 195))),
    )
    for _ in range(16)
)
_FLAME_SPARKS = tuple(
    (
        _rng.uniform(22.0, 41.0),
        _rng.uniform(0.0, 1.0),
        _rng.uniform(0.55, 1.05),
        _rng.uniform(0.0, math.tau),
    )
    for _ in range(10)
)
_VILLAGE_TREES = (3, 12, 25, 34, 49, 58)

# Precomputed circular clip mask for the snow globe
_GLOBE_CX, _GLOBE_CY, _GLOBE_R = 32, 27, 20
_globe_mask = Image.new("L", (WIDTH, HEIGHT), 0)
ImageDraw.Draw(_globe_mask).ellipse(
    [
        _GLOBE_CX - _GLOBE_R,
        _GLOBE_CY - _GLOBE_R,
        _GLOBE_CX + _GLOBE_R,
        _GLOBE_CY + _GLOBE_R,
    ],
    fill=255,
)

# Module animation state
_anim_time = 0.0
_cycle_time = 0.0


def reset():
    """Reset animation and scene cycle clocks (called on mode entry)."""
    global _anim_time, _cycle_time
    _anim_time = 0.0
    _cycle_time = 0.0


def _scale_color(color, factor):
    f = max(0.0, min(1.0, factor))
    return (int(color[0] * f), int(color[1] * f), int(color[2] * f))


def _blend_color(c1, c2, alpha):
    a = max(0.0, min(1.0, alpha))
    inv = 1.0 - a
    return (
        int(c1[0] * inv + c2[0] * a),
        int(c1[1] * inv + c2[1] * a),
        int(c1[2] * inv + c2[2] * a),
    )


def _px(pixels, x, y, color):
    ix = int(x)
    iy = int(y)
    if 0 <= ix < WIDTH and 0 <= iy < HEIGHT:
        pixels[ix, iy] = color


def _draw_stars(pixels, t, max_y=36, count=18):
    for x, y, phase, freq, color in _STARS[:count]:
        if y <= max_y:
            twinkle = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * freq + phase))
            _px(pixels, x, y, _scale_color(color, twinkle))


def _draw_sparkle(pixels, cx, cy, color, phase=0.0):
    ix, iy = int(cx), int(cy)
    _px(pixels, ix, iy, (255, 255, 255))
    arm = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(phase))
    c = _scale_color(color, arm)
    _px(pixels, ix - 1, iy, c)
    _px(pixels, ix + 1, iy, c)
    _px(pixels, ix, iy - 1, c)
    _px(pixels, ix, iy + 1, c)


def _draw_heart(pixels, cx, cy, color):
    ix, iy = int(cx), int(cy)
    for dx, dy in ((-1, -1), (1, -1), (-1, 0), (0, 0), (1, 0), (0, 1)):
        _px(pixels, ix + dx, iy + dy, color)


def _draw_snow_overlay(pixels, t, density=20, max_y=63):
    for x0, y0, speed, phase, amp, bright in _SNOW_OVERLAY[:density]:
        y = (y0 + t * speed) % (max_y + 2)
        if y > max_y:
            continue
        x = (x0 + math.sin(t * 1.15 + phase) * amp) % WIDTH
        if bright:
            c = (242, 249, 255)
            _px(pixels, x, y, c)
            if math.sin(t * 5.0 + phase) > 0.65:
                dim = (120, 165, 210)
                _px(pixels, x - 1, y, dim)
                _px(pixels, x + 1, y, dim)
                _px(pixels, x, y - 1, dim)
                _px(pixels, x, y + 1, dim)
        else:
            _px(pixels, x, y, (175, 200, 228))


def _draw_gift_box(draw, pixels, x, y, w, h, body_c, shade_c, ribbon_c, bow_c):
    x2 = x + w - 1
    y2 = y + h - 1
    # Box body + right-side shading
    draw.rectangle([x, y + 2, x2, y2], fill=body_c)
    draw.rectangle([x2 - 1, y + 2, x2, y2], fill=shade_c)
    # Lid lip slightly brighter
    draw.rectangle([x, y + 1, x2, y + 2], fill=_blend_color(body_c, (255, 255, 255), 0.16))
    # Cross ribbon
    mid_x = x + w // 2
    draw.line((mid_x, y + 1, mid_x, y2), fill=ribbon_c)
    if w >= 8:
        draw.line((x, y + h // 2 + 1, x2, y + h // 2 + 1), fill=ribbon_c)
    # Cute bow
    _px(pixels, mid_x - 1, y, bow_c)
    _px(pixels, mid_x + 1, y, bow_c)
    _px(pixels, mid_x, y, _blend_color(bow_c, (255, 255, 255), 0.35))


def _draw_mini_pine(draw, pixels, cx, base_y, h=14, light_t=None):
    # Tiny snow-dusted evergreen tree
    draw.rectangle([cx - 1, base_y - 3, cx + 1, base_y], fill=(92, 52, 26))
    step = max(2, (h - 6) // 2)
    for i in range(3):
        top_y = base_y - h + i * step
        bot_y = min(base_y - 2, top_y + max(5, step + 3))
        hw = 2 + i * 2
        draw.polygon([(cx, top_y), (cx - hw, bot_y), (cx + hw, bot_y)], fill=(14, 96, 38))
        draw.line((cx, top_y, cx - hw, bot_y), fill=(26, 138, 56))
        # Frost tips
        _px(pixels, cx - hw, bot_y, (215, 236, 252))
        _px(pixels, cx + hw, bot_y, (190, 218, 244))
    _px(pixels, cx, base_y - h, (235, 246, 255))
    if light_t is not None:
        c1 = (255, 72, 92) if math.sin(light_t * 3.0) > 0 else (255, 224, 90)
        c2 = (110, 235, 255) if math.cos(light_t * 2.5) > 0 else (255, 130, 190)
        _px(pixels, cx - 2, base_y - 5, c1)
        _px(pixels, cx + 1, base_y - 8, c2)


def _draw_crystal(pixels, cx, cy, kind, color, rot_phase):
    ix, iy = round(cx), round(cy)
    bright = _blend_color(color, (255, 255, 255), 0.45)
    soft = _scale_color(color, 0.72)

    if kind == "small":
        _px(pixels, ix, iy, bright)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            _px(pixels, ix + dx, iy + dy, color)
        _px(pixels, ix - 2, iy, soft)
        _px(pixels, ix + 2, iy, soft)
        _px(pixels, ix, iy - 2, soft)
        _px(pixels, ix, iy + 2, soft)
        if rot_phase > 0.3:
            for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                _px(pixels, ix + dx, iy + dy, soft)
        return

    if kind == "med":
        _px(pixels, ix, iy, (255, 255, 255))
        for d in (1, 2, 3):
            c = bright if d < 3 else color
            _px(pixels, ix + d, iy, c)
            _px(pixels, ix - d, iy, c)
            _px(pixels, ix, iy + d, c)
            _px(pixels, ix, iy - d, c)
        for d in (1, 2):
            _px(pixels, ix + d, iy + d, color)
            _px(pixels, ix - d, iy + d, color)
            _px(pixels, ix + d, iy - d, color)
            _px(pixels, ix - d, iy - d, color)
        # Side barbs
        for sx in (-1, 1):
            _px(pixels, ix + sx * 2, iy - 1, soft)
            _px(pixels, ix + sx * 2, iy + 1, soft)
            _px(pixels, ix - 1, iy + sx * 2, soft)
            _px(pixels, ix + 1, iy + sx * 2, soft)
        if rot_phase > 0.0:
            for sx in (-1, 1):
                _px(pixels, ix + sx * 4, iy, soft)
                _px(pixels, ix, iy + sx * 4, soft)
        return

    # Large ornate lacy crystal
    _px(pixels, ix, iy, (255, 255, 255))
    for d in range(1, 6):
        c = (255, 255, 255) if d <= 2 else (bright if d <= 4 else soft)
        _px(pixels, ix + d, iy, c)
        _px(pixels, ix - d, iy, c)
        _px(pixels, ix, iy + d, c)
        _px(pixels, ix, iy - d, c)
    for d in range(1, 4):
        c = bright if d <= 2 else color
        _px(pixels, ix + d, iy + d, c)
        _px(pixels, ix - d, iy + d, c)
        _px(pixels, ix + d, iy - d, c)
        _px(pixels, ix - d, iy - d, c)
    # Diamond center halo + delicate chevron barbs
    for dx, dy in ((-2, -1), (-2, 1), (2, -1), (2, 1), (-1, -2), (1, -2), (-1, 2), (1, 2)):
        _px(pixels, ix + dx, iy + dy, color)
    for s in (-1, 1):
        _px(pixels, ix + s * 4, iy - 1, soft)
        _px(pixels, ix + s * 4, iy + 1, soft)
        _px(pixels, ix - 1, iy + s * 4, soft)
        _px(pixels, ix + 1, iy + s * 4, soft)
        _px(pixels, ix + s * 3, iy + 2, soft)
        _px(pixels, ix + s * 3, iy - 2, soft)
    if rot_phase > 0.15:
        for sx, sy in ((-4, -4), (4, -4), (-4, 4), (4, 4)):
            _px(pixels, ix + sx, iy + sy, soft)


def _draw_candy_cane(pixels, cx, top_y, flip=False, tilt=0.0):
    """Draw a cute hooked striped candy cane with red & cream stripes."""
    direction = -1 if flip else 1
    red = (238, 36, 56)
    cream = (255, 244, 246)
    hi = (255, 130, 148)
    for i in range(28):
        y = top_y + 5 + i
        x = cx + round((i - 14) * tilt * 0.18)
        stripe = ((i // 3) % 2) == 0
        c = red if stripe else cream
        edge = hi if stripe else (235, 210, 218)
        _px(pixels, x - 1, y, edge)
        _px(pixels, x, y, c)
        _px(pixels, x + 1, y, c)
        _px(pixels, x + 2, y, (175, 20, 34) if stripe else (218, 200, 208))

    # Hook arch across the top
    arch_pts = (
        (0, 4),
        (0, 3),
        (0, 2),
        (1, 1),
        (2, 0),
        (3, 0),
        (4, 0),
        (5, 1),
        (6, 2),
        (6, 3),
        (6, 4),
    )
    for idx, (ox, oy) in enumerate(arch_pts):
        px = cx + round((-14) * tilt * 0.18) + ox * direction
        py = top_y + oy
        stripe = ((idx // 2) % 2) == 0
        c = red if stripe else cream
        for dx, dy in ((0, 0), (direction, 0), (0, 1), (direction, 1)):
            _px(pixels, px + dx, py + dy, c)


def _draw_peppermint(pixels, cx, cy, r, t, speed=2.0):
    ix, iy = int(cx), int(cy)
    r2 = r * r
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            d2 = dx * dx + dy * dy
            if d2 <= r2:
                dist = math.sqrt(d2)
                angle = math.atan2(dy, dx) + dist * 0.38 - t * speed
                band = int((angle / math.tau) * 6.0) % 2
                if d2 == r2 or dist > r - 0.8:
                    c = (188, 22, 42) if band == 0 else (228, 224, 232)
                else:
                    c = (242, 40, 62) if band == 0 else (255, 246, 248)
                _px(pixels, ix + dx, iy + dy, c)


def _draw_santa_hat(draw, pixels, cx, brim_y, half_w=5, sway=0.0):
    tip_x = round(cx + half_w + 3 + sway * 1.6)
    tip_y = brim_y - 3 + round(abs(sway) * 0.6)
    draw.polygon(
        [(cx - half_w, brim_y - 1), (cx + half_w, brim_y - 1), (cx + 1, brim_y - 6)],
        fill=(228, 30, 46),
    )
    draw.polygon(
        [(cx - 1, brim_y - 5), (cx + half_w - 1, brim_y - 2), (tip_x, tip_y)],
        fill=(206, 22, 38),
    )
    # Fluffy white brim
    draw.rectangle([cx - half_w - 1, brim_y - 1, cx + half_w + 1, brim_y + 1], fill=(248, 250, 255))
    draw.line((cx - half_w, brim_y + 1, cx + half_w, brim_y + 1), fill=(208, 220, 238))
    # Pom-pom
    draw.ellipse([tip_x - 1, tip_y - 1, tip_x + 1, tip_y + 1], fill=(255, 255, 255))
    _px(pixels, cx - 2, brim_y - 3, (255, 110, 125))


# ---------------------------------------------------------------------------
# Scene 1: Cozy Christmas Tree
# ---------------------------------------------------------------------------


def draw_tree(fb, t, snow=True):
    draw, pixels = fb.draw, fb.pixels
    _draw_stars(pixels, t, max_y=36, count=20)

    # Crescent moon in top left
    draw.ellipse([5, 5, 14, 14], fill=(255, 240, 178))
    draw.ellipse([8, 4, 16, 12], fill=(0, 0, 0))

    # Rolling snowy hill
    draw.ellipse([-12, 50, 76, 80], fill=(160, 194, 228))
    draw.ellipse([-10, 52, 74, 80], fill=(230, 242, 255))
    # Little sparkling glints on snow
    for gx, gy, phase in ((7, 56, 0.2), (21, 59, 1.8), (50, 56, 3.1), (57, 60, 4.5)):
        g = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(t * 2.8 + phase))
        _px(pixels, gx, gy, _blend_color((195, 220, 245), (255, 255, 255), g))

    # Trunk
    draw.rectangle([29, 45, 34, 53], fill=(96, 52, 24))
    draw.rectangle([33, 45, 34, 53], fill=(64, 34, 16))

    # 4 tiered pine boughs (bottom to top)
    tiers = (
        (33, 47, 19),
        (25, 38, 15),
        (18, 30, 11),
        (10, 21, 7),
    )
    for idx, (top_y, bot_y, hw) in enumerate(tiers):
        dark = (10, 82 + idx * 5, 32)
        mid = (20, 136 + idx * 8, 50)
        bright = (50, 198 + idx * 6, 84)
        draw.polygon([(32, top_y), (32 - hw, bot_y), (32 + hw, bot_y)], fill=mid)
        # Shaded right half for cozy depth
        draw.polygon([(32, top_y), (32 + 2, bot_y), (32 + hw, bot_y)], fill=dark)
        # Bright needle highlight along left ridge
        draw.line((32, top_y, 32 - hw + 1, bot_y - 1), fill=bright)
        # Frost snow tufts on bough tips
        for dx in (-hw, -hw + 1, hw - 1, hw):
            _px(pixels, 32 + dx, bot_y, (218, 238, 255))
        _px(pixels, 32 - hw + 3, bot_y, (28, 148, 60))
        _px(pixels, 32 + hw - 3, bot_y, (12, 86, 34))

    # Shimmering garland swags tucked strictly inside each tier
    garlands = (
        (25, 23, 39, 23),
        (21, 31, 43, 31),
        (17, 40, 47, 40),
    )
    for g_idx, (x1, y1, x2, _y2) in enumerate(garlands):
        span = max(1, x2 - x1)
        for i in range(0, span + 1, 2):
            frac = i / span
            gx = x1 + i
            gy = round(y1 + math.sin(frac * math.pi) * (2.6 + g_idx * 0.5))
            pulse = 0.5 + 0.5 * math.sin(t * 4.2 - i * 0.55 + g_idx * 1.7)
            c = _blend_color((175, 118, 18), (255, 236, 130), pulse)
            _px(pixels, gx, gy, c)

    # Glossy twinkling ornaments
    ornaments = (
        (30, 17, (240, 38, 56)),
        (35, 19, (98, 224, 255)),
        (26, 25, (255, 206, 46)),
        (38, 27, (255, 100, 185)),
        (32, 29, (242, 42, 58)),
        (21, 35, (104, 238, 190)),
        (28, 36, (255, 128, 56)),
        (36, 35, (255, 214, 58)),
        (43, 36, (242, 46, 66)),
        (18, 44, (255, 108, 190)),
        (25, 43, (255, 212, 48)),
        (33, 44, (108, 224, 255)),
        (40, 43, (240, 38, 56)),
        (47, 45, (118, 244, 186)),
    )
    for i, (ox, oy, base_c) in enumerate(ornaments):
        glow = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 3.1 + i * 1.3))
        c = _scale_color(base_c, glow)
        _px(pixels, ox, oy, c)
        _px(pixels, ox + 1, oy, c)
        _px(pixels, ox, oy + 1, _scale_color(base_c, glow * 0.72))
        _px(pixels, ox + 1, oy + 1, _scale_color(base_c, glow * 0.55))
        if glow > 0.72:
            _px(pixels, ox, oy, _blend_color(base_c, (255, 255, 255), 0.75))

    # Cute wrapped gifts under the tree
    _draw_gift_box(
        draw, pixels, 14, 49, 9, 8, (226, 34, 52), (148, 16, 30), (255, 218, 64), (255, 232, 92)
    )
    _draw_gift_box(
        draw, pixels, 23, 52, 7, 6, (238, 92, 168), (156, 40, 106), (130, 248, 200), (165, 255, 220)
    )
    _draw_gift_box(
        draw, pixels, 37, 49, 11, 9, (52, 128, 242), (28, 72, 168), (240, 248, 255), (255, 112, 128)
    )

    # Radiant pulsing star topper at (32, 8)
    star_pulse = 0.5 + 0.5 * math.sin(t * 4.0)
    star_core = _blend_color((255, 200, 38), (255, 255, 218), star_pulse)
    ray_c = _scale_color((255, 224, 96), 0.35 + 0.65 * star_pulse)
    # Rays
    for dx, dy in ((0, -4), (0, 4), (-4, 0), (4, 0)):
        _px(pixels, 32 + dx, 8 + dy, ray_c)
    if star_pulse > 0.45:
        diag_c = _scale_color((255, 244, 175), star_pulse)
        for dx, dy in ((-3, -3), (3, -3), (-3, 3), (3, 3)):
            _px(pixels, 32 + dx, 8 + dy, diag_c)
    # 5-point star silhouette
    for dx, dy in (
        (0, -3),
        (0, -2),
        (-1, -1),
        (0, -1),
        (1, -1),
        (-3, 0),
        (-2, 0),
        (-1, 0),
        (0, 0),
        (1, 0),
        (2, 0),
        (3, 0),
        (-1, 1),
        (0, 1),
        (1, 1),
        (-2, 2),
        (2, 2),
    ):
        _px(pixels, 32 + dx, 8 + dy, star_core)
    _px(pixels, 32, 8, (255, 255, 255))

    if snow:
        _draw_snow_overlay(pixels, t, density=22, max_y=59)


# ---------------------------------------------------------------------------
# Scene 2: Aurora & Ornate Crystal Snowflakes
# ---------------------------------------------------------------------------


def draw_snowflakes(fb, t, snow=True):
    draw, pixels = fb.draw, fb.pixels

    # Crisp shimmering aurora curtains across the upper black sky
    for x in range(WIDTH):
        wave1 = 10.0 + math.sin(x * 0.12 + t * 0.9) * 4.0 + math.sin(x * 0.05 - t * 0.5) * 3.0
        wave2 = 16.0 + math.cos(x * 0.10 - t * 0.7) * 4.5
        curtain_gain = 0.55 + 0.45 * math.sin(x * 0.09 + t * 1.1)
        for y in range(2, 32):
            d1 = abs(y - wave1)
            d2 = abs(y - wave2)
            r = g = b = 0
            if d1 < 5.5:
                f = (1.0 - d1 / 5.5) ** 1.8 * curtain_gain * 0.72
                r += int(24 * f)
                g += int(225 * f)
                b += int(148 * f)
            if d2 < 4.5:
                f = (1.0 - d2 / 4.5) ** 1.8 * 0.6
                r += int(145 * f)
                g += int(72 * f)
                b += int(245 * f)
            if r + g + b >= 36:
                pixels[x, y] = (min(255, r), min(255, g), min(255, b))

    _draw_stars(pixels, t, max_y=40, count=24)

    # Crisp falling crystal snowflakes (drawn behind the foreground snowdrift)
    for x0, y0, speed, phase, amp, kind, color in _CRYSTALS:
        y = ((y0 + t * speed) % 74.0) - 6.0
        x = (x0 + math.sin(t * 0.9 + phase) * amp) % 64.0
        rot = math.sin(t * 2.2 + phase)
        _draw_crystal(pixels, x, y, kind, color, rot)

    # Gentle snowdrifts at bottom
    draw.ellipse([-14, 54, 42, 74], fill=(168, 204, 240))
    draw.ellipse([24, 52, 78, 74], fill=(192, 222, 248))
    draw.ellipse([-8, 57, 72, 76], fill=(232, 244, 255))

    if snow:
        _draw_snow_overlay(pixels, t, density=26, max_y=60)


# ---------------------------------------------------------------------------
# Scene 3: Happy Bouncing Snowman
# ---------------------------------------------------------------------------


def draw_snowman(fb, t, snow=True):
    draw, pixels = fb.draw, fb.pixels
    _draw_stars(pixels, t, max_y=32, count=18)

    # Rolling snowy landscape
    draw.ellipse([-16, 44, 56, 76], fill=(156, 188, 226))
    draw.ellipse([18, 42, 82, 76], fill=(176, 208, 242))
    draw.ellipse([-12, 47, 78, 78], fill=(228, 240, 255))

    # Cute tiny frosted pine on the right
    _draw_mini_pine(draw, pixels, 52, 48, h=18, light_t=t)

    # Gentle happy hop/bounce
    hop = -1 if math.sin(t * 2.4) > 0.72 else 0
    cx = 26
    cy_bot = 46 + hop
    cy_mid = 32 + hop
    cy_head = 20 + hop

    # Shadow on snow beneath snowman
    draw.ellipse([cx - 11, 55, cx + 11, 58], fill=(152, 182, 218))

    # Twig arms waving happily
    wave = round(math.sin(t * 3.6) * 4.0)
    wood = (116, 68, 34)
    # Left arm
    lx, ly = cx - 18, cy_mid - 4 - wave
    draw.line((cx - 8, cy_mid, lx, ly), fill=wood, width=2)
    draw.line((lx, ly, lx - 2, ly - 3), fill=wood)
    draw.line((lx, ly, lx - 3, ly + 1), fill=wood)
    # Right arm
    rx, ry = cx + 17, cy_mid - 5 + wave
    draw.line((cx + 8, cy_mid, rx, ry), fill=wood, width=2)
    draw.line((rx, ry, rx + 2, ry - 3), fill=wood)
    draw.line((rx, ry, rx + 3, ry + 1), fill=wood)

    # Three plump shaded snowballs
    for cy, r in ((cy_bot, 11), (cy_mid, 8), (cy_head, 6)):
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(182, 212, 242))
        draw.ellipse([cx - r + 1, cy - r, cx + r, cy + r - 1], fill=(244, 249, 255))

    # Colorful belly buttons
    for by, bc in ((cy_mid - 1, (235, 36, 54)), (cy_mid + 3, (255, 200, 42)), (cy_mid + 7, (38, 178, 76))):
        draw.rectangle([cx, by, cx + 1, by + 1], fill=bc)

    # Striped red & cream scarf around neck
    scarf_y = cy_head + 5
    for x in range(cx - 7, cx + 8):
        sc = (232, 34, 52) if ((x - cx) % 3) != 0 else (255, 242, 224)
        _px(pixels, x, scarf_y, sc)
        _px(pixels, x, scarf_y + 1, _scale_color(sc, 0.82))

    # Fluttering scarf tails blowing right
    for i in range(9):
        fx = cx + 4 + i
        fy = scarf_y + 2 + i // 2 + round(math.sin(t * 4.8 - i * 0.65) * 1.4)
        sc = (232, 34, 52) if (i % 3) != 1 else (255, 242, 224)
        _px(pixels, fx, fy, sc)
        _px(pixels, fx, fy + 1, sc)
    # Little gold fringe tips
    end_y = scarf_y + 6 + round(math.sin(t * 4.8 - 8 * 0.65) * 1.4)
    _px(pixels, cx + 13, end_y, (255, 214, 72))
    _px(pixels, cx + 13, end_y + 2, (255, 214, 72))

    # Rosy pink blush cheeks
    draw.rectangle([cx - 5, cy_head + 1, cx - 4, cy_head + 1], fill=(255, 132, 162))
    draw.rectangle([cx + 4, cy_head + 1, cx + 5, cy_head + 1], fill=(255, 132, 162))

    # Blinking cute eyes with sparkle catchlight
    blinking = (t % 3.6) > 3.38
    if blinking:
        draw.line((cx - 3, cy_head - 1, cx - 2, cy_head - 1), fill=(20, 24, 34))
        draw.line((cx + 2, cy_head - 1, cx + 3, cy_head - 1), fill=(20, 24, 34))
    else:
        draw.rectangle([cx - 3, cy_head - 2, cx - 2, cy_head - 1], fill=(20, 24, 34))
        draw.rectangle([cx + 2, cy_head - 2, cx + 3, cy_head - 1], fill=(20, 24, 34))
        _px(pixels, cx - 3, cy_head - 2, (255, 255, 255))
        _px(pixels, cx + 2, cy_head - 2, (255, 255, 255))

    # Carrot nose pointing right
    draw.line((cx + 1, cy_head, cx + 6, cy_head + 1), fill=(255, 126, 22))
    draw.line((cx + 1, cy_head + 1, cx + 4, cy_head + 1), fill=(232, 92, 14))
    _px(pixels, cx + 1, cy_head, (255, 168, 72))

    # Cheerful dotted smile
    for sx, sy in ((-2, 3), (-1, 4), (0, 4), (1, 4), (2, 3)):
        _px(pixels, cx + sx, cy_head + sy, (24, 24, 34))

    # Cozy top hat with red ribbon and holly (lifted slate so it pops on pure black)
    brim_y = cy_head - 6
    draw.rectangle([cx - 7, brim_y, cx + 7, brim_y + 1], fill=(64, 72, 98))
    draw.rectangle([cx - 5, brim_y - 7, cx + 5, brim_y - 1], fill=(74, 84, 114))
    draw.rectangle([cx - 3, brim_y - 6, cx - 2, brim_y - 2], fill=(118, 130, 168))
    draw.rectangle([cx - 5, brim_y - 2, cx + 5, brim_y - 1], fill=(242, 34, 52))
    # Tiny holly sprig on hat band
    _px(pixels, cx + 2, brim_y - 3, (34, 178, 68))
    _px(pixels, cx + 4, brim_y - 3, (34, 178, 68))
    _px(pixels, cx + 3, brim_y - 2, (255, 58, 72))
    _px(pixels, cx + 3, brim_y - 1, (255, 224, 80))

    if snow:
        _draw_snow_overlay(pixels, t, density=24, max_y=60)


# ---------------------------------------------------------------------------
# Scene 4: Santa's Sleigh & Rudolph Flying Past the Moon
# ---------------------------------------------------------------------------


def _draw_reindeer(draw, pixels, ox, oy, phase, rudolph=False):
    coat = (182, 112, 58)
    shade = (128, 74, 36)
    belly = (224, 174, 122)
    antler = (232, 206, 170)

    # Prancing legs
    stride = round(math.sin(phase) * 2.0)
    draw.line((ox + 1, oy + 4, ox - 1 - stride, oy + 8), fill=shade)
    draw.line((ox + 2, oy + 4, ox + 1 + stride, oy + 8), fill=coat)
    draw.line((ox + 6, oy + 4, ox + 7 + stride, oy + 8), fill=shade)
    draw.line((ox + 7, oy + 4, ox + 9 - stride, oy + 8), fill=coat)

    # Body & fluffy white tail
    draw.rectangle([ox + 1, oy + 2, ox + 7, oy + 5], fill=coat)
    draw.line((ox + 2, oy + 5, ox + 6, oy + 5), fill=belly)
    _px(pixels, ox, oy + 2, (245, 245, 250))

    # Neck & head facing right
    draw.rectangle([ox + 6, oy, ox + 8, oy + 3], fill=coat)
    draw.rectangle([ox + 7, oy - 2, ox + 10, oy], fill=coat)
    _px(pixels, ox + 9, oy - 1, (18, 18, 24))  # eye
    # Gold collar with tiny bell
    _px(pixels, ox + 7, oy + 1, (238, 36, 52))
    _px(pixels, ox + 8, oy + 2, (255, 224, 72))

    # Cute branching antlers
    draw.line((ox + 7, oy - 3, ox + 6, oy - 5), fill=antler)
    _px(pixels, ox + 5, oy - 4, antler)
    draw.line((ox + 8, oy - 3, ox + 9, oy - 5), fill=antler)
    _px(pixels, ox + 10, oy - 5, antler)

    # Glowing Rudolph nose!
    if rudolph:
        glow = 0.6 + 0.4 * (0.5 + 0.5 * math.sin(phase * 1.4))
        halo = _scale_color((255, 42, 62), 0.45 * glow)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            _px(pixels, ox + 11 + dx, oy - 1 + dy, halo)
        _px(pixels, ox + 11, oy - 1, (255, 48, 66))
        if glow > 0.78:
            _px(pixels, ox + 11, oy - 1, (255, 165, 175))
    else:
        _px(pixels, ox + 11, oy - 1, (48, 32, 26))


def draw_sleigh(fb, t, snow=True):
    draw, pixels = fb.draw, fb.pixels
    _draw_stars(pixels, t, max_y=40, count=22)

    # Crisp glowing cream full moon against pitch black sky
    draw.ellipse([39, 6, 57, 24], fill=(252, 242, 198))
    draw.ellipse([43, 10, 46, 13], fill=(224, 208, 162))
    draw.ellipse([50, 16, 53, 19], fill=(228, 212, 166))
    _px(pixels, 51, 10, (232, 216, 170))

    # Distant scrolling hills
    scroll = t * 8.0
    draw.ellipse([-10, 47, 74, 78], fill=(142, 174, 212))
    draw.ellipse([-14, 50, 78, 80], fill=(218, 234, 252))

    # Scrolling frosted trees
    for base_x in _VILLAGE_TREES:
        tx = int((base_x - scroll) % 72) - 4
        _draw_mini_pine(draw, pixels, tx, 51, h=11)

    # Cozy scrolling village cottage with lit window & puffing chimney smoke
    hx = int((56 - scroll * 0.9) % 80) - 12
    hy = 46
    draw.rectangle([hx, hy, hx + 10, hy + 6], fill=(96, 48, 38))
    draw.polygon([(hx - 1, hy), (hx + 5, hy - 5), (hx + 11, hy)], fill=(232, 242, 255))
    draw.rectangle([hx + 8, hy - 5, hx + 9, hy - 2], fill=(120, 58, 42))
    # Warm glowing window
    win_flicker = 0.78 + 0.22 * math.sin(t * 5.0)
    wc = _scale_color((255, 206, 78), win_flicker)
    draw.rectangle([hx + 2, hy + 2, hx + 4, hy + 4], fill=wc)
    draw.rectangle([hx + 6, hy + 2, hx + 8, hy + 4], fill=wc)
    # Chimney smoke puffs drifting left
    for p in range(3):
        age = (t * 0.9 + p * 0.33) % 1.0
        sx = hx + 8 - age * 7.0
        sy = hy - 6 - age * 8.0
        sc = _blend_color((185, 205, 232), (0, 0, 0), age)
        _px(pixels, sx, sy, sc)

    # Sleigh + reindeer hovering gracefully with gentle swoop
    sx = round(6 + math.sin(t * 0.9) * 3.0)
    sy = round(25 + math.sin(t * 2.0) * 2.5)

    # Magical stardust trail behind the sleigh
    for i in range(16):
        tx = sx - 1 - i
        if 0 <= tx < WIDTH:
            ty = sy + 6 + math.sin(t * 5.0 - i * 0.55) * 2.2
            fade = (1.0 - i / 16.0)
            tc = (
                (255, 224, 96)
                if i % 3 == 0
                else ((125, 232, 255) if i % 3 == 1 else (255, 140, 215))
            )
            _px(pixels, tx, ty, _scale_color(tc, fade))
            if i % 4 == 0 and fade > 0.35:
                _px(pixels, tx, ty - 2, _scale_color((255, 248, 195), fade * 0.7))

    # Toy sack overflowing with bright gifts
    draw.ellipse([sx + 1, sy - 1, sx + 9, sy + 6], fill=(156, 102, 54))
    _px(pixels, sx + 3, sy - 1, (72, 226, 128))
    _px(pixels, sx + 4, sy - 2, (255, 214, 62))
    _px(pixels, sx + 6, sy - 1, (108, 215, 255))

    # Santa!
    # Red body
    draw.rectangle([sx + 9, sy + 1, sx + 14, sy + 5], fill=(232, 32, 48))
    draw.line((sx + 9, sy + 5, sx + 14, sy + 5), fill=(248, 248, 255))
    # Head, rosy cheek & beard
    draw.rectangle([sx + 10, sy - 2, sx + 13, sy], fill=(255, 206, 174))
    draw.line((sx + 10, sy + 1, sx + 13, sy + 1), fill=(250, 250, 255))
    _px(pixels, sx + 12, sy - 1, (20, 20, 28))
    # Santa hat with pom-pom fluttering behind
    draw.line((sx + 9, sy - 3, sx + 13, sy - 3), fill=(255, 255, 255))
    draw.polygon([(sx + 9, sy - 3), (sx + 13, sy - 3), (sx + 10, sy - 6)], fill=(232, 32, 48))
    pom_y = sy - 5 + (1 if math.sin(t * 7.0) > 0 else 0)
    _px(pixels, sx + 7, pom_y, (255, 255, 255))
    _px(pixels, sx + 8, sy - 5, (226, 30, 46))
    # Waving arm holding reins
    arm_y = sy + (0 if math.sin(t * 5.0) > 0 else 1)
    _px(pixels, sx + 15, arm_y, (232, 32, 48))
    _px(pixels, sx + 16, arm_y, (255, 245, 235))

    # Ornate red & gold sleigh body
    draw.rectangle([sx + 2, sy + 4, sx + 15, sy + 7], fill=(208, 22, 38))
    draw.line((sx + 1, sy + 3, sx + 16, sy + 3), fill=(255, 212, 64))
    draw.line((sx + 15, sy + 4, sx + 17, sy + 2), fill=(255, 212, 64))
    # Gold curved runners
    draw.line((sx + 1, sy + 9, sx + 17, sy + 9), fill=(255, 208, 54))
    draw.line((sx + 17, sy + 9, sx + 19, sy + 7), fill=(255, 228, 108))
    _px(pixels, sx + 4, sy + 8, (208, 152, 28))
    _px(pixels, sx + 13, sy + 8, (208, 152, 28))

    # Golden glowing harness reins
    r1x, r1y = sx + 22, sy + 1 + round(math.sin(t * 6.0) * 1.2)
    r2x, r2y = sx + 37, sy + round(math.sin(t * 6.0 + 1.4) * 1.4)
    draw.line((sx + 16, sy + 4, r1x + 7, r1y + 1), fill=(224, 186, 86))
    draw.line((r1x + 7, r1y + 1, r2x + 7, r2y + 1), fill=(224, 186, 86))

    # Two cute prancing reindeer (front one is Rudolph!)
    _draw_reindeer(draw, pixels, r1x, r1y, t * 8.0, rudolph=False)
    _draw_reindeer(draw, pixels, r2x, r2y, t * 8.0 + 1.4, rudolph=True)

    if snow:
        _draw_snow_overlay(pixels, t, density=16, max_y=59)


# ---------------------------------------------------------------------------
# Scene 5: Cozy Brick Fireplace & Hanging Stockings
# ---------------------------------------------------------------------------


def _draw_stocking(draw, pixels, x, y, body_c, toe_c, sway):
    dx = round(sway)
    # Fluffy white cuff
    draw.rectangle([x - 1, y, x + 4, y + 1], fill=(248, 250, 255))
    # Leg (slightly swayed)
    draw.rectangle([x + dx, y + 2, x + 3 + dx, y + 6], fill=body_c)
    # Foot turning right
    draw.rectangle([x + dx, y + 5, x + 6 + dx, y + 7], fill=body_c)
    # Accent heel & toe
    draw.rectangle([x + dx, y + 6, x + 1 + dx, y + 7], fill=toe_c)
    draw.rectangle([x + 5 + dx, y + 5, x + 6 + dx, y + 7], fill=toe_c)


def draw_fireplace(fb, t, snow=True):
    draw, pixels = fb.draw, fb.pixels
    flicker = 0.85 + 0.15 * (math.sin(t * 9.5) * 0.6 + math.cos(t * 14.2) * 0.4)

    # Pure black wall keeps the hearth and fairy lights razor-sharp on LED panels.
    # Warm wood floor planks below
    floor_base = (int(72 * flicker), int(38 * flicker), int(20 * flicker))
    draw.rectangle([0, 54, 63, 63], fill=floor_base)
    for py in (57, 60):
        draw.line((0, py, 63, py), fill=(24, 12, 6))

    # Striped cozy rug glowing in front of the fire
    draw.rectangle([15, 56, 48, 62], fill=(int(156 * flicker), int(26 * flicker), int(36 * flicker)))
    for rx in (19, 25, 32, 38, 44):
        draw.line((rx, 56, rx, 62), fill=(int(218 * flicker), int(168 * flicker), int(58 * flicker)))
    draw.line((15, 56, 48, 56), fill=(int(238 * flicker), int(222 * flicker), int(196 * flicker)))
    draw.line((15, 62, 48, 62), fill=(int(238 * flicker), int(222 * flicker), int(196 * flicker)))

    # Hanging fairy-light garland above the mantel
    for x in range(3, 61, 2):
        gy = round(1 + math.sin((x / 60.0) * math.pi * 2.0) * 1.1)
        _px(pixels, x, gy, (16, 86, 36))
    for i, lx in enumerate(range(6, 59, 6)):
        ly = round(2 + math.sin((lx / 60.0) * math.pi * 2.0) * 1.1)
        palette = ((255, 212, 68), (242, 48, 68), (92, 232, 162), (108, 212, 255))
        pulse = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 3.8 + i * 1.2))
        _px(pixels, lx, ly, _scale_color(palette[i % len(palette)], pulse))

    # Brick fireplace surround
    brick_a = (146, 48, 30)
    brick_b = (172, 64, 36)
    brick_c = (118, 36, 22)
    mortar = (16, 8, 6)
    draw.rectangle([9, 15, 54, 54], fill=mortar)
    for row_idx, y in enumerate(range(16, 54, 3)):
        offset = 3 if (row_idx % 2) else 0
        for bx in range(9 + offset, 54, 6):
            color = (brick_a, brick_b, brick_c)[(bx + row_idx) % 3]
            x2 = min(54, bx + 4)
            draw.rectangle([bx, y, x2, min(53, y + 1)], fill=color)

    # Wooden mantelpiece with bevel
    draw.rectangle([6, 12, 57, 15], fill=(104, 56, 26))
    draw.line((6, 12, 57, 12), fill=(154, 90, 44))
    draw.line((6, 15, 57, 15), fill=(62, 30, 14))

    # Steaming cocoa mug on left side of mantel
    draw.rectangle([10, 8, 14, 11], fill=(238, 46, 62))
    _px(pixels, 15, 9, (238, 46, 62))
    _px(pixels, 15, 10, (238, 46, 62))
    draw.line((10, 8, 14, 8), fill=(250, 245, 238))
    for s in range(2):
        sy = 6 - int((t * 2.5 + s * 1.4) % 3.5)
        sx = 11 + s * 2 + round(math.sin(t * 4.0 + s) * 0.6)
        _px(pixels, sx, sy, (212, 200, 198))

    # Tiny golden candle on right side of mantel
    draw.rectangle([49, 8, 51, 11], fill=(246, 232, 200))
    draw.rectangle([48, 11, 52, 11], fill=(244, 198, 58))
    fl_x = 50 + (1 if math.sin(t * 8.0) > 0.5 else 0)
    _px(pixels, 50, 7, (255, 178, 36))
    _px(pixels, fl_x, 6, (255, 246, 156))

    # Little wreath centered above mantel
    draw.ellipse([28, 3, 36, 11], outline=(24, 142, 56), width=2)
    _px(pixels, 32, 3, (236, 34, 52))
    _px(pixels, 29, 7, (242, 36, 56))
    _px(pixels, 35, 7, (242, 36, 56))

    # Three cute dangling stockings swaying gently
    sw = math.sin(t * 1.8) * 0.8
    _draw_stocking(draw, pixels, 15, 15, (232, 34, 52), (255, 212, 68), sw)
    _draw_stocking(draw, pixels, 29, 15, (32, 166, 76), (235, 42, 60), -sw)
    _draw_stocking(draw, pixels, 43, 15, (242, 92, 158), (255, 242, 195), sw * 0.9)

    # Pure black firebox opening for maximum flame contrast
    draw.rectangle([17, 28, 46, 53], fill=(0, 0, 0))
    # Subtle inner brick glow lining the arch
    glow_edge = (int(96 * flicker), int(38 * flicker), int(18 * flicker))
    draw.line((17, 28, 46, 28), fill=glow_edge)
    draw.line((17, 28, 17, 53), fill=glow_edge)
    draw.line((46, 28, 46, 53), fill=glow_edge)

    # Hearth stone ledge
    draw.rectangle([7, 53, 56, 55], fill=(96, 86, 84))
    draw.line((7, 53, 56, 53), fill=(int(164 * flicker), int(134 * flicker), int(112 * flicker)))

    # Stacked dark logs with glowing embers
    draw.rectangle([20, 48, 43, 52], fill=(58, 30, 14))
    draw.line((22, 47, 41, 47), fill=(86, 46, 20))
    for ex in range(21, 43, 3):
        ep = 0.5 + 0.5 * math.sin(t * 6.0 + ex)
        _px(pixels, ex, 51, _blend_color((195, 48, 14), (255, 196, 48), ep))
        _px(pixels, ex + 1, 52, (140, 26, 10))

    # Multi-layered roaring animated flames!
    for x in range(20, 44):
        dx = abs(x - 31.5) / 12.0
        envelope = max(0.0, 1.0 - dx * dx)
        if envelope <= 0.0:
            continue
        wave = (
            math.sin(x * 0.55 + t * 9.5) * 2.4
            + math.cos(x * 0.9 - t * 13.0) * 1.6
            + math.sin(t * 7.2 + x * 0.25) * 1.2
        )
        max_h = envelope * 15.5 + wave * envelope
        tip_y = round(48 - max(1.0, max_h))
        for y in range(max(29, tip_y), 49):
            frac = (48 - y) / max(1.0, 48 - tip_y)
            if frac > 0.72:
                c = (205, 36, 14)
            elif frac > 0.45:
                c = (248, 108, 18)
            elif frac > 0.22:
                c = (255, 192, 42)
            else:
                c = (255, 246, 178)
            _px(pixels, x, y, c)

    # Rising glowing sparks/embers inside firebox
    for x0, phase, speed, sway_p in _FLAME_SPARKS:
        life = (t * speed + phase) % 1.0
        sx = x0 + math.sin(t * 5.0 + sway_p) * 1.8
        sy = 46 - life * 17.0
        if sy > 28:
            fade = 1.0 - life
            sc = _blend_color((255, 226, 92), (210, 48, 14), life)
            _px(pixels, sx, sy, _scale_color(sc, fade))

    # Optional tiny cozy winter dust glint when snow toggle is on
    if snow:
        _px(pixels, 3, 18 + int(math.sin(t) * 2), _scale_color((255, 210, 120), 0.35 + 0.35 * math.sin(t * 3)))
        _px(pixels, 60, 22 + int(math.cos(t) * 2), _scale_color((255, 210, 120), 0.35 + 0.35 * math.cos(t * 2.7)))


# ---------------------------------------------------------------------------
# Scene 6: Festive Evergreen Wreath & Swinging Golden Bells
# ---------------------------------------------------------------------------


def draw_wreath(fb, t, snow=True):
    draw, pixels = fb.draw, fb.pixels

    # Warm floating bokeh sparkles in background corners
    for bx, by, phase, freq, color in _BOKEH:
        g = 0.25 + 0.6 * (0.5 + 0.5 * math.sin(t * freq + phase))
        if g > 0.4:
            _px(pixels, bx, by, _scale_color(color, g))

    cx, cy = 32, 33
    # Base evergreen ring
    draw.ellipse([cx - 20, cy - 20, cx + 20, cy + 20], fill=(14, 88, 36))
    draw.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=(0, 0, 0))

    # Textured layered leaf tufts
    for angle, radius, color, sz in _WREATH_TUFTS:
        tx = round(cx + math.cos(angle) * radius)
        ty = round(cy + math.sin(angle) * radius)
        draw.ellipse([tx - sz, ty - sz, tx + sz, ty + sz], fill=color)
    # Re-carve clean inner hole
    draw.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=(0, 0, 0))

    # Glossy red holly berry triads around the wreath
    for i in range(8):
        angle = i * math.tau / 8.0 + 0.39
        bx = cx + math.cos(angle) * 16.0
        by = cy + math.sin(angle) * 16.0
        for dx, dy in ((0, -1), (-1, 1), (1, 1)):
            _px(pixels, bx + dx, by + dy, (238, 30, 48))
        _px(pixels, bx, by - 1, (255, 130, 145))

    # Chasing fairy lights nestled around the wreath
    light_colors = ((255, 224, 72), (108, 232, 255), (255, 108, 178), (110, 248, 182))
    for i in range(12):
        angle = i * math.tau / 12.0
        lx = round(cx + math.cos(angle) * 15.8)
        ly = round(cy + math.sin(angle) * 15.8)
        wave = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(t * 4.5 - i * 0.7))
        lc = _scale_color(light_colors[i % 4], wave)
        _px(pixels, lx, ly, lc)
        _px(pixels, lx + 1, ly, _scale_color(lc, 0.7))
        if wave > 0.72:
            _px(pixels, lx, ly, _blend_color(light_colors[i % 4], (255, 255, 255), 0.78))
            _px(pixels, lx, ly - 1, _scale_color(lc, 0.55))

    # Pair of swinging golden sleigh bells inside the center!
    swing = math.sin(t * 3.0) * 2.2
    for side in (-1, 1):
        bx = round(cx + side * 4 + swing * 0.8)
        by = 32
        # Ribbon hanging from top bow down to bell
        draw.line((cx + side * 2, 18, bx, by - 3), fill=(212, 28, 46))
        # Bell body
        draw.polygon([(bx, by - 4), (bx - 4, by + 3), (bx + 4, by + 3)], fill=(238, 182, 32))
        draw.ellipse([bx - 4, by + 1, bx + 4, by + 4], fill=(255, 206, 56))
        draw.line((bx - 2, by - 1, bx - 3, by + 2), fill=(255, 246, 172))
        draw.line((bx + 2, by - 1, bx + 3, by + 2), fill=(176, 118, 16))
        # Clapper
        clap_x = bx + round(swing * 0.6)
        _px(pixels, clap_x, by + 5, (186, 128, 18))
    if abs(swing) > 1.85:
        _draw_sparkle(pixels, cx + (10 if swing > 0 else -10), 30, (255, 232, 108), t * 8.0)

    # Big plump crimson velvet bow at top
    by = 13
    # Left & right loops
    draw.ellipse([cx - 10, by - 5, cx - 1, by + 4], fill=(224, 24, 42))
    draw.ellipse([cx + 1, by - 5, cx + 10, by + 4], fill=(224, 24, 42))
    draw.ellipse([cx - 7, by - 2, cx - 3, by + 1], fill=(142, 14, 26))
    draw.ellipse([cx + 3, by - 2, cx + 7, by + 1], fill=(142, 14, 26))
    # Specular velvet highlights
    draw.line((cx - 8, by - 3, cx - 4, by - 4), fill=(255, 108, 124))
    draw.line((cx + 4, by - 4, cx + 8, by - 3), fill=(255, 108, 124))
    # Fluttering tails
    tail_wave = round(math.sin(t * 2.6) * 1.2)
    draw.polygon(
        [(cx - 2, by + 2), (cx - 7 + tail_wave, by + 11), (cx - 3 + tail_wave, by + 9)],
        fill=(196, 20, 36),
    )
    draw.polygon(
        [(cx + 2, by + 2), (cx + 7 - tail_wave, by + 11), (cx + 3 - tail_wave, by + 9)],
        fill=(196, 20, 36),
    )
    # Center knot
    draw.ellipse([cx - 3, by - 3, cx + 3, by + 3], fill=(242, 42, 60))
    _px(pixels, cx - 1, by - 1, (255, 142, 158))

    if snow:
        _draw_snow_overlay(pixels, t, density=16, max_y=62)


# ---------------------------------------------------------------------------
# Scene 7: Wiggling Gift Box + Pop-Up Penguin in Santa Hat!
# ---------------------------------------------------------------------------


def draw_gift(fb, t, snow=True):
    draw, pixels = fb.draw, fb.pixels
    _draw_stars(pixels, t, max_y=42, count=18)

    cycle = t % 5.0
    # Compute animation phases
    wiggle_x = 0
    squash = 0
    pop = 0.0  # 0 = hidden in box, 1 = popped out
    lid_y = 33
    lid_x = 0
    burst_age = -1.0

    if cycle < 1.3:
        wiggle_x = round(math.sin(cycle * 22.0) * (1.2 if (cycle % 0.65) < 0.42 else 0.0))
    elif cycle < 1.65:
        squash = 2
        lid_y = 35
    elif cycle < 3.7:
        p = min(1.0, (cycle - 1.65) / 0.35)
        pop = 1.0 - (1.0 - p) ** 3  # snappy ease-out
        lid_y = round(33 - pop * 23 - math.sin((cycle - 1.65) * 4.2) * 1.4)
        lid_x = round(pop * 14)
        burst_age = cycle - 1.65
    elif cycle < 4.3:
        p = (cycle - 3.7) / 0.6
        pop = max(0.0, 1.0 - p * 1.3)
        lid_y = round(33 - (1.0 - p) * 23)
        lid_x = round((1.0 - p) * 14)
    else:
        # Subtle resting shimmer
        lid_y = 33

    cx = 32 + wiggle_x
    base_y = 55

    # Draw popping-up cute penguin behind box front edge!
    if pop > 0.02:
        py = round(40 - pop * 14 + (math.sin(t * 7.0) * 1.0 if pop > 0.9 else 0.0))
        pcx = 32
        # Flippers waving happily (lifted slate-blue so penguin pops on pure black)
        fwave = round(math.sin(t * 10.0) * 2.5)
        draw.line((pcx - 7, py + 5, pcx - 11, py + 1 - fwave), fill=(76, 102, 152), width=3)
        draw.line((pcx + 7, py + 5, pcx + 11, py + 1 + fwave), fill=(76, 102, 152), width=3)
        # Round body & cream belly
        draw.ellipse([pcx - 8, py - 2, pcx + 8, py + 14], fill=(64, 86, 132))
        draw.ellipse([pcx - 5, py + 2, pcx + 5, py + 13], fill=(248, 246, 240))
        # Cute blinking eyes + catchlights
        if (t % 2.2) > 2.02:
            draw.line((pcx - 4, py + 3, pcx - 2, py + 3), fill=(18, 20, 30))
            draw.line((pcx + 2, py + 3, pcx + 4, py + 3), fill=(18, 20, 30))
        else:
            draw.rectangle([pcx - 4, py + 2, pcx - 2, py + 4], fill=(18, 20, 30))
            draw.rectangle([pcx + 2, py + 2, pcx + 4, py + 4], fill=(18, 20, 30))
            _px(pixels, pcx - 4, py + 2, (255, 255, 255))
            _px(pixels, pcx + 2, py + 2, (255, 255, 255))
        # Rosy blush cheeks + orange beak
        draw.rectangle([pcx - 6, py + 5, pcx - 5, py + 5], fill=(255, 130, 165))
        draw.rectangle([pcx + 5, py + 5, pcx + 6, py + 5], fill=(255, 130, 165))
        draw.polygon([(pcx - 2, py + 5), (pcx + 2, py + 5), (pcx, py + 7)], fill=(255, 162, 32))
        # Tiny Santa hat!
        _draw_santa_hat(draw, pixels, pcx, py - 1, half_w=5, sway=math.sin(t * 6.0))

    # Gift box body (in front of lower penguin)
    box_top = 36 + squash
    box_l = cx - 13
    box_r = cx + 13
    draw.rectangle([box_l, box_top, box_r, base_y], fill=(230, 38, 62))
    draw.rectangle([box_r - 3, box_top, box_r, base_y], fill=(162, 20, 40))
    # Cute polka dots on wrapping paper
    for dx, dy in ((3, 4), (9, 8), (21, 5), (22, 12), (4, 13), (8, 15)):
        _px(pixels, box_l + dx, box_top + dy, (255, 178, 198))
    # Golden vertical ribbon
    draw.rectangle([cx - 2, box_top, cx + 2, base_y], fill=(255, 212, 56))
    draw.line((cx, box_top, cx, base_y), fill=(255, 242, 154))

    # Lid & fluffy bow (lifts up & tilts away during pop!)
    lx = cx - 15 + lid_x
    rx = cx + 15 + lid_x
    draw.rectangle([lx, lid_y, rx, lid_y + 4], fill=(242, 54, 78))
    draw.line((lx, lid_y, rx, lid_y), fill=(255, 118, 136))
    draw.rectangle([cx + lid_x - 2, lid_y, cx + lid_x + 2, lid_y + 4], fill=(255, 212, 56))
    # Big fluffy bow on lid
    bcx = cx + lid_x
    draw.ellipse([bcx - 8, lid_y - 5, bcx - 1, lid_y], fill=(255, 218, 68))
    draw.ellipse([bcx + 1, lid_y - 5, bcx + 8, lid_y], fill=(255, 218, 68))
    draw.ellipse([bcx - 2, lid_y - 3, bcx + 2, lid_y], fill=(255, 248, 178))

    # Confetti & heart fountain during pop (kept clear of the penguin's face)
    if 0.0 <= burst_age < 2.2:
        for vx, vy, delay, color, kind in _CONFETTI:
            age = burst_age - delay
            if age <= 0.0:
                continue
            side = -1.0 if vx < 0 else 1.0
            fx = 32 + side * 9.0 + vx * age
            fy = 32 + vy * age + 26.0 * age * age
            if 0 <= fy < 58 and 0 <= fx < WIDTH:
                if 22 <= fx <= 42 and 17 <= fy <= 36:
                    continue
                fade = max(0.0, 1.0 - age / 1.9)
                c = _scale_color(color, fade)
                if kind == 2:
                    _draw_sparkle(pixels, fx, fy, c, t * 8.0)
                elif kind == 1:
                    draw.rectangle([int(fx), int(fy), int(fx) + 1, int(fy) + 1], fill=c)
                else:
                    _px(pixels, fx, fy, c)
        if 0.2 < burst_age < 1.8:
            hy = 18 - (burst_age - 0.2) * 5.0
            _draw_heart(pixels, 14, hy, (255, 112, 168))
            _draw_heart(pixels, 50, hy + 2, (255, 112, 168))

    if snow:
        _draw_snow_overlay(pixels, t, density=14, max_y=60)


# ---------------------------------------------------------------------------
# Scene 8: Dancing Gingerbread Friend & Candy Canes
# ---------------------------------------------------------------------------


def draw_gingerbread(fb, t, snow=True):
    draw, pixels = fb.draw, fb.pixels
    _draw_stars(pixels, t, max_y=42, count=14)

    # Spinning peppermint candies framing top corners
    _draw_peppermint(pixels, 11, 10, 5, t, speed=1.8)
    _draw_peppermint(pixels, 53, 10, 5, t, speed=-1.8)

    # Rocking candy canes on left and right sides
    tilt = math.sin(t * 2.8)
    _draw_candy_cane(pixels, 6, 25, flip=False, tilt=tilt)
    _draw_candy_cane(pixels, 57, 25, flip=True, tilt=-tilt)

    # Happy rhythmic bounce & side sway
    sway_x = round(math.sin(t * 3.2) * 1.5)
    bounce_y = -1 if abs(math.sin(t * 6.4)) > 0.78 else 0
    cx = 32 + sway_x
    cy = 34 + bounce_y

    cookie = (204, 126, 56)
    crust = (158, 88, 32)
    icing = (252, 248, 245)

    # Arms waving cheerfully!
    arm_wave = round(math.sin(t * 5.0) * 3.0)
    draw.line((cx - 6, cy - 1, cx - 13, cy - 5 - arm_wave), fill=crust, width=7)
    draw.line((cx - 6, cy - 1, cx - 13, cy - 5 - arm_wave), fill=cookie, width=5)
    draw.line((cx + 6, cy - 1, cx + 13, cy - 5 + arm_wave), fill=crust, width=7)
    draw.line((cx + 6, cy - 1, cx + 13, cy - 5 + arm_wave), fill=cookie, width=5)

    # Legs stepping gently
    step = round(math.sin(t * 6.4) * 1.2)
    draw.line((cx - 4, cy + 9, cx - 6, cy + 17 + step), fill=crust, width=7)
    draw.line((cx - 4, cy + 9, cx - 6, cy + 17 + step), fill=cookie, width=5)
    draw.line((cx + 4, cy + 9, cx + 6, cy + 17 - step), fill=crust, width=7)
    draw.line((cx + 4, cy + 9, cx + 6, cy + 17 - step), fill=cookie, width=5)

    # Plump torso & round head
    draw.ellipse([cx - 8, cy - 4, cx + 8, cy + 12], fill=crust)
    draw.ellipse([cx - 7, cy - 3, cx + 7, cy + 11], fill=cookie)
    draw.ellipse([cx - 9, cy - 18, cx + 9, cy - 2], fill=crust)
    draw.ellipse([cx - 8, cy - 17, cx + 8, cy - 3], fill=cookie)

    # Cute white icing squiggle hair tuft on top
    draw.line((cx - 3, cy - 16, cx + 3, cy - 16), fill=icing)
    _px(pixels, cx - 2, cy - 15, icing)
    _px(pixels, cx, cy - 17, icing)
    _px(pixels, cx + 2, cy - 15, icing)

    # Icing cuff zig-zags on wrists & ankles
    _px(pixels, cx - 11, cy - 4 - arm_wave, icing)
    _px(pixels, cx - 10, cy - 2 - arm_wave, icing)
    _px(pixels, cx + 11, cy - 4 + arm_wave, icing)
    _px(pixels, cx + 10, cy - 2 + arm_wave, icing)
    draw.line((cx - 8, cy + 14 + step, cx - 4, cy + 14 + step), fill=icing)
    draw.line((cx + 4, cy + 14 - step, cx + 8, cy + 14 - step), fill=icing)

    # Cute red bow tie!
    draw.polygon([(cx, cy - 2), (cx - 4, cy - 4), (cx - 4, cy)], fill=(235, 32, 50))
    draw.polygon([(cx, cy - 2), (cx + 4, cy - 4), (cx + 4, cy)], fill=(235, 32, 50))
    _px(pixels, cx, cy - 2, (255, 214, 62))

    # Colorful gumdrop buttons with white glints
    for by, bc in ((cy + 3, (238, 36, 56)), (cy + 8, (46, 206, 98))):
        draw.ellipse([cx - 2, by - 2, cx + 2, by + 2], fill=bc)
        _px(pixels, cx - 1, by - 1, _blend_color(bc, (255, 255, 255), 0.72))

    # Blinking sweet eyes, rosy cheeks & icing smile
    if (t % 3.2) > 3.02:
        draw.line((cx - 4, cy - 11, cx - 2, cy - 11), fill=(44, 24, 16))
        draw.line((cx + 2, cy - 11, cx + 4, cy - 11), fill=(44, 24, 16))
    else:
        draw.rectangle([cx - 4, cy - 12, cx - 3, cy - 10], fill=(32, 18, 14))
        draw.rectangle([cx + 3, cy - 12, cx + 4, cy - 10], fill=(32, 18, 14))
        _px(pixels, cx - 4, cy - 12, (255, 255, 255))
        _px(pixels, cx + 3, cy - 12, (255, 255, 255))
    draw.rectangle([cx - 6, cy - 9, cx - 5, cy - 8], fill=(255, 130, 162))
    draw.rectangle([cx + 5, cy - 9, cx + 6, cy - 8], fill=(255, 130, 162))
    for sx, sy in ((-3, -7), (-2, -6), (-1, -6), (0, -6), (1, -6), (2, -6), (3, -7)):
        _px(pixels, cx + sx, cy + sy, icing)

    # Floating cute hearts flanking the cookie's head
    hy = 9 + math.sin(t * 3.6) * 2.0
    _draw_heart(pixels, 32, hy, (255, 112, 168))
    _draw_heart(pixels, 20, 18 + math.cos(t * 3.2) * 1.5, (255, 148, 196))
    _draw_heart(pixels, 44, 18 + math.sin(t * 3.2) * 1.5, (255, 148, 196))

    if snow:
        _draw_snow_overlay(pixels, t, density=14, max_y=62)


# ---------------------------------------------------------------------------
# Scene 9: Magical Glass Snow Globe
# ---------------------------------------------------------------------------


def draw_snowglobe(fb, t, snow=True):
    draw, pixels = fb.draw, fb.pixels
    _draw_stars(pixels, t, max_y=56, count=18)

    # Build the interior scene on pure black inside the reusable scratch buffer
    sdraw = _scratch_draw
    spix = _scratch_img.load()
    sdraw.rectangle([0, 0, 63, 63], fill=(0, 0, 0))

    # Tiny stars inside the globe
    for sx, sy in ((22, 14), (30, 11), (39, 13), (44, 19), (18, 22), (35, 18)):
        tw = 0.5 + 0.5 * math.sin(t * 3.2 + sx)
        _px(spix, sx, sy, _scale_color((255, 246, 200), 0.4 + 0.6 * tw))

    # Snowy hill filling lower dome
    sdraw.ellipse([10, 34, 54, 56], fill=(182, 214, 244))
    sdraw.ellipse([11, 36, 53, 56], fill=(234, 246, 255))

    # Cute tiny red cabin with snowy roof & glowing flickering window
    sdraw.rectangle([19, 30, 30, 39], fill=(198, 42, 52))
    sdraw.rectangle([28, 30, 30, 39], fill=(138, 24, 34))
    sdraw.polygon([(17, 30), (24, 23), (32, 30)], fill=(238, 246, 255))
    sdraw.line((17, 30, 32, 30), fill=(184, 212, 240))
    # Chimney + soft smoke puff
    sdraw.rectangle([27, 23, 29, 27], fill=(126, 52, 40))
    smoke_age = (t * 0.7) % 1.0
    _px(spix, 28 - smoke_age * 4, 22 - smoke_age * 6, _blend_color((220, 230, 245), (0, 0, 0), smoke_age))
    # Glowing door & window
    flicker = 0.8 + 0.2 * math.sin(t * 4.5)
    wc = _scale_color((255, 214, 72), flicker)
    sdraw.rectangle([21, 33, 24, 35], fill=wc)
    sdraw.rectangle([26, 35, 28, 39], fill=(116, 62, 28))

    # Mini evergreen tree beside the cabin
    _draw_mini_pine(sdraw, spix, 40, 39, h=15, light_t=t)

    # Swirling magical snowflakes inside the dome
    for x0, y0, speed, phase, amp, color in _GLOBE_SNOW:
        life = (y0 + t * speed) % 1.0
        # Gentle vortex swirl near the upper dome
        sy = 9.0 + life * 33.0
        swirl = math.sin(t * 1.8 + phase + life * 3.0) * (12.0 + amp * 3.0)
        sx = _GLOBE_CX + x0 * 8.0 + swirl * 0.65
        if (sx - _GLOBE_CX) ** 2 + (sy - _GLOBE_CY) ** 2 < (_GLOBE_R - 1) ** 2:
            _px(spix, sx, sy, color)

    # Paste clipped interior into main framebuffer
    fb.img.paste(_scratch_img, (0, 0), _globe_mask)

    # Crisp glass dome outline & curved upper-left specular reflection
    draw.ellipse(
        [
            _GLOBE_CX - _GLOBE_R,
            _GLOBE_CY - _GLOBE_R,
            _GLOBE_CX + _GLOBE_R,
            _GLOBE_CY + _GLOBE_R,
        ],
        outline=(176, 224, 255),
    )
    for deg in range(202, 248, 4):
        rad = math.radians(deg)
        gx = _GLOBE_CX + math.cos(rad) * (_GLOBE_R - 3)
        gy = _GLOBE_CY + math.sin(rad) * (_GLOBE_R - 3)
        _px(pixels, gx, gy, (240, 252, 255))

    # Ornate wooden pedestal base with bevel & gleaming brass plaque
    draw.rectangle([17, 45, 47, 48], fill=(138, 76, 36))
    draw.line((17, 45, 47, 45), fill=(214, 168, 62))
    draw.line((18, 46, 46, 46), fill=(192, 118, 62))
    draw.polygon([(16, 48), (48, 48), (52, 57), (12, 57)], fill=(102, 50, 24))
    draw.line((16, 48, 48, 48), fill=(156, 86, 42))
    draw.rectangle([11, 57, 53, 59], fill=(92, 44, 22))
    # Brass plaque
    draw.rectangle([26, 51, 38, 54], fill=(228, 178, 44))
    draw.line((26, 51, 38, 51), fill=(255, 232, 118))

    # Gentle twinkle glints outside the dome
    if snow:
        _draw_sparkle(pixels, 10, 14, (255, 238, 140), t * 3.0)
        _draw_sparkle(pixels, 54, 18, (150, 232, 255), t * 3.4 + 2.0)


# ---------------------------------------------------------------------------
# Scene registry & WaveDisp mode entry points
# ---------------------------------------------------------------------------

SCENES = {
    "tree": draw_tree,
    "snowflakes": draw_snowflakes,
    "snowman": draw_snowman,
    "sleigh": draw_sleigh,
    "fireplace": draw_fireplace,
    "wreath": draw_wreath,
    "gift": draw_gift,
    "gingerbread": draw_gingerbread,
    "snowglobe": draw_snowglobe,
}
CYCLE_ORDER = tuple(SCENES.keys())


def frame_key(state, ctx):
    return (
        ctx.tick // TICK_STEP,
        getattr(state, "christmas_scene", "cycle"),
        getattr(state, "christmas_speed", 10),
        getattr(state, "christmas_snow", True),
        getattr(state, "christmas_cycle_seconds", 12),
    )


def draw(fb, state, ctx):
    global _anim_time, _cycle_time
    speed = max(1, int(getattr(state, "christmas_speed", 10)))
    snow = bool(getattr(state, "christmas_snow", True))
    scene_opt = getattr(state, "christmas_scene", "cycle")
    cycle_seconds = max(3, int(getattr(state, "christmas_cycle_seconds", 12)))

    dt = min(ctx.steps, 12) / TICK_HZ
    _anim_time += dt * (speed / 10.0)
    _cycle_time += dt

    if scene_opt == "cycle":
        total = len(CYCLE_ORDER)
        idx = int(_cycle_time // cycle_seconds) % total
        local_t = _cycle_time % cycle_seconds
        scene_name = CYCLE_ORDER[idx]
        SCENES[scene_name](fb, _anim_time, snow=snow)

        # Smooth fade out/in between scenes
        fade_alpha = 0.0
        if local_t < TRANSITION_SECONDS:
            fade_alpha = 1.0 - (local_t / TRANSITION_SECONDS)
        elif local_t > cycle_seconds - TRANSITION_SECONDS:
            fade_alpha = (local_t - (cycle_seconds - TRANSITION_SECONDS)) / TRANSITION_SECONDS
        if fade_alpha > 0.01:
            fb.img.paste(Image.blend(fb.img, _fade_black, min(1.0, fade_alpha)))
    else:
        fn = SCENES.get(scene_opt, draw_tree)
        fn(fb, _anim_time, snow=snow)
