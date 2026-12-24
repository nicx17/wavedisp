"""
Smiley drawing mode.

A warm, expressive animated smiley face on a pure black background with smooth
shading, glossy eyes, cute winking/blinking arches, unclipped rosy cheeks, and
a rounded open grin with a cleanly masked tongue.
"""

# pylint: disable=too-many-locals,too-many-branches,too-many-statements,invalid-name

import math

from PIL import Image, ImageDraw

from backend.modes import TICK_HZ

WIDTH = 64
HEIGHT = 64
TICK_STEP = 6  # 20 FPS on TICK_HZ = 120

# Reusable scratch buffers for cleanly masking the tongue inside the mouth bowl.
_mouth_mask = Image.new("L", (WIDTH, HEIGHT), 0)
_mouth_mask_draw = ImageDraw.Draw(_mouth_mask)
_mouth_img = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
_mouth_draw = ImageDraw.Draw(_mouth_img)


def _scale(color, factor):
    f = max(0.0, min(1.0, factor))
    return (int(color[0] * f), int(color[1] * f), int(color[2] * f))


def _blend(c1, c2, alpha):
    a = max(0.0, min(1.0, alpha))
    inv = 1.0 - a
    return (
        int(c1[0] * inv + c2[0] * a),
        int(c1[1] * inv + c2[1] * a),
        int(c1[2] * inv + c2[2] * a),
    )


def smiley_phase(frame_count):
    """Return a discrete visual-state tuple for the given TICK_HZ tick."""
    t = frame_count / TICK_HZ
    cycle = t % 10.0

    # Gentle eye gaze around the room
    look_x = 0
    look_y = 0
    if 1.4 <= cycle < 2.8:
        look_x = -1
    elif 4.2 <= cycle < 5.6:
        look_x = 1
    elif 7.2 <= cycle < 8.4:
        look_y = -1

    # Relaxed natural blinks & a playful wink
    blink_l = (3.1 <= cycle < 3.35) or (6.1 <= cycle < 6.85) or (9.0 <= cycle < 9.25)
    blink_r = (3.1 <= cycle < 3.35) or (9.0 <= cycle < 9.25)

    # Gentle breathing bob & cheerful eyebrow lift on the wink
    bob = -1 if math.sin(t * 2.2) > 0.72 else 0
    brow_lift = 1 if (6.0 <= cycle < 7.0) else 0
    # Cycle smoothly between big happy grin and playful tongue-out wink
    expression = "wink" if (6.0 <= cycle < 7.0) else "grin"
    return look_x, look_y, blink_l, blink_r, bob, brow_lift, expression


def frame_key(state, ctx):
    return smiley_phase(ctx.tick)


def draw(fb, state, ctx):
    draw_smiley(fb, ctx.tick, state)


def _draw_happy_arch(draw, cx, cy, color):
    """Draw a cute upward-curving closed/winking eye arch."""
    pts = [
        (cx - 4, cy + 1),
        (cx - 3, cy - 1),
        (cx - 1, cy - 2),
        (cx + 1, cy - 2),
        (cx + 3, cy - 1),
        (cx + 4, cy + 1),
    ]
    draw.line(pts, fill=color, width=2, joint="curve")


def _draw_open_eye(draw, pixels, cx, cy, look_x, look_y, eye_c, pupil_c):
    """Draw a clean rounded glossy eye with tracking pupil and catchlights."""
    # Soft dark upper rim for crispness
    draw.ellipse([cx - 5, cy - 6, cx + 5, cy + 5], fill=_blend(eye_c, pupil_c, 0.25))
    draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=eye_c)

    # Rounded dark pupil smoothly offset by gaze
    px = cx + look_x
    py = cy + look_y
    draw.ellipse([px - 3, py - 3, px + 3, py + 4], fill=pupil_c)

    # Glossy white catchlights
    if 0 <= px - 2 < WIDTH and 0 <= py - 2 < HEIGHT:
        draw.rectangle([px - 2, py - 2, px - 1, py - 1], fill=(255, 255, 255))
    if 0 <= px + 2 < WIDTH and 0 <= py + 2 < HEIGHT:
        pixels[px + 2, py + 2] = (235, 245, 255)


