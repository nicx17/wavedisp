"""
Gaussian light orbs drawing mode.

Renders silky-smooth radial Gaussian-blur glowing spheres moving across a pure
black (0, 0, 0) LED matrix canvas with soft filmic bloom blending and multiple
ambient effects (`drift`, `orbit`, `lava`, `pulse`, `bounce`, `spiral`,
`aurora`, `fireflies`, plus `cycle`).
"""

# pylint: disable=too-many-locals,too-many-branches,too-many-statements,too-many-arguments,too-many-positional-arguments,invalid-name,global-statement

import colorsys
import math

import numpy as np
from PIL import Image

from backend.modes import TICK_HZ

WIDTH = 64
HEIGHT = 64
TICK_STEP = 4  # 30 FPS on TICK_HZ = 120 for ultra-fluid glowing motion
TRANSITION_SECONDS = 0.6
CYCLE_SECONDS = 12.0

# Precomputed pixel coordinate grids (shape: 64x64)
_Y_GRID, _X_GRID = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)

# Curated vibrant LED palettes (normalized RGB 0..1)
PALETTES = {
    "aurora": (
        (0.08, 0.98, 0.68),
        (0.10, 0.78, 1.00),
        (0.56, 0.28, 1.00),
        (1.00, 0.24, 0.72),
        (0.16, 0.92, 0.96),
    ),
    "sunset": (
        (1.00, 0.30, 0.28),
        (1.00, 0.56, 0.14),
        (1.00, 0.80, 0.22),
        (0.98, 0.18, 0.56),
        (0.76, 0.22, 0.96),
    ),
    "ocean": (
        (0.08, 0.38, 1.00),
        (0.06, 0.82, 1.00),
        (0.12, 0.96, 0.76),
        (0.32, 0.62, 1.00),
        (0.72, 0.96, 1.00),
    ),
    "pastel": (
        (1.00, 0.52, 0.76),
        (0.70, 0.56, 1.00),
        (0.46, 0.84, 1.00),
        (0.50, 0.98, 0.78),
        (1.00, 0.88, 0.44),
    ),
    "neon": (
        (1.00, 0.08, 0.68),
        (0.04, 0.96, 1.00),
        (0.38, 1.00, 0.14),
        (0.72, 0.10, 1.00),
        (1.00, 0.42, 0.06),
    ),
    "ember": (
        (1.00, 0.12, 0.06),
        (1.00, 0.36, 0.04),
        (1.00, 0.68, 0.08),
        (1.00, 0.88, 0.38),
        (0.92, 0.18, 0.26),
    ),
}

# Deterministic per-orb motion parameters (supports up to 10 orbs)
_ORB_SPECS = (
    (0.37, 0.53, 0.2, 1.1, 1.00),
    (0.51, 0.31, 1.7, 2.3, 0.92),
    (0.29, 0.67, 3.1, 0.8, 1.08),
    (0.63, 0.41, 4.4, 3.7, 0.84),
    (0.43, 0.27, 2.5, 5.1, 0.96),
    (0.57, 0.59, 5.2, 1.5, 0.88),
    (0.33, 0.47, 0.9, 4.2, 0.80),
    (0.69, 0.37, 3.8, 2.9, 0.76),
    (0.45, 0.61, 1.4, 6.0, 0.86),
    (0.53, 0.35, 4.9, 0.4, 0.78),
)

_BOUNCE_SEEDS = (
    (18.0, 22.0, 19.0, 13.0, 1.00),
    (46.0, 16.0, -15.0, 21.0, 0.92),
    (30.0, 46.0, 16.0, -18.0, 1.06),
    (14.0, 44.0, 23.0, -12.0, 0.84),
    (48.0, 48.0, -21.0, -15.0, 0.94),
    (34.0, 18.0, -17.0, 17.0, 0.82),
    (20.0, 34.0, 14.0, 22.0, 0.78),
    (50.0, 30.0, -22.0, -14.0, 0.86),
    (28.0, 26.0, 18.0, -20.0, 0.74),
    (40.0, 40.0, -13.0, 19.0, 0.80),
)

_fade_black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
_accum = np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32)

_anim_time = 0.0
_cycle_time = 0.0


