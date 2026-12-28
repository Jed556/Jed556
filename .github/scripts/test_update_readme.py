import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from update_readme import (
    BITCHORD_URL,
    ICON_BASE_URL,
    SOCIALS,
    SOCIAL_ICONS,
    TEMPLATE,
    normalize_link,
    render_music,
    render_readme,
    render_socials,
    render_steam,
    resolve_music_header_url,
    resolve_steam_game_url,
)


class ReadmeUpdateTest(unittest.TestCase):
    def test_all_socials_render_in_order_and_escape_urls(self):
        env = {
            "SOCIAL_WEBSITE": "https://jed556.example",
            "SOCIAL_LINKEDIN": "https://www.linkedin.com/in/jed556",
            "SOCIAL_DISCORD": "https://discord.com/users/839430747088617472",
            "SOCIAL_X": "https://x.com/jed556",
            "SOCIAL_INSTAGRAM": "https://www.instagram.com/556jed",
            "SOCIAL_TIKTOK": "https://www.tiktok.com/@jed556",
            "SOCIAL_YOUTUBE": "https://www.youtube.com/@556jed",
            "SOCIAL_EMAIL": "https://mail.google.com/mail/?view=cm&fs=1&to=jguiriba11@gmail.com",
            "SOCIAL_FACEBOOK": "https://facebook.com/jed556",
            "SOCIAL_TELEGRAM": "https://t.me/jed556",
            "SOCIAL_VIBER": "viber://chat?number=123",
            "SOCIAL_WHATSAPP": "https://wa.me/123",
            "SOCIAL_KOFI": "https://ko-fi.com/example",
        }
        rendered = render_socials(env)
        self.assertTrue(
            rendered.startswith(
                '  <tr></tr>\n  <tr>\n    <td valign="middle" align="left">\n      <sub><sup><sub><div><a href='
            )
        )
        self.assertTrue(rendered.endswith("\n    </td>\n  </tr>"))
        self.assertNotIn("&nbsp;", rendered)
        self.assertNotIn('height="', rendered)
        self.assertEqual(rendered.count("<br />"), 0)
        self.assertEqual(rendered.count("<a "), 13)
        self.assertIn("</a><a ", rendered)
        self.assertNotIn("</a>\n", rendered.split("<a ", 1)[1].rsplit("</a>", 1)[0])
        self.assertEqual(
            [item[0] for item in SOCIALS],
            [
                "SOCIAL_WEBSITE",
                "SOCIAL_LINKEDIN",
                "SOCIAL_FACEBOOK",
                "SOCIAL_INSTAGRAM",
                "SOCIAL_X",
                "SOCIAL_TIKTOK",
                "SOCIAL_YOUTUBE",
                "SOCIAL_TELEGRAM",
                "SOCIAL_VIBER",
                "SOCIAL_WHATSAPP",
                "SOCIAL_DISCORD",
                "SOCIAL_EMAIL",
                "SOCIAL_KOFI",
            ],
        )
        self.assertNotIn("SOCIAL_GITHUB", [item[0] for item in SOCIALS])
        row = ElementTree.fromstring(f"<table>{rendered}</table>")
        widths = [float(img.get("width").rstrip("%")) for img in row.iter("img")]
        self.assertLessEqual(sum(widths), 100)
        self.assertAlmostEqual(widths[0] / widths[1], 10 / 8, places=3)
        self.assertIn(
            'href="https://mail.google.com/mail/?view=cm&amp;fs=1&amp;to=jguiriba11@gmail.com"',
            rendered,
        )
        for link, (key, label, icon, _) in zip(row.iter("a"), SOCIALS, strict=True):
            self.assertEqual(link.get("href"), env[key])
            image = link.find("img")
            self.assertEqual(image.get("src"), f"{ICON_BASE_URL}/{icon}")
            self.assertEqual(image.get("alt"), label)
            self.assertEqual(image.get("align"), "absmiddle")

    def test_kofi_follows_email_without_resizing_the_profile_links(self):
        env = {
            "SOCIAL_WEBSITE": "https://jed556.example",
            "SOCIAL_LINKEDIN": "https://www.linkedin.com/in/jed556",
            "SOCIAL_DISCORD": "https://discord.com/users/839430747088617472",
            "SOCIAL_INSTAGRAM": "https://www.instagram.com/556jed",
            "SOCIAL_TIKTOK": "https://www.tiktok.com/@jed556",
            "SOCIAL_YOUTUBE": "https://www.youtube.com/@556jed",
            "SOCIAL_EMAIL": "https://mail.google.com/mail/?view=cm&fs=1&to=jguiriba11@gmail.com",
            "SOCIAL_KOFI": "https://ko-fi.com/Jed556",
        }
        rendered = render_socials(env)
        self.assertEqual(rendered.count("<br />"), 0)
        links = list(ElementTree.fromstring(f"<table>{rendered}</table>").iter("a"))
        self.assertEqual([a.find("img").get("width") for a in links], ["10%"] + ["8%"] * 7)
        self.assertEqual([a.find("img").get("alt") for a in links[-2:]], ["Email", "Ko-fi"])
        self.assertEqual(links[-1].get("href"), env["SOCIAL_KOFI"])
        self.assertNotIn('<img align="left"', rendered)
        self.assertEqual(rendered.count('/row-height.svg'), 1)
        self.assertIn('/row-height.svg" width="0.298%"', rendered)
        spacer = ElementTree.parse(SOCIAL_ICONS / "row-height.svg").getroot()
        self.assertEqual((spacer.get("width"), spacer.get("height")), ("1", "28"))
        self.assertNotIn("&nbsp;", rendered)

    def test_missing_empty_and_null_values_are_omitted(self):
        env = {
            "SOCIAL_WEBSITE": "",
            "SOCIAL_LINKEDIN": "   ",
            "SOCIAL_DISCORD": "NULL",
            "SOCIAL_X": "none",
            "SOCIAL_INSTAGRAM": "None",
            "SOCIAL_YOUTUBE": "https://www.youtube.com/@556jed",
            "SOCIAL_KOFI": "none",
        }
        rendered = render_socials(env)
        self.assertEqual(
            rendered,
            '  <tr></tr>\n'
            '  <tr>\n'
            '    <td valign="middle" align="left">\n'
            '      <sub><sup><sub><div><a href="https://www.youtube.com/@556jed">'
            f'<img align="absmiddle" src="{ICON_BASE_URL}/youtube.svg" width="8%" alt="YouTube" /></a>'
            f'<img align="absmiddle" src="{ICON_BASE_URL}/row-height.svg" width="0.298%" alt="" />'
            '</div></sub></sup></sub>\n'
            '    </td>\n'
            '  </tr>',
        )

    def test_email_normalization(self):
        self.assertEqual(normalize_link("SOCIAL_EMAIL", "test@example.com"), "mailto:test@example.com")
        self.assertEqual(
            normalize_link("SOCIAL_EMAIL", "mailto:test@example.com"),
            "mailto:test@example.com",
        )
        self.assertEqual(
            normalize_link("SOCIAL_EMAIL", "https://mail.google.com/mail/?view=cm&fs=1&to=a@b.com"),
            "https://mail.google.com/mail/?view=cm&fs=1&to=a@b.com",
        )
        self.assertIsNone(normalize_link("SOCIAL_EMAIL", "null"))

    def test_all_empty_omits_socials_section_cleanly(self):
        template = (
            "<table>\n"
            "  <tr>\n"
            "    <td>\n"
            "      <a></a>\n"
            "    </td>\n"
            '    <td width="50%" valign="top"{{RIGHT_ROWSPAN}}>\n'
            "      <a></a>\n"
            "    </td>\n"
            "  </tr>\n"
            "{{SOCIALS}}\n"
            "</table>\n"
        )
        expected = (
            "<table>\n"
            "  <tr>\n"
            "    <td>\n"
            "      <a></a>\n"
            "    </td>\n"
            '    <td width="50%" valign="top">\n'
            "      <a></a>\n"
            "    </td>\n"
            "  </tr>\n"
            "</table>\n"
        )
        self.assertEqual(render_readme(template, {}), expected)
        self.assertEqual(render_readme(template, {"SOCIAL_X": "null"}), expected)

    def test_missing_placeholder_raises(self):
        with self.assertRaises(ValueError):
            render_readme("<table></table>\n", {})

    def test_all_social_icons_exist_are_valid_xml_and_use_readme_color(self):
        self.assertFalse((SOCIAL_ICONS / "github.svg").exists())
        for _, label, icon, _ in SOCIALS:
            with self.subTest(icon=icon):
                path = SOCIAL_ICONS / icon
                self.assertTrue(path.is_file(), f"Missing icon for {label}: {path}")
                content = path.read_text(encoding="utf-8")
                ElementTree.fromstring(content)
                self.assertIn('height="28"', content)
                self.assertIn("#959da5", content.lower())
                self.assertNotIn("#000", content.lower())
                self.assertNotIn("#fff", content.lower())

    def test_checked_in_template_renders_without_placeholder(self):
        template = TEMPLATE.read_text(encoding="utf-8")
        rendered = render_readme(template, {"SOCIAL_WEBSITE": "https://jed556.example"})
        self.assertNotIn("{{SOCIALS}}", rendered)
        self.assertNotIn("{{RIGHT_ROWSPAN}}", rendered)
        self.assertIn('<td width="50%" valign="top" rowspan="3">', rendered)
        self.assertIn('  <tr></tr>\n  <tr>\n    <td valign="middle" align="left">', rendered)
        self.assertNotIn("&nbsp;", rendered)
        self.assertNotIn("{{ANILIST_USER}}", rendered)
        self.assertEqual(rendered.count("<tr>"), 3)
        self.assertIn("portfolio.svg", rendered)
        self.assertLess(rendered.index("  <tr></tr>"), rendered.index("</table>"))
        self.assertLess(rendered.index('valign="middle"'), rendered.index("</table>"))

    def test_short_headers_and_images_above_socials_do_not_use_the_text_baseline(self):
        rendered = render_readme(TEMPLATE.read_text(encoding="utf-8"), {})
        images = {
            image.get("src").rsplit("/", 1)[-1]: image
            for image in ElementTree.fromstring(rendered).iter("img")
        }
        for name in ("anilist.svg", "steam.svg", "streak.svg", "game.gif"):
            self.assertEqual(images[name].get("align"), "top", name)

    def test_anilist_user_substitution_and_six_stacked_links(self):
        template = TEMPLATE.read_text(encoding="utf-8")
        default_rendered = render_readme(template, {})
        self.assertIn('href="https://anilist.co/user/Jed556"', default_rendered)
        self.assertIn('href="https://anilist.co/user/Jed556/favorites"', default_rendered)
        self.assertIn('href="https://anilist.co/user/Jed556/animelist"', default_rendered)
        self.assertIn('href="https://anilist.co/user/Jed556/mangalist"', default_rendered)

        custom = render_readme(template, {"ANILIST_USER": "Other User"})
        self.assertNotIn("{{ANILIST_USER}}", custom)
        self.assertIn('href="https://anilist.co/user/Other%20User"', custom)
        self.assertIn('href="https://anilist.co/user/Other%20User/favorites"', custom)
        self.assertIn('href="https://anilist.co/user/Other%20User/animelist"', custom)
        self.assertIn('href="https://anilist.co/user/Other%20User/mangalist"', custom)
        self.assertEqual(render_readme(template, {"ANILIST_USER": "null"}), default_rendered)

        anilist_section = custom.split('<td width="50%" valign="top">', 2)[2].split("steam.svg", 1)[0]
        for filename in (
            "anilist.svg",
            "anilist-favorite-anime.svg",
            "anilist-watching.svg",
            "anilist-favorite-manga.svg",
            "anilist-reading.svg",
            "anilist-characters.svg",
        ):
            self.assertIn(filename, anilist_section)
        # Only one <br /> right before Steam (none between the 6 AniList slices)
        self.assertEqual(anilist_section.count("<br />"), 1)

    def test_music_header_url_switches_between_bitchord_and_provider_profiles(self):
        self.assertEqual(
            resolve_music_header_url({"MUSIC_SHOW_BITCHORD": "1", "MUSIC_PROVIDER": "youtube"}),
            BITCHORD_URL,
        )
        self.assertEqual(
            resolve_music_header_url({"MUSIC_SHOW_BITCHORD": "true", "MUSIC_PROVIDER": "lastfm", "MUSIC_USER": "Jed"}),
            BITCHORD_URL,
        )
        self.assertEqual(
            resolve_music_header_url({"MUSIC_SHOW_BITCHORD": "0", "MUSIC_PROVIDER": "lastfm", "MUSIC_USER": "Jed556"}),
            "https://www.last.fm/user/Jed556",
        )
        self.assertEqual(
            resolve_music_header_url({"MUSIC_SHOW_BITCHORD": "0", "MUSIC_PROVIDER": "spotify", "MUSIC_USER": "jed"}),
            "https://open.spotify.com/user/jed",
        )
        self.assertEqual(
            resolve_music_header_url({"MUSIC_SHOW_BITCHORD": "0", "MUSIC_PROVIDER": "apple", "MUSIC_USER": "jed"}),
            "https://music.apple.com/profile/jed",
        )
        self.assertEqual(
            resolve_music_header_url(
                {
                    "MUSIC_SHOW_BITCHORD": "0",
                    "MUSIC_PROVIDER": "youtube",
                    "MUSIC_USER": "Jed556",
                    "SOCIAL_YOUTUBE": "https://www.youtube.com/@556jed",
                }
            ),
            "https://music.youtube.com/@556jed",
        )
        self.assertEqual(
            resolve_music_header_url(
                {"MUSIC_SHOW_BITCHORD": "0", "MUSIC_PROVIDER": "youtube", "MUSIC_USER": "UC12345"}
            ),
            "https://music.youtube.com/channel/UC12345",
        )

    def test_music_stacks_four_clickable_slices_without_a_text_line_between_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            (pdir / "music.svg").write_text("<svg/>", encoding="utf-8")
            (pdir / "music-track-1.svg").write_text(
                "<svg><!-- music-url: https://music.youtube.com/watch?v=a%2D%2Db --></svg>",
                encoding="utf-8",
            )
            (pdir / "music-track-2.svg").write_text(
                "<svg><!-- music-url: https://music.youtube.com/watch?v=xyz --></svg>",
                encoding="utf-8",
            )
            (pdir / "music-track-3.svg").write_text(
                '<svg><div class="name">Fallback Song</div><div class="artist">Singer</div></svg>',
                encoding="utf-8",
            )
            rendered = render_music(
                {"MUSIC_SHOW_BITCHORD": "1", "MUSIC_PROVIDER": "youtube"},
                profile_dir=pdir,
            )
            self.assertNotIn('align="left"', rendered)
            self.assertEqual(rendered.count('<img align="right" '), 4)
            self.assertEqual(rendered.count('width="100%"'), 4)
            self.assertEqual(rendered.count("<br />"), 0)
            self.assertIn(f'href="{BITCHORD_URL}"', rendered)
            self.assertIn('href="https://music.youtube.com/watch?v=a--b"', rendered)
            self.assertIn('href="https://music.youtube.com/watch?v=xyz"', rendered)
            self.assertIn('href="https://music.youtube.com/search?q=Fallback+Song+Singer"', rendered)

    def test_only_web_links_request_a_new_tab(self):
        rendered = render_readme(
            TEMPLATE.read_text(encoding="utf-8"),
            {"SOCIAL_WEBSITE": "https://example.com", "SOCIAL_EMAIL": "user@example.com"},
        )
        for link in ElementTree.fromstring(rendered).iter("a"):
            url = link.get("href")
            with self.subTest(url=url):
                if url.startswith(("https://", "http://")):
                    self.assertEqual(link.get("target"), "_blank")
                    self.assertEqual(link.get("rel"), "noopener noreferrer")
                else:
                    self.assertIsNone(link.get("target"))
                    self.assertIsNone(link.get("rel"))

    def test_dynamic_github_wakatime_steam_and_asset_links(self):
        template = TEMPLATE.read_text(encoding="utf-8")
        default_rendered = render_readme(template, {})
        self.assertNotIn("{{", default_rendered)
        self.assertIn('href="https://github.com/Jed556?tab=repositories"', default_rendered)
        self.assertIn('href="https://gist.github.com/Jed556"', default_rendered)
        self.assertIn('href="https://wakatime.com/@Jed556"', default_rendered)
        self.assertIn('href="https://steamcommunity.com/id/JED556/"', default_rendered)
        self.assertIn('src="https://github.com/Jed556/Jed556/blob/Jed/profile/user.svg"', default_rendered)

        custom = render_readme(
            template,
            {
                "GITHUB_REPOSITORY_OWNER": "OctoCat",
                "GITHUB_REPOSITORY": "OctoCat/Profile",
                "GITHUB_REF_NAME": "main",
                "WAKATIME_USER": "@octo_dev",
                "STEAM_USER": "76561198000000000",
                "SOCIAL_WEBSITE": "https://octo.example",
            },
        )
        self.assertNotIn("{{", custom)
        self.assertIn('href="https://github.com/OctoCat?tab=repositories"', custom)
        self.assertIn('href="https://gist.github.com/OctoCat"', custom)
        self.assertIn('href="https://wakatime.com/@octo_dev"', custom)
        self.assertIn('href="https://anilist.co/user/OctoCat"', custom)
        self.assertIn('href="https://steamcommunity.com/profiles/76561198000000000/"', custom)
        self.assertIn('src="https://github.com/OctoCat/Profile/blob/main/profile/user.svg"', custom)
        self.assertIn('src="https://github.com/OctoCat/Profile/blob/main/.github/icons/socials/portfolio.svg"', custom)

        vanity = render_readme(template, {"STEAM_USER": "my_vanity"})
        self.assertIn('href="https://steamcommunity.com/id/my_vanity/"', vanity)
        full_url = render_readme(template, {"STEAM_USER": "https://steamcommunity.com/id/custom/"})
        self.assertIn('href="https://steamcommunity.com/id/custom/"', full_url)

    def test_steam_renders_header_and_dynamic_game_achievement_links(self):
        self.assertEqual(
            resolve_steam_game_url({"STEAM_USER": "JED556"}, "731490"),
            "https://steamcommunity.com/id/JED556/achievements/731490",
        )
        self.assertEqual(
            resolve_steam_game_url({"STEAM_USER": "76561198000000000"}, "1293830"),
            "https://steamcommunity.com/profiles/76561198000000000/achievements/1293830",
        )
        self.assertEqual(
            resolve_steam_game_url({"STEAM_USER": "https://steamcommunity.com/id/custom/"}, "731490"),
            "https://steamcommunity.com/id/custom/achievements/731490",
        )
        self.assertEqual(
            resolve_steam_game_url({"STEAM_USER": "JED556"}, None),
            "https://steamcommunity.com/id/JED556/",
        )

        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            (pdir / "steam.svg").write_text("<svg/>", encoding="utf-8")
            (pdir / "steam-most-played.svg").write_text(
                "<svg><!-- steam-appid: 1293830 --></svg>",
                encoding="utf-8",
            )
            (pdir / "steam-recently-played.svg").write_text(
                "<svg><!-- no appid --></svg>",
                encoding="utf-8",
            )
            rendered = render_steam({"STEAM_USER": "JED556"}, profile_dir=pdir)
            self.assertNotIn('align="left"', rendered)
            self.assertIn('href="https://steamcommunity.com/id/JED556/"', rendered)
            self.assertIn('href="https://steamcommunity.com/id/JED556/achievements/1293830"', rendered)
            self.assertEqual(rendered.count('href="https://steamcommunity.com/id/JED556/"'), 2)
            self.assertIn("/steam.svg", rendered)
            self.assertIn("/steam-most-played.svg", rendered)
            self.assertIn("/steam-recently-played.svg", rendered)


if __name__ == "__main__":
    unittest.main()
