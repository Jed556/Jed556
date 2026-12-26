import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from update_profile_cards import ICONS, brand_card, update_cards, user_card


ICON = '<svg width="16" height="16"><path d="M0 0"/></svg>'
HEADING = f'<h2 class="field">{ICON}Recently played</h2>'
MUSIC = (
    f'<svg>{HEADING}<div class="field">{ICON}From Spotify</div>'
    '<div class="tracklist"><div class="name">From Spotify</div></div></svg>'
)


class ProfileCardTest(unittest.TestCase):
    def test_bitchord_only_replaces_provider_field(self):
        icon = (ICONS / "bitchord.svg").read_text(encoding="utf-8").replace("\n", "")
        expected = (
            MUSIC
            .replace("Recently played", "Recently Played")
            .replace(f"{ICON}From Spotify", f"{icon}From BitChord")
        )
        for provider in ("Spotify", "YouTube Music", "Last.fm", "Apple Music"):
            card = MUSIC.replace("Spotify", provider, 1)
            for value in ("1", "true", "TRUE"):
                with self.subTest(provider=provider, value=value):
                    self.assertEqual(brand_card(card, "music", value), expected)

    def test_music_defaults_to_the_selected_provider(self):
        expected = MUSIC.replace("Recently played", "Recently Played")
        self.assertEqual(brand_card(MUSIC, "music"), expected)
        self.assertEqual(brand_card(expected, "music"), expected)
        for value in ("0", "false", "FALSE", "other"):
            with self.subTest(value=value):
                self.assertEqual(brand_card(MUSIC, "music", value), expected)

    def test_music_does_not_consume_an_adjacent_field(self):
        extra = f'<div class="field">{ICON}<b>Keep</b></div>'
        card = MUSIC.replace(HEADING, HEADING + extra)
        result = brand_card(card, "music", "1")
        self.assertIn(HEADING.replace("Recently played", "Recently Played") + extra, result)
        self.assertIn("From BitChord", result)

    def test_music_trims_trailing_empty_height_idempotently(self):
        tracks = '<div class="track"></div>' * 3
        card = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="182">'
            f'{HEADING}<div class="field">{ICON}From YouTube Music</div>'
            f'<div class="tracklist">{tracks}</div></svg>'
        )
        for show_bitchord in ("1", ""):
            with self.subTest(show_bitchord=show_bitchord):
                result = brand_card(card, "music", show_bitchord)
                self.assertIn('<svg xmlns="http://www.w3.org/2000/svg" width="480" height="162">', result)
                self.assertEqual(result.count('height="16"'), 2)
                self.assertEqual(brand_card(result, "music", show_bitchord), result)

        shorter = card.replace('height="182"', 'height="150"', 1)
        self.assertIn(
            '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="150">',
            brand_card(shorter, "music", "1"),
        )

    def test_only_service_heading_changes(self):
        for name, label, expected_label in (
            ("anilist", "Anilist", "AniList"),
            ("wakatime", "WakaTime (over last year)", "WakaTime (over last year)"),
        ):
            with self.subTest(name=name):
                card = f'<svg><h2 class="field">{ICON}{label}</h2>{HEADING}</svg>'
                icon = (ICONS / f"{name}.svg").read_text(encoding="utf-8").replace("\n", "")
                result = brand_card(card, name)
                expected = card.replace(ICON + label, icon + expected_label, 1)
                self.assertEqual(result, expected)
                self.assertEqual(brand_card(result, name), result)

    def test_wakatime_subheadings_use_title_case(self):
        card = (
            f'<svg><h2 class="field">{ICON}WakaTime (over last year)</h2>'
            '<h3>Projects activity</h3><h3>Language activity</h3></svg>'
        )
        icon = (ICONS / "wakatime.svg").read_text(encoding="utf-8").replace("\n", "")
        expected = (
            f'<svg><h2 class="field">{icon}WakaTime (over last year)</h2>'
            '<h3>Projects Activity</h3><h3>Language Activity</h3></svg>'
        )
        result = brand_card(card, "wakatime")
        self.assertEqual(result, expected)
        self.assertEqual(brand_card(result, "wakatime"), result)

    def test_anilist_only_run_reuses_existing_field_icons(self):
        def field(tag, label, icon):
            return f'<{tag} class="field"> <svg><path id="{icon}"/></svg>{label}</{tag}>'

        headings = {
            "Favorites animes": ("Favorite Anime", "camera"),
            "Favorites mangas": ("Favorite Manga", "book"),
            "Currently watching": ("Currently Watching", "play"),
            "Currently reading": ("Currently Reading", "eye"),
            "Favorites characters": ("Favorite Characters", "person"),
        }
        genres = field("div", "Favorites genres: Action, Comedy", "tag")
        stats = field("div", "38.2k minutes watched", "camera") + field("div", "1 chapter read", "book")
        card = (
            "<svg>" + field("h2", "Anilist", "logo") + genres + stats
            + "".join(field("h2", label, "old") for label in headings) + "</svg>"
        )
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory)
            renders = profile / "renders"
            renders.mkdir()
            (renders / "anilist.svg").write_text(card, encoding="utf-8")
            (profile / "music.svg").write_text(field("h2", "Recently Played", "play"), encoding="utf-8")
            (profile / "steam.svg").write_text(field("div", "Player", "person"), encoding="utf-8")
            (profile / "repositories.svg").write_text(field("div", "1 Watcher", "eye"), encoding="utf-8")
            with patch("update_profile_cards.PROFILE", profile):
                update_cards(renders, profile)
                result = (profile / "anilist.svg").read_text(encoding="utf-8")
                self.assertIn(">AniList</h2>", result)
                self.assertIn(field("div", "Favorite genres: Action, Comedy", "tag"), result)
                self.assertIn(stats, result)
                for _, (expected_label, icon) in headings.items():
                    self.assertIn(field("h2", expected_label, icon), result)
                self.assertEqual(brand_card(result, "anilist"), result)

    def test_steam_counters_and_headings_use_distinct_icons(self):
        def icon(name):
            return (ICONS / f"{name}.svg").read_text(encoding="utf-8").replace("\n", "")

        for count, hours in (
            ("1 game", "1 hour played"),
            ("234 games", "1.19k hours played"),
            ("1,234 games", "1,210 hours played"),
            ("1.2k games", "0 hours played"),
        ):
            with self.subTest(count=count, hours=hours):
                card = (
                    f'<svg><h2 class="field">{ICON}Steam</h2>'
                    f'<div class="field">{ICON}{count}</div>'
                    f'<div class="field">{ICON}Steam level 32</div>'
                    f'<div class="field">{ICON}{hours}</div>'
                    f'<h2 class="field">{ICON}Most played</h2>'
                    f'<div class="infos"><div>{ICON}331 hours played</div></div>'
                    f'{HEADING}</svg>'
                )
                expected = card
                for label, expected_label, name in (
                    ("Steam", "Steam", "steam"),
                    (count, count, "gamepad"),
                    (hours, hours, "clock"),
                    ("Most played", "Most Played", "most-played"),
                    ("Recently played", "Recently Played", "history"),
                ):
                    expected = expected.replace(ICON + label, icon(name) + expected_label, 1)
                self.assertEqual(brand_card(card, "steam"), expected)
                self.assertEqual(brand_card(expected, "steam"), expected)

    def test_steam_removes_achievement_overflow_count(self):
        real_achievement = (
            '    <div class="achievement">\n'
            '        <img src="data:image/jpg;base64,AAA" alt="" />\n'
            '        <div>\n'
            '            <div class="name"><div>Tortoise and the Hare</div><div class="unlocked">22 Dec 2026</div></div>\n'
            '            <div class="description">Complete a PvP Showdown Race.</div>\n'
            '        </div>\n'
            '    </div>\n'
        )
        multiline_overflow = (
            '    <div class="achievement">\n'
            '        <div>\n'
            '            <div class="description ellipsis">+177 others...</div>\n'
            '        </div>\n'
            '    </div>'
        )
        compact_overflow = (
            '<div class="achievement"><div>'
            '<div class="description ellipsis">+62 others...</div>'
            '</div></div>'
        )
        card = (
            f'<svg><h2 class="field">{ICON}Steam</h2>'
            f'<div class="achievements">\n{real_achievement}{multiline_overflow}\n</div>'
            f'<div class="achievements">\n{real_achievement}{compact_overflow}\n</div></svg>'
        )
        result = brand_card(card, "steam")
        self.assertNotIn("+177 others...", result)
        self.assertNotIn("+62 others...", result)
        self.assertNotIn("ellipsis", result)
        self.assertEqual(result.count(real_achievement), 2)
        self.assertEqual(brand_card(result, "steam"), result)

    def test_partial_run_keeps_unrequested_and_invalid_cards(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory)
            renders = profile / "renders"
            renders.mkdir()
            for card in ("steam", "wakatime", "anilist", "repositories"):
                (profile / f"{card}.svg").write_bytes(b"previous")
            (renders / "steam.svg").write_bytes(b"<svg/>")
            malformed = f'<h2 class="field">{ICON}WakaTime</h2><'
            (renders / "wakatime.svg").write_text(malformed, encoding="utf-8")
            (renders / "repositories.svg").write_bytes(b"<svg/>")
            (renders / "music.svg").write_text(MUSIC, encoding="utf-8")
            update_cards(renders, profile, "1")
            self.assertIn(b"From BitChord", (profile / "music.svg").read_bytes())
            for card in ("steam", "wakatime", "anilist", "repositories"):
                self.assertEqual((profile / f"{card}.svg").read_bytes(), b"previous")
            update_cards(renders, profile, "0")
            self.assertEqual(
                (profile / "music.svg").read_text(encoding="utf-8"),
                MUSIC.replace("Recently played", "Recently Played"),
            )

    def test_update_cards_can_skip_repositories(self):
        valid_repo = (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<h2 class="field">12 Repositories</h2>'
            '<div class="field">1 Release</div>'
            '<div class="field">2 Stargazers</div>'
            '<div class="field">0 Forkers</div>'
            '<div class="field">3 Watchers</div>'
            '<div class="field">0 Packages</div>'
            '<div class="field">0 Sponsors</div>'
            '</svg>'
        )
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory)
            renders = profile / "renders"
            renders.mkdir()
            (profile / "repositories.svg").write_bytes(b"previous")
            (renders / "repositories.svg").write_text(valid_repo, encoding="utf-8")
            (renders / "music.svg").write_text(MUSIC, encoding="utf-8")

            update_cards(renders, profile, "0", include_repositories=False)

            self.assertEqual((profile / "repositories.svg").read_bytes(), b"previous")
            self.assertEqual(
                (profile / "music.svg").read_text(encoding="utf-8"),
                MUSIC.replace("Recently played", "Recently Played"),
            )

    def test_user_card_enlarges_avatar_and_stacks_username_and_name(self):
        raw = (
            '<svg><h1 class="field">\n'
            '    <img class="avatar" src="data:image/jpg;base64,AAA" width="20" height="20" />\n'
            '    <span>Jerrald Guiriba</span>\n'
            '</h1>'
            f'<h2 class="field">{ICON}Community stats</h2></svg>'
        )
        expected = (
            '<svg><h1 class="field">\n'
            '    <img class="avatar" src="data:image/jpg;base64,AAA" width="44" height="44" />\n'
            '    <span class="user-identity">\n'
            '        <span>Jed556</span>\n'
            '        <span class="user-name">Jerrald Guiriba</span>\n'
            '    </span>\n'
            '</h1>'
            f'<h2 class="field">{ICON}Community Stats</h2></svg>'
        )
        result = user_card(raw, "Jed556")
        self.assertEqual(result, expected)
        self.assertEqual(user_card(result, "Jed556"), result)

    def test_user_card_omits_duplicate_name_when_same_as_login(self):
        raw = (
            '<svg><h1 class="field">'
            '<img class="avatar" src="data:image/jpg;base64,AAA" width="20" height="20" />'
            '<span>jed556</span>'
            '</h1></svg>'
        )
        expected = (
            '<svg><h1 class="field">'
            '<img class="avatar" src="data:image/jpg;base64,AAA" width="44" height="44" />'
            '<span class="user-identity"><span>Jed556</span></span>'
            '</h1></svg>'
        )
        result = user_card(raw, "Jed556")
        self.assertEqual(result, expected)
        self.assertEqual(user_card(result, "Jed556"), result)

    def test_update_cards_updates_valid_user_and_keeps_previous_on_invalid(self):
        valid_user = (
            '<svg><h1 class="field">'
            '<img class="avatar" src="data:image/jpg;base64,AAA" width="20" height="20" />'
            '<span>Jerrald Guiriba</span>'
            '</h1></svg>'
        )
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory)
            renders = profile / "renders"
            renders.mkdir()
            (profile / "user.svg").write_bytes(b"previous")

            (renders / "user.svg").write_bytes(b"<svg/>")
            update_cards(renders, profile)
            self.assertEqual((profile / "user.svg").read_bytes(), b"previous")

            (renders / "user.svg").write_text(valid_user + "<", encoding="utf-8")
            update_cards(renders, profile)
            self.assertEqual((profile / "user.svg").read_bytes(), b"previous")

            (renders / "user.svg").write_text(valid_user, encoding="utf-8")
            update_cards(renders, profile, login="Jed556")
            result = (profile / "user.svg").read_text(encoding="utf-8")
            self.assertIn('width="44" height="44"', result)
            self.assertIn('<span>Jed556</span>', result)
            self.assertIn('<span class="user-name">Jerrald Guiriba</span>', result)


if __name__ == "__main__":
    unittest.main()