def reset():
    """Reset animation and effect cycle clocks (called on mode entry)."""
    global _anim_time, _cycle_time
    _anim_time = 0.0
    _cycle_time = 0.0


def _palette_color(palette_name, custom_rgb, idx, t, total):
    if palette_name == "rainbow":
        hue = (idx / max(1, total) + t * 0.09) % 1.0
        return colorsys.hsv_to_rgb(hue, 0.92, 1.0)
    if palette_name == "custom":
        base_r = custom_rgb[0] / 255.0
        base_g = custom_rgb[1] / 255.0
        base_b = custom_rgb[2] / 255.0
        h, s, v = colorsys.rgb_to_hsv(base_r, base_g, base_b)
        if v < 0.05:
            return (0.8, 0.8, 0.9)
        offset = ((idx - total / 2.0) * 0.065) % 1.0
        sat = max(0.25, min(1.0, s * (0.92 if idx % 2 == 0 else 1.0)))
        val = max(0.65, v)
        return colorsys.hsv_to_rgb((h + offset) % 1.0, sat, val)
    pal = PALETTES.get(palette_name, PALETTES["aurora"])
    return pal[idx % len(pal)]


def _add_orb(buf, x, y, sigma, color, intensity=1.0):
    """Add a smooth radial 2D Gaussian orb onto the float RGB buffer."""
    inv_2s2 = 1.0 / (2.0 * max(1.0, sigma) * max(1.0, sigma))
    # Restrict evaluation to +/- 3.2 sigma bounding box for fast Pi performance.
    radius = sigma * 3.2
    x0 = max(0, math.floor(x - radius))
    x1 = min(WIDTH, math.ceil(x + radius) + 1)
    y0 = max(0, math.floor(y - radius))
    y1 = min(HEIGHT, math.ceil(y + radius) + 1)
    if x0 >= x1 or y0 >= y1:
        return
    dx = _X_GRID[y0:y1, x0:x1] - x
    dy = _Y_GRID[y0:y1, x0:x1] - y
    g = np.exp(-(dx * dx + dy * dy) * inv_2s2) * intensity
    buf[y0:y1, x0:x1, 0] += g * color[0]
    buf[y0:y1, x0:x1, 1] += g * color[1]
    buf[y0:y1, x0:x1, 2] += g * color[2]


def _add_elliptical_orb(buf, x, y, sx, sy, color, intensity=1.0):
    """Add an elliptical Gaussian light cloud (used for lava & aurora)."""
    inv_2sx2 = 1.0 / (2.0 * max(1.0, sx) * max(1.0, sx))
    inv_2sy2 = 1.0 / (2.0 * max(1.0, sy) * max(1.0, sy))
    rx = sx * 3.2
    ry = sy * 3.2
    x0 = max(0, math.floor(x - rx))
    x1 = min(WIDTH, math.ceil(x + rx) + 1)
    y0 = max(0, math.floor(y - ry))
    y1 = min(HEIGHT, math.ceil(y + ry) + 1)
    if x0 >= x1 or y0 >= y1:
        return
    dx = _X_GRID[y0:y1, x0:x1] - x
    dy = _Y_GRID[y0:y1, x0:x1] - y
    g = np.exp(-(dx * dx * inv_2sx2 + dy * dy * inv_2sy2)) * intensity
    buf[y0:y1, x0:x1, 0] += g * color[0]
    buf[y0:y1, x0:x1, 1] += g * color[1]
    buf[y0:y1, x0:x1, 2] += g * color[2]


def _tri_bounce(val, lo, hi):
    """Reflect a moving coordinate cleanly between [lo, hi]."""
    span = hi - lo
    if span <= 0:
        return lo
    p = (val - lo) % (2.0 * span)
    return lo + (p if p <= span else 2.0 * span - p)


def _render_drift(buf, t, count, sigma, trails, palette_name, custom_rgb):
    for i in range(count):
        fx, fy, px, py, r_scale = _ORB_SPECS[i]
        c = _palette_color(palette_name, custom_rgb, i, t, count)
        breathe = 0.86 + 0.18 * math.sin(t * 1.4 + i * 1.3)
        x = 31.5 + math.sin(t * fx * 1.15 + px) * 20.0
        y = 31.5 + math.cos(t * fy * 1.15 + py) * 20.0
        _add_orb(buf, x, y, sigma * r_scale * breathe, c, 0.98)
        if trails:
            for k in (1, 2):
                tk = t - k * 0.22
                tx = 31.5 + math.sin(tk * fx * 1.15 + px) * 20.0
                ty = 31.5 + math.cos(tk * fy * 1.15 + py) * 20.0
                _add_orb(buf, tx, ty, sigma * r_scale * (0.78 - k * 0.12), c, 0.36 / k)


