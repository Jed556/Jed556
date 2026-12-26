import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from make_game_transparent import DEFAULT_BACKGROUND, make_gif_transparent


class MakeGameTransparentTest(unittest.TestCase):
    def test_makes_dark_background_transparent_with_disposal_2(self):
        bg = DEFAULT_BACKGROUND
        green = (57, 211, 83)
        blue = (68, 147, 248)
        durations = [50, 50, 300]

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src.gif"
            dst = Path(tmp) / "dst.gif"

            frames = []
            for x in (4, 14, 24):
                frame = Image.new("RGB", (40, 20), bg)
                draw = ImageDraw.Draw(frame)
                draw.rectangle((x, 4, x + 5, 9), fill=green)
                draw.rectangle((2, 14, 6, 18), fill=blue)
                frames.append(frame)

            frames[0].save(
                src,
                format="GIF",
                save_all=True,
                append_images=frames[1:],
                loop=0,
                duration=durations,
                optimize=False,
            )

            make_gif_transparent(src, dst)

            with Image.open(dst) as out:
                self.assertEqual(out.n_frames, 3)
                self.assertEqual(out.info.get("loop"), 0)

                out_durations = []
                for idx, x in enumerate((4, 14, 24)):
                    out.seek(idx)
                    self.assertEqual(getattr(out, "disposal_method", None), 2)
                    out_durations.append(out.info.get("duration"))

                    rgba = out.convert("RGBA")
                    self.assertEqual(rgba.getpixel((0, 0))[3], 0)
                    # Foreground pixels keep exact RGB and full opacity
                    self.assertEqual(rgba.getpixel((x + 2, 6)), (*green, 255))
                    self.assertEqual(rgba.getpixel((4, 16)), (*blue, 255))
                    # Previous positions of the moving green block must be transparent (no ghosting)
                    if idx > 0:
                        prev_x = (4, 14, 24)[idx - 1]
                        self.assertEqual(rgba.getpixel((prev_x + 2, 6))[3], 0)

                self.assertEqual(out_durations, durations)

    def test_is_idempotent_on_already_transparent_gif(self):
        bg = DEFAULT_BACKGROUND
        green = (38, 166, 65)

        with tempfile.TemporaryDirectory() as tmp:
            gif = Path(tmp) / "game.gif"
            frames = []
            for x in (4, 12):
                frame = Image.new("RGB", (24, 16), bg)
                ImageDraw.Draw(frame).rectangle((x, 4, x + 4, 8), fill=green)
                frames.append(frame)
            frames[0].save(
                gif,
                format="GIF",
                save_all=True,
                append_images=frames[1:],
                loop=0,
                duration=[50, 100],
            )

            make_gif_transparent(gif)
            make_gif_transparent(gif)

            with Image.open(gif) as out:
                self.assertEqual(out.n_frames, 2)
                out.seek(0)
                self.assertEqual(getattr(out, "disposal_method", None), 2)
                rgba0 = out.convert("RGBA")
                self.assertEqual(rgba0.getpixel((0, 0))[3], 0)
                self.assertEqual(rgba0.getpixel((6, 6)), (*green, 255))

                out.seek(1)
                self.assertEqual(getattr(out, "disposal_method", None), 2)
                rgba1 = out.convert("RGBA")
                self.assertEqual(rgba1.getpixel((0, 0))[3], 0)
                self.assertEqual(rgba1.getpixel((6, 6))[3], 0)
                self.assertEqual(rgba1.getpixel((14, 6)), (*green, 255))

    def test_handles_more_than_255_foreground_colors(self):
        bg = DEFAULT_BACKGROUND
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "many.gif"
            dst = Path(tmp) / "many_out.gif"

            f1 = Image.new("RGB", (20, 20), bg)
            f2 = Image.new("RGB", (20, 20), bg)
            p1, p2 = f1.load(), f2.load()
            for i in range(200):
                p1[1 + (i % 18), 1 + (i // 18)] = (i, 200, 50)
                p2[1 + (i % 18), 1 + (i // 18)] = (50, i, 220)
            f1_p = f1.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
            f2_p = f2.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
            f1_p.save(src, format="GIF", save_all=True, append_images=[f2_p], loop=0, duration=[50, 50], optimize=False)

            make_gif_transparent(src, dst)

            with Image.open(dst) as out:
                self.assertEqual(out.n_frames, 2)
                for idx in range(2):
                    out.seek(idx)
                    self.assertEqual(getattr(out, "disposal_method", None), 2)
                    rgba = out.convert("RGBA")
                    self.assertEqual(rgba.getpixel((0, 0))[3], 0)
                    self.assertEqual(rgba.getpixel((5, 5))[3], 255)

    def test_removes_dark_bullet_outline_and_retints_trail(self):
        bg = DEFAULT_BACKGROUND
        core = (255, 223, 0)
        outline = (85, 78, 16)       # ~30% yellow over #0d1117 -> transparent
        tail = (134, 120, 12)        # ~50% yellow over #0d1117 -> warm gold
        speck = (27, 29, 22)         # ~6% yellow over #0d1117 -> transparent
        star = (93, 93, 93)          # neutral gray -> preserved
        invader = (57, 211, 83)      # green -> preserved

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "bullets.gif"
            dst = Path(tmp) / "bullets_out.gif"

            frame = Image.new("RGB", (24, 16), bg)
            px = frame.load()
            px[4, 4] = core
            px[4, 5] = outline
            px[4, 6] = tail
            px[8, 4] = speck
            px[12, 4] = star
            px[16, 4] = invader
            frame.save(src, format="GIF", save_all=True, loop=0, duration=[50], optimize=False)

            make_gif_transparent(src, dst)

            def check_pixels(path: Path) -> tuple[int, int, int, int]:
                with Image.open(path) as out:
                    rgba = out.convert("RGBA")
                    self.assertEqual(rgba.getpixel((0, 0))[3], 0)
                    self.assertEqual(rgba.getpixel((4, 5))[3], 0)   # outline removed
                    self.assertEqual(rgba.getpixel((8, 4))[3], 0)   # speck removed
                    self.assertEqual(rgba.getpixel((4, 4)), (*core, 255))
                    self.assertEqual(rgba.getpixel((12, 4)), (*star, 255))
                    self.assertEqual(rgba.getpixel((16, 4)), (*invader, 255))
                    tr, tg, tb, ta = rgba.getpixel((4, 6))
                    self.assertEqual(ta, 255)
                    self.assertGreaterEqual(tr, 235)
                    self.assertGreaterEqual(tg, 165)
                    self.assertLessEqual(tb, 30)
                    return (tr, tg, tb, ta)

            first_tail = check_pixels(dst)
            make_gif_transparent(dst)
            second_tail = check_pixels(dst)
            self.assertEqual(first_tail, second_tail)


if __name__ == "__main__":
    unittest.main()