def draw_smiley(fb, frame_count, state):
    face_c = state.smiley_face_color
    cheek_c = state.smiley_cheek_color
    eye_c = state.smiley_eye_color
    tongue_c = state.smiley_tongue_color

    face = (face_c["r"], face_c["g"], face_c["b"])
    face_shade = _scale(face, 0.78)
    face_hi = _blend(face, (255, 255, 255), 0.34)
    face_soft_hi = _blend(face, (255, 255, 255), 0.16)
    cheek = (cheek_c["r"], cheek_c["g"], cheek_c["b"])
    cheek_hi = _blend(cheek, (255, 220, 225), 0.38)
    eye = (eye_c["r"], eye_c["g"], eye_c["b"])
    tongue = (tongue_c["r"], tongue_c["g"], tongue_c["b"])
    tongue_hi = _blend(tongue, (255, 215, 220), 0.36)
    tongue_shade = _scale(tongue, 0.76)

    ink = (42, 22, 16)
    mouth_bg = (58, 16, 22)
    brow_c = _scale(face, 0.45)

    look_x, look_y, blink_l, blink_r, bob, brow_lift, expression = smiley_phase(
        frame_count
    )
    draw, pixels = fb.draw, fb.pixels
    cx = 32
    cy = 32 + bob

    # Plump face circle with soft bottom-right shading & warm top-left glow
    draw.ellipse([cx - 25, cy - 25, cx + 25, cy + 25], fill=face_shade)
    draw.ellipse([cx - 24, cy - 25, cx + 24, cy + 23], fill=face)
    # Soft inner specular shine along upper-left curve
    draw.ellipse([cx - 18, cy - 21, cx + 4, cy - 7], fill=face_soft_hi)
    draw.ellipse([cx - 15, cy - 19, cx - 5, cy - 13], fill=face_hi)
    # Blend back lower highlight center so shine feels like a soft crescent
    draw.ellipse([cx - 16, cy - 17, cx + 6, cy - 2], fill=face)

    # Expressive smooth curved eyebrows
    brow_y = cy - 14 - brow_lift
    draw.line(
        [(cx - 14, brow_y + 1), (cx - 11, brow_y - 1), (cx - 7, brow_y)],
        fill=brow_c,
        width=2,
        joint="curve",
    )
    draw.line(
        [(cx + 7, brow_y), (cx + 11, brow_y - 1), (cx + 14, brow_y + 1)],
        fill=brow_c,
        width=2,
        joint="curve",
    )

    # Eyes
    eye_y = cy - 5
    if blink_l:
        _draw_happy_arch(draw, cx - 10, eye_y + 1, ink)
    else:
        _draw_open_eye(draw, pixels, cx - 10, eye_y, look_x, look_y, eye, ink)

    if blink_r:
        _draw_happy_arch(draw, cx + 10, eye_y + 1, ink)
    else:
        _draw_open_eye(draw, pixels, cx + 10, eye_y, look_x, look_y, eye, ink)

    # Cleanly masked open rounded grin + plump rosy tongue
    mouth_l = cx - 13
    mouth_r = cx + 13
    mouth_top = cy + 5
    mouth_bot = cy + (18 if expression == "grin" else 17)

    # Build rounded D-shaped mouth mask (no harsh flat corners!)
    _mouth_mask_draw.rectangle([0, 0, WIDTH - 1, HEIGHT - 1], fill=0)
    _mouth_mask_draw.pieslice(
        [mouth_l, mouth_top - 10, mouth_r, mouth_bot],
        start=0,
        end=180,
        fill=255,
    )
    # Soften top edge slightly with a gentle upward curve smile lip
    _mouth_mask_draw.ellipse([mouth_l, mouth_top - 3, mouth_r, mouth_top + 2], fill=0)
    # Round the left and right smile corners cleanly
    _mouth_mask_draw.ellipse([mouth_l, mouth_top + 1, mouth_l + 4, mouth_top + 5], fill=255)
    _mouth_mask_draw.ellipse([mouth_r - 4, mouth_top + 1, mouth_r, mouth_top + 5], fill=255)

    # Paint interior mouth & tongue onto scratch image, then composite via mask
    _mouth_draw.rectangle([0, 0, WIDTH - 1, HEIGHT - 1], fill=mouth_bg)
    # Clean full-width upper tooth strip clipped seamlessly by the mouth mask
    _mouth_draw.rectangle([mouth_l, mouth_top - 2, mouth_r, mouth_top + 4], fill=(248, 246, 242))
    # Plump rounded tongue sitting inside the bottom of the grin
    t_top = mouth_bot - 7
    _mouth_draw.ellipse([cx - 8, t_top, cx + 8, mouth_bot + 4], fill=tongue_shade)
    _mouth_draw.ellipse([cx - 7, t_top + 1, cx + 7, mouth_bot + 3], fill=tongue)
    _mouth_draw.ellipse([cx - 4, t_top + 2, cx + 2, t_top + 4], fill=tongue_hi)
    _mouth_draw.line((cx, t_top + 3, cx, t_top + 5), fill=tongue_shade)

    fb.img.paste(_mouth_img, (0, 0), _mouth_mask)

    # Crisp corner dimples / smile accents
    draw.point((mouth_l - 1, mouth_top + 2), fill=ink)
    draw.point((mouth_r + 1, mouth_top + 2), fill=ink)

    # Cute rosy blush cheeks drawn last so they are never clipped!
    for side in (-1, 1):
        ch_x = cx + side * 16
        ch_y = cy + 4
        draw.ellipse([ch_x - 4, ch_y - 2, ch_x + 4, ch_y + 2], fill=cheek)
        draw.point((ch_x - side, ch_y - 1), fill=cheek_hi)

    # Playful little pink sparkle dot near winking side
    if expression == "wink":
        sx, sy = cx - 22, cy - 16
        for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
            if 0 <= sx + dx < WIDTH and 0 <= sy + dy < HEIGHT:
                pixels[sx + dx, sy + dy] = (255, 214, 96)
        pixels[sx, sy] = (255, 255, 235)