def _render_orbit(buf, t, count, sigma, trails, palette_name, custom_rgb):
    # Central softly breathing core orb
    core_c = _palette_color(palette_name, custom_rgb, 0, t, count)
    core_sigma = sigma * (0.88 + 0.14 * math.sin(t * 2.2))
    _add_orb(buf, 31.5, 31.5, core_sigma, core_c, 0.82)

    orbiters = max(1, count - 1)
    for i in range(orbiters):
        c = _palette_color(palette_name, custom_rgb, i + 1, t, count)
        angle = t * (0.95 + (i % 3) * 0.28) * (1 if i % 2 == 0 else -1) + i * math.tau / orbiters
        tilt = (i % 3 - 1) * 0.38
        rad_x = 16.0 + (i % 2) * 6.5
        rad_y = 11.0 + ((i + 1) % 2) * 6.0
        ox = math.cos(angle) * rad_x
        oy = math.sin(angle) * rad_y
        x = 31.5 + ox * math.cos(tilt) - oy * math.sin(tilt)
        y = 31.5 + ox * math.sin(tilt) + oy * math.cos(tilt)
        depth = 0.72 + 0.36 * (0.5 + 0.5 * math.sin(angle))
        _add_orb(buf, x, y, sigma * 0.68 * depth, c, 0.95 * depth)
        if trails:
            for k in (1, 2, 3):
                da = angle - k * 0.24 * (1 if i % 2 == 0 else -1)
                tx0 = math.cos(da) * rad_x
                ty0 = math.sin(da) * rad_y
                tx = 31.5 + tx0 * math.cos(tilt) - ty0 * math.sin(tilt)
                ty = 31.5 + tx0 * math.sin(tilt) + ty0 * math.cos(tilt)
                _add_orb(buf, tx, ty, sigma * 0.5 * (1.0 - k * 0.16), c, 0.42 / k)


def _render_lava(buf, t, count, sigma, trails, palette_name, custom_rgb):
    # Soft glowing base pool at the bottom
    base_c = _palette_color(palette_name, custom_rgb, 0, t, count)
    _add_elliptical_orb(buf, 31.5, 62.0, 26.0, sigma * 0.75, base_c, 0.85)
    for i in range(count):
        fx, _fy, px, py, r_scale = _ORB_SPECS[i]
        c = _palette_color(palette_name, custom_rgb, i, t, count)
        phase = t * (0.38 + fx * 0.35) + px
        rise = 0.5 + 0.5 * math.sin(phase)
        x = 31.5 + math.sin(t * 0.42 + py) * 14.0 + (i - count / 2.0) * 3.0
        y = 56.0 - rise * 44.0
        # Stretch softly vertically while rising/falling fast
        vel = abs(math.cos(phase))
        sx = sigma * r_scale * (0.85 + 0.15 * (1.0 - vel))
        sy = sigma * r_scale * (1.05 + 0.35 * vel)
        _add_elliptical_orb(buf, x, y, sx, sy, c, 0.96)
        if trails:
            _add_orb(buf, x, y + (4.5 if math.cos(phase) > 0 else -4.5), sigma * 0.55, c, 0.28)


