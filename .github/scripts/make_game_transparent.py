"""Convert a space shooter GIF's solid background to transparency with disposal=2."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

DEFAULT_BACKGROUND = (13, 17, 23)  # GitHub dark (#0d1117)
BULLET_YELLOW = (255, 223, 0)
GLOW_TRANSPARENT_ALPHA = 0.35
GLOW_LINE_TOLERANCE = 6
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "profile" / "game.gif"
PAD_CANDIDATES = (
    (255, 0, 255),
    (0, 255, 255),
    (255, 0, 0),
    (0, 0, 255),
    (255, 255, 0),
    (0, 0, 0),
)


def _pick_pad_color(foreground_colors: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    if not foreground_colors:
        return PAD_CANDIDATES[0]
    return max(
        PAD_CANDIDATES,
        key=lambda c: min(
            (c[0] - f[0]) ** 2 + (c[1] - f[1]) ** 2 + (c[2] - f[2]) ** 2
            for f in foreground_colors
        ),
    )


def _yellow_blend_alpha(
    color: tuple[int, int, int],
    bg: tuple[int, int, int],
) -> float | None:
    if color[0] == color[1] == color[2]:
        return None
    dr, dg, db = BULLET_YELLOW[0] - bg[0], BULLET_YELLOW[1] - bg[1], BULLET_YELLOW[2] - bg[2]
    denom = dr * dr + dg * dg + db * db
    if denom == 0:
        return None
    num = (color[0] - bg[0]) * dr + (color[1] - bg[1]) * dg + (color[2] - bg[2]) * db
    alpha = num / denom
    if not (0.02 < alpha < 0.96):
        return None
    for ch, dch, bch in zip(color, (dr, dg, db), bg):
        if abs(ch - (bch + alpha * dch)) > GLOW_LINE_TOLERANCE:
            return None
    return alpha


def _retint_yellow_blend(alpha: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, (alpha - GLOW_TRANSPARENT_ALPHA) / (1.0 - GLOW_TRANSPARENT_ALPHA)))
    return (
        round(235 + 20 * t),
        round(165 + 58 * t),
        round(25 * (1.0 - t)),
    )


def _reduce_colors(colors: list[tuple[int, int, int]], max_colors: int = 255) -> list[tuple[int, int, int]]:
    strip = Image.new("RGB", (len(colors), 1))
    strip.putdata(colors)
    quantized = strip.quantize(
        colors=max_colors,
        method=Image.Quantize.MEDIANCUT,
        dither=Image.Dither.NONE,
    ).convert("RGB")
    reduced = {color for _, color in quantized.getcolors(maxcolors=len(colors)) or []}
    return sorted(reduced)[:max_colors]


def make_gif_transparent(
    input_path: Path,
    output_path: Path | None = None,
    background: tuple[int, int, int] | None = None,
) -> None:
    target = input_path if output_path is None else output_path
    with Image.open(input_path) as im:
        loop = im.info.get("loop", 0)
        size = im.size
        rgba_frames: list[Image.Image] = []
        durations: list[int] = []
        for idx in range(getattr(im, "n_frames", 1)):
            im.seek(idx)
            durations.append(int(im.info.get("duration", 50)))
            rgba_frames.append(im.convert("RGBA"))

    if not rgba_frames:
        raise ValueError(f"No frames found in {input_path}")

    if background is not None:
        bg = background
    else:
        r0, g0, b0, a0 = rgba_frames[0].getpixel((0, 0))
        bg = (r0, g0, b0) if a0 == 255 else DEFAULT_BACKGROUND

    bg_img = Image.new("RGB", size, bg)
    transparent_masks: list[Image.Image] = []
    rgb_frames: list[Image.Image] = []
    all_colors: set[tuple[int, int, int]] = set()
    max_frame_colors = max(1, size[0] * size[1])

    for rgba in rgba_frames:
        rgb = rgba.convert("RGB")
        alpha = rgba.getchannel("A")
        already_transparent = alpha.point(lambda a: 255 if a == 0 else 0)
        diff = ImageChops.difference(rgb, bg_img)
        r_ch, g_ch, b_ch = diff.split()
        max_diff = ImageChops.lighter(ImageChops.lighter(r_ch, g_ch), b_ch)
        matches_bg = max_diff.point(lambda v: 255 if v == 0 else 0)
        transparent_mask = ImageChops.lighter(already_transparent, matches_bg)

        masked_rgb = rgb.copy()
        masked_rgb.paste(bg, mask=transparent_mask)
        frame_colors = masked_rgb.getcolors(maxcolors=max_frame_colors)
        if frame_colors is not None:
            all_colors.update(color for _, color in frame_colors)

        rgb_frames.append(rgb)
        transparent_masks.append(transparent_mask)

    all_colors.discard(bg)
    uniq = sorted(all_colors)
    if len(uniq) > 255:
        uniq = _reduce_colors(uniq, 255)

    pad = _pick_pad_color(uniq)
    quant_palette = list(pad) + [v for c in uniq for v in c] + list(pad) * (255 - len(uniq))

    remap_lut = [0] * 256
    out_colors: list[tuple[int, int, int]] = []
    out_index_by_color: dict[tuple[int, int, int], int] = {}
    for src_idx, color in enumerate(uniq, start=1):
        alpha = _yellow_blend_alpha(color, bg)
        if alpha is not None and alpha <= GLOW_TRANSPARENT_ALPHA:
            remap_lut[src_idx] = 0
            continue
        out_color = _retint_yellow_blend(alpha) if alpha is not None else color
        if out_color not in out_index_by_color:
            out_index_by_color[out_color] = len(out_colors) + 1
            out_colors.append(out_color)
        remap_lut[src_idx] = out_index_by_color[out_color]

    out_palette = list(bg) + [v for c in out_colors for v in c] + [0] * (3 * (255 - len(out_colors)))

    pal_img = Image.new("P", (1, 1))
    pal_img.putpalette(quant_palette)

    p_frames: list[Image.Image] = []
    for rgb, transparent_mask in zip(rgb_frames, transparent_masks):
        pf = rgb.quantize(palette=pal_img, dither=Image.Dither.NONE)
        pf.paste(0, mask=transparent_mask)
        pf = pf.point(remap_lut)
        pf.putpalette(out_palette)
        p_frames.append(pf)

    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, suffix=".gif")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        p_frames[0].save(
            tmp_path,
            format="GIF",
            save_all=True,
            append_images=p_frames[1:],
            loop=loop,
            duration=durations,
            transparency=0,
            disposal=2,
            optimize=True,
        )
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) > 2:
        print("Usage: make_game_transparent.py [input_path] [output_path]", file=sys.stderr)
        return 2
    input_path = Path(args[0]) if args else DEFAULT_PATH
    output_path = Path(args[1]) if len(args) == 2 else input_path
    make_gif_transparent(input_path, output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
