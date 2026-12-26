import unittest
from xml.etree import ElementTree

from update_readme import (
    ICON_BASE_URL,
    SOCIALS,
    SOCIAL_ICONS,
    TEMPLATE,
    normalize_link,
    render_readme,
    render_socials,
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
        }
        rendered = render_socials(env)
        self.assertTrue(
            rendered.startswith(
                '  <tr></tr>\n  <tr>\n    <td valign="bottom" align="left">\n      &nbsp;&nbsp;&nbsp;'
            )
        )
        self.assertTrue(rendered.endswith("\n    </td>\n  </tr>"))
        self.assertNotIn("&nbsp;&nbsp;\n    </td>", rendered)
        self.assertEqual(SOCIALS[0][0], "SOCIAL_WEBSITE")
        self.assertNotIn("SOCIAL_GITHUB", [item[0] for item in SOCIALS])
        self.assertIn(
            'href="https://mail.google.com/mail/?view=cm&amp;fs=1&amp;to=jguiriba11@gmail.com"',
            rendered,
        )
        positions = []
        for _, label, icon in SOCIALS:
            marker = f'<img src="{ICON_BASE_URL}/{icon}" height="32" alt="{label}" />'
            index = rendered.find(marker)
            self.assertNotEqual(index, -1, f"Missing marker for {label}")
            positions.append(index)
        self.assertEqual(positions, sorted(positions))

    def test_missing_empty_and_null_values_are_omitted(self):
        env = {
            "SOCIAL_WEBSITE": "",
            "SOCIAL_LINKEDIN": "   ",
            "SOCIAL_DISCORD": "NULL",
            "SOCIAL_X": "none",
            "SOCIAL_INSTAGRAM": "None",
            "SOCIAL_YOUTUBE": "https://www.youtube.com/@556jed",
        }
        rendered = render_socials(env)
        self.assertEqual(
            rendered,
            '  <tr></tr>\n'
            '  <tr>\n'
            '    <td valign="bottom" align="left">\n'
            f'      &nbsp;&nbsp;&nbsp;<a href="https://www.youtube.com/@556jed">'
            f'<img src="{ICON_BASE_URL}/youtube.svg" height="32" alt="YouTube" /></a>\n'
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
        for _, label, icon in SOCIALS:
            with self.subTest(icon=icon):
                path = SOCIAL_ICONS / icon
                self.assertTrue(path.is_file(), f"Missing icon for {label}: {path}")
                content = path.read_text(encoding="utf-8")
                ElementTree.fromstring(content)
                self.assertIn('height="32"', content)
                self.assertIn("#959da5", content.lower())
                self.assertNotIn("#000", content.lower())
                self.assertNotIn("#fff", content.lower())

    def test_checked_in_template_renders_without_placeholder(self):
        template = TEMPLATE.read_text(encoding="utf-8")
        rendered = render_readme(template, {"SOCIAL_WEBSITE": "https://jed556.example"})
        self.assertNotIn("{{SOCIALS}}", rendered)
        self.assertNotIn("{{RIGHT_ROWSPAN}}", rendered)
        self.assertIn('<td width="50%" valign="top" rowspan="3">', rendered)
        self.assertIn('  <tr></tr>\n  <tr>\n    <td valign="bottom" align="left">\n      &nbsp;&nbsp;&nbsp;', rendered)
        self.assertEqual(rendered.count("<tr>"), 3)
        self.assertIn("portfolio.svg", rendered)
        self.assertLess(rendered.index("  <tr></tr>"), rendered.index("</table>"))
        self.assertLess(rendered.index('valign="bottom"'), rendered.index("</table>"))


if __name__ == "__main__":
    unittest.main()