def _render_pulse(buf, t, count, sigma, trails, palette_name, custom_rgb):
    # Soft breathing center orb surrounded by expanding Gaussian aura rings
    c0 = _palette_color(palette_name, custom_rgb, 0, t, count)
    core_s = sigma * (0.52 + 0.22 * (0.5 + 0.5 * math.sin(t * 2.4)))
    _add_orb(buf, 31.5, 31.5, core_s, c0, 1.05)

    dx = _X_GRID - 31.5
    dy = _Y_GRID - 31.5
    dist = np.sqrt(dx * dx + dy * dy)
    rings = max(2, min(4, count - 1))
    thickness = max(1.6, sigma * 0.30)
    inv_2t2 = 1.0 / (2.0 * thickness * thickness)

    for i in range(rings):
        life = (t * 0.42 + i / rings) % 1.0
        radius = 6.0 + life * 31.0
        fade = math.sin(life * math.pi) * (0.85 if trails else 0.72)
        c = _palette_color(palette_name, custom_rgb, i + 1, t, count)
        d = dist - radius
        ring = np.exp(-(d * d) * inv_2t2) * fade
        buf[:, :, 0] += ring * c[0]
        buf[:, :, 1] += ring * c[1]
        buf[:, :, 2] += ring * c[2]


def _render_bounce(buf, t, count, sigma, trails, palette_name, custom_rgb):
    pad = max(6.0, min(16.0, sigma * 1.1))
    lo, hi = pad, 63.0 - pad
    for i in range(count):
        x0, y0, vx, vy, r_scale = _BOUNCE_SEEDS[i]
        c = _palette_color(palette_name, custom_rgb, i, t, count)
        x = _tri_bounce(x0 + vx * t, lo, hi)
        y = _tri_bounce(y0 + vy * t, lo, hi)
        _add_orb(buf, x, y, sigma * r_scale * 0.82, c, 1.02)
        if trails:
            for k in (1, 2, 3):
                tk = t - k * 0.1
                tx = _tri_bounce(x0 + vx * tk, lo, hi)
                ty = _tri_bounce(y0 + vy * tk, lo, hi)
                _add_orb(buf, tx, ty, sigma * r_scale * (0.68 - k * 0.11), c, 0.44 / k)


def _render_spiral(buf, t, count, sigma, trails, palette_name, custom_rgb):
    for i in range(count):
        c = _palette_color(palette_name, custom_rgb, i, t, count)
        arm = i * math.tau / count
        rad = 6.0 + ((i + t * 0.65) % max(2, count)) / max(2, count) * 20.0
        angle = arm + t * 1.4 + rad * 0.08
        x = 31.5 + math.cos(angle) * rad
        y = 31.5 + math.sin(angle) * rad
        _add_orb(buf, x, y, sigma * 0.68, c, 0.96)
        if trails:
            for k in (1, 2, 3):
                ta = angle - k * 0.28
                tr = max(2.0, rad - k * 1.1)
                tx = 31.5 + math.cos(ta) * tr
                ty = 31.5 + math.sin(ta) * tr
                _add_orb(buf, tx, ty, sigma * (0.56 - k * 0.08), c, 0.38 / k)


def _render_aurora(buf, t, count, sigma, trails, palette_name, custom_rgb):
    sx = max(8.0, sigma * 1.55)
    sy = max(3.5, sigma * 0.62)
    for i in range(count):
        fx, fy, px, py, _r_scale = _ORB_SPECS[i]
        c = _palette_color(palette_name, custom_rgb, i, t, count)
        x = 31.5 + math.sin(t * fx * 0.95 + px) * 20.0
        y = 12.0 + (i / max(1, count - 1)) * 40.0 + math.cos(t * fy * 1.1 + py) * 7.5
        _add_elliptical_orb(buf, x, y, sx, sy, c, 0.80 if trails else 0.92)


def _render_fireflies(buf, t, count, sigma, trails, palette_name, custom_rgb):
    # Extra soft twinkling motes for magical depth
    total = min(14, count + 5)
    for i in range(total):
        fx, fy, px, py, r_scale = _ORB_SPECS[i % len(_ORB_SPECS)]
        c = _palette_color(palette_name, custom_rgb, i, t, total)
        x = 31.5 + math.sin(t * fx * 0.8 + px + i * 1.3) * 24.0
        y = 31.5 + math.cos(t * fy * 0.85 + py + i * 2.1) * 24.0
        glow = 0.5 + 0.5 * math.sin(t * (1.8 + (i % 4) * 0.45) + i * 2.4)
        glow = glow * glow
        if glow > 0.05:
            _add_orb(buf, x, y, sigma * 0.36 * r_scale * (0.7 + 0.5 * glow), c, glow * 1.18)
            if trails and glow > 0.45:
                _add_orb(buf, x, y, sigma * 0.68 * r_scale, c, glow * 0.30)


EFFECTS = {
    "drift": _render_drift,
    "orbit": _render_orbit,
    "lava": _render_lava,
    "pulse": _render_pulse,
    "bounce": _render_bounce,
    "spiral": _render_spiral,
    "aurora": _render_aurora,
    "fireflies": _render_fireflies,
}
CYCLE_ORDER = tuple(EFFECTS.keys())


def render_orbs(
    fb,
    effect="drift",
    palette="aurora",
    custom_rgb=(0, 200, 255),
    t=0.0,
    blur=10,
    count=5,
    trails=True,
):
    """Render Gaussian orbs deterministically into `fb`."""
    _accum.fill(0.0)
    # Map user blur slider (1..20) to Gaussian sigma (~3.0 .. 14.4 px).
    sigma = 2.4 + blur * 0.6
    fn = EFFECTS.get(effect, _render_drift)
    fn(_accum, t, max(2, min(10, count)), sigma, bool(trails), palette, custom_rgb)

    # Smooth filmic tone map so overlapping orbs bloom cleanly into pastel white
    # instead of harsh flat clipping, while snapping near-black noise to pure 0.
    mapped = 1.0 - np.exp(-_accum * 1.45)
    img_u8 = np.clip(mapped * 255.0, 0.0, 255.0).astype(np.uint8)
    # Pure black cutoff keeps inactive HUB75 LEDs completely off.
    dark = (
        (img_u8[:, :, 0].astype(np.uint16)
         + img_u8[:, :, 1].astype(np.uint16)
         + img_u8[:, :, 2].astype(np.uint16)) < 14
    )
    img_u8[dark] = 0
    fb.img.paste(Image.fromarray(img_u8, mode="RGB"))


def frame_key(state, ctx):
    c = getattr(state, "orbs_color", {"r": 0, "g": 200, "b": 255})
    return (
        ctx.tick // TICK_STEP,
        getattr(state, "orbs_effect", "drift"),
        getattr(state, "orbs_palette", "aurora"),
        (c["r"], c["g"], c["b"]),
        getattr(state, "orbs_speed", 10),
        getattr(state, "orbs_blur", 10),
        getattr(state, "orbs_count", 5),
        getattr(state, "orbs_trails", True),
    )


def draw(fb, state, ctx):
    global _anim_time, _cycle_time
    speed = max(1, int(getattr(state, "orbs_speed", 10)))
    effect_opt = getattr(state, "orbs_effect", "drift")
    palette = getattr(state, "orbs_palette", "aurora")
    c = getattr(state, "orbs_color", {"r": 0, "g": 200, "b": 255})
    custom_rgb = (c["r"], c["g"], c["b"])
    blur = max(1, min(20, int(getattr(state, "orbs_blur", 10))))
    count = max(2, min(10, int(getattr(state, "orbs_count", 5))))
    trails = bool(getattr(state, "orbs_trails", True))

    dt = min(ctx.steps, 12) / TICK_HZ
    _anim_time += dt * (speed / 10.0)
    _cycle_time += dt

    if effect_opt == "cycle":
        idx = int(_cycle_time // CYCLE_SECONDS) % len(CYCLE_ORDER)
        local_t = _cycle_time % CYCLE_SECONDS
        render_orbs(
            fb,
            effect=CYCLE_ORDER[idx],
            palette=palette,
            custom_rgb=custom_rgb,
            t=_anim_time,
            blur=blur,
            count=count,
            trails=trails,
        )
        fade_alpha = 0.0
        if local_t < TRANSITION_SECONDS:
            fade_alpha = 1.0 - (local_t / TRANSITION_SECONDS)
        elif local_t > CYCLE_SECONDS - TRANSITION_SECONDS:
            fade_alpha = (local_t - (CYCLE_SECONDS - TRANSITION_SECONDS)) / TRANSITION_SECONDS
        if fade_alpha > 0.01:
            fb.img.paste(Image.blend(fb.img, _fade_black, min(1.0, fade_alpha)))
    else:
        render_orbs(
            fb,
            effect=effect_opt,
            palette=palette,
            custom_rgb=custom_rgb,
            t=_anim_time,
            blur=blur,
            count=count,
            trails=trails,
        )
