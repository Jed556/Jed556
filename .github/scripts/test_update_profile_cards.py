import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from update_profile_cards import (
    ICONS,
    _extract_ytm_items,
    _find_chrome_binary,
    _measure_slice_heights,
    _sapisid_hash,
    _size_slices,
    brand_card,
    resolve_music_track_urls,
    resolve_steam_appids,
    split_anilist_card,
    split_music_card,
    split_steam_card,
    update_cards,
    user_card,
)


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

    @patch("update_profile_cards._measure_card_heights")
    def test_overview_sizes_only_fresh_valid_cards_and_keeps_unmeasured_height(self, measure):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory)
            renders = profile / "renders"
            renders.mkdir()
            for name in ("gists", "languages"):
                (renders / f"{name}.svg").write_text('<svg height="180"/>', encoding="utf-8")
            (profile / "repositories.svg").write_bytes(b"previous")
            (renders / "repositories.svg").write_bytes(b"<svg/>")
            measure.return_value = {"languages.svg": 162}
            update_cards(renders, profile)
            self.assertEqual(set(measure.call_args.args[0]), {"gists.svg", "languages.svg"})
            self.assertEqual((profile / "languages.svg").read_bytes(), b'<svg height="170"/>')
            self.assertEqual((profile / "gists.svg").read_bytes(), b'<svg height="180"/>')
            self.assertEqual((profile / "repositories.svg").read_bytes(), b"previous")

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

    def test_user_card_replaces_blank_calendar_day_fill_with_adaptive_shade(self):
        raw = (
            '<svg><h1 class="field">'
            '<img class="avatar" src="data:image/jpg;base64,AAA" width="20" height="20" />'
            '<span>Jed556</span>'
            '</h1>'
            '<rect class="day" x="0" y="0" width="11" height="11" fill="#40c463" rx="2" ry="2"/>'
            '<rect class="day" x="15" y="0" width="11" height="11" fill="#ebedf0" rx="2" ry="2"/>'
            '</svg>'
        )
        result = user_card(raw, "Jed556")
        self.assertNotIn('fill="#ebedf0"', result)
        self.assertIn(
            '<rect class="day" x="15" y="0" width="11" height="11" fill="#5e6c7c" fill-opacity="0.12" rx="2" ry="2"/>',
            result,
        )
        self.assertIn(
            '<rect class="day" x="0" y="0" width="11" height="11" fill="#40c463" rx="2" ry="2"/>',
            result,
        )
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

    @unittest.skipUnless(_find_chrome_binary(), "Chrome is required to measure SVG layout")
    def test_measurement_preserves_each_slices_icon_styles(self):
        def card(height):
            return (
                '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="10">'
                f'<style>.field svg{{display:block;height:{height}px}}</style>'
                '<foreignObject width="100%" height="100%">'
                '<div xmlns="http://www.w3.org/1999/xhtml" class="items-wrapper">'
                '<div class="field"><svg xmlns="http://www.w3.org/2000/svg" height="10"/></div>'
                '</div><div xmlns="http://www.w3.org/1999/xhtml" id="metrics-end"></div>'
                '</foreignObject></svg>'
            )

        heights = _measure_slice_heights({"one.svg": card(16), "two.svg": card(32)})
        self.assertEqual(heights, {"one.svg": 18, "two.svg": 34})

    @patch("update_profile_cards._find_chrome_binary", return_value=None)
    def test_sizing_without_chrome_keeps_headers_and_anilist_rows_consistent(self, _chrome):
        from xml.etree import ElementTree

        def card(body=""):
            return f'<svg height="999"><foreignObject>{body}</foreignObject></svg>'

        def media(title):
            return card(
                f'<div class="about"><div class="name">{title}</div>'
                '<div class="description">First line  \n  \nMore &amp; more</div></div>'
            )

        result = _size_slices({
            "steam.svg": card(), "anilist.svg": card(), "music.svg": card(),
            "anilist-characters.svg": card('<div class="characters"></div>'),
            "anilist-favorite-anime.svg": media("Short"),
            "anilist-reading.svg": media("A longer title " * 8),
        })
        characters = ElementTree.fromstring(result["anilist-characters.svg"])
        self.assertEqual(characters.get("height"), "109")
        self.assertIn("padding-bottom: 9px", characters.findtext("style"))
        for name, expected in (("steam.svg", "83"), ("anilist.svg", "83"), ("music.svg", "60")):
            self.assertEqual(ElementTree.fromstring(result[name]).get("height"), expected)
        for name in ("anilist-favorite-anime.svg", "anilist-reading.svg"):
            svg = ElementTree.fromstring(result[name])
            self.assertEqual(svg.get("height"), "122")
            self.assertIn("height: 82px", svg.findtext("style"))
            self.assertIn("-webkit-line-clamp: 1", svg.findtext("style"))
            self.assertEqual(svg.findtext('.//div[@class="summary"]/div'), "First line\n\nMore & more")

    def test_split_anilist_card_produces_valid_slices_for_all_sections(self):
        from xml.etree import ElementTree

        def block(heading, extra):
            return (
                '<div class="anilist">'
                f'<h2 class="field">{ICON}{heading}</h2>'
                f'<div class="medias">{extra}</div>'
                '</div>'
            )

        card = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="710">'
            '<defs><style/></defs>'
            '<style>svg{font-size:14px;}</style>'
            '<foreignObject x="0" y="0" width="100%" height="100%">'
            '<div xmlns="http://www.w3.org/1999/xhtml" class="items-wrapper"><section>'
            f'<h2 class="field">{ICON}AniList</h2>'
            '<div class="row fill-width"><section><div class="field">Favorite genres: Action</div></section></div>'
            '<div class="row"><section><div class="field">10 minutes watched</div></section></div>'
            '<div class="row fill-width"><section>'
            + block("Favorite Anime", '<div class="media"><div class="name">FavA</div></div>')
            + block("Currently Watching", '<div class="media"><div class="name">WatchB</div></div>')
            + block("Favorite Manga", '<div class="media"><div class="name">FavM</div></div>')
            + block("Currently Reading", '<div class="media"><div class="name">ReadR</div></div>')
            + block("Favorite Characters", '<div class="characters"><span>CharC</span></div>')
            + '</section></div>'
            '</section></div>'
            '</foreignObject></svg>'
        )

        expected_heights = {
            "anilist.svg": 72,
            "anilist-favorite-anime.svg": 130,
            "anilist-watching.svg": 128,
            "anilist-favorite-manga.svg": 132,
            "anilist-reading.svg": 129,
            "anilist-characters.svg": 99,
        }
        slices = split_anilist_card(card, measure_heights=lambda _s: expected_heights)
        self.assertEqual(set(slices.keys()), set(expected_heights.keys()))

        expected_markers = {
            "anilist.svg": ("Favorite genres: Action", "FavA"),
            "anilist-favorite-anime.svg": ("FavA", "WatchB"),
            "anilist-watching.svg": ("WatchB", "FavM"),
            "anilist-favorite-manga.svg": ("FavM", "ReadR"),
            "anilist-reading.svg": ("ReadR", "CharC"),
            "anilist-characters.svg": ("CharC", "ReadR"),
        }
        for filename, content in slices.items():
            with self.subTest(slice=filename):
                ElementTree.fromstring(content)
                self.assertIn(f'height="{expected_heights[filename]}"', content)
                present, absent = expected_markers[filename]
                self.assertIn(present, content)
                self.assertNotIn(absent, content)

        # update_cards writes all 6 sliced files when rendering a real AniList card
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory)
            renders = profile / "renders"
            renders.mkdir()
            (renders / "anilist.svg").write_text(card, encoding="utf-8")
            with patch("update_profile_cards.split_anilist_card", return_value=slices):
                update_cards(renders, profile)
            for filename in expected_heights:
                self.assertTrue((profile / filename).is_file(), f"Missing {filename}")

    def test_split_music_card_produces_valid_slices_with_embedded_urls(self):
        from xml.etree import ElementTree

        def track_html(title, artist):
            return (
                '<div class="track">'
                '<img src="data:image/jpg;base64,AAA" width="32" height="32" alt="" />'
                '<div class="infos">'
                f'<div class="name">{title}</div>'
                f'<div class="artist">{artist}</div>'
                '</div></div>'
            )

        card = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="182">'
            '<defs><style/></defs>'
            '<style>svg{font-size:14px;}</style>'
            '<foreignObject x="0" y="0" width="100%" height="100%">'
            '<div xmlns="http://www.w3.org/1999/xhtml" class="items-wrapper"><section>'
            f'<h2 class="field">{ICON}Recently Played</h2>'
            '<div class="row fill-width"><section>'
            f'<div class="field">{ICON}From BitChord</div>'
            '<div class="tracklist">'
            + track_html("Song One", "Artist A")
            + track_html("Song Two", "Artist B")
            + track_html("Song Three", "Artist C")
            + '</div></section></div></section></div></foreignObject></svg>'
        )

        expected_urls = [
            "https://music.youtube.com/watch?v=id--1",
            "https://music.youtube.com/watch?v=id_2",
            "https://music.youtube.com/watch?v=id_3",
        ]
        expected_heights = {
            "music.svg": 54,
            "music-track-1.svg": 36,
            "music-track-2.svg": 36,
            "music-track-3.svg": 33,
        }
        slices = split_music_card(
            card,
            measure_heights=lambda _s: expected_heights,
            url_resolver=lambda tracks, _p, _c: expected_urls,
        )
        self.assertEqual(set(slices.keys()), set(expected_heights.keys()))
        for name, content in slices.items():
            expected = expected_heights[name] + (2.5 if name == "music-track-3.svg" else 0)
            self.assertEqual(float(ElementTree.fromstring(content).get("height")), expected)
        self.assertIn("From BitChord", slices["music.svg"])
        self.assertNotIn("Song One", slices["music.svg"])
        self.assertIn("<!-- music-url: https://music.youtube.com/watch?v=id%2D%2D1 -->", slices["music-track-1.svg"])
        self.assertIn("Song Two", slices["music-track-2.svg"])
        self.assertNotIn("Song One", slices["music-track-2.svg"])
        self.assertIn("Song Three", slices["music-track-3.svg"])

    @patch("update_profile_cards._find_chrome_binary", return_value=None)
    def test_music_keeps_equal_track_padding_and_extends_only_the_last_canvas(self, _chrome):
        from xml.etree import ElementTree

        track = (
            '<div class="track"><div class="name">Song</div>'
            '<div class="artist">Artist</div></div>'
        )
        for count in (1, 3):
            with self.subTest(count=count):
                card = (
                    '<svg width="480" height="182"><foreignObject>'
                    f'<div class="tracklist">{track * count}</div></foreignObject></svg>'
                )
                slices = split_music_card(card, url_resolver=lambda *_: ["https://example.org"] * count)
                for index in range(1, count + 1):
                    svg = ElementTree.fromstring(slices[f"music-track-{index}.svg"])
                    self.assertEqual(svg.get("height"), "43.5" if index == count else "41")
                    self.assertIn("padding: 3.5px 0", svg.findtext("style"))
                    self.assertIn(".track { margin-bottom: 0; }", svg.findtext("style"))

    def test_ytm_history_matching_and_sapisid_hash(self):
        auth = _sapisid_hash("secret123", timestamp=1700000000)
        self.assertTrue(auth.startswith("SAPISIDHASH 1700000000_"))
        self.assertEqual(len(auth.split("_")[1]), 40)

        payload = {
            "contents": [
                {
                    "musicResponsiveListItemRenderer": {
                        "playlistItemData": {"videoId": "abc123"},
                        "flexColumns": [
                            {"musicResponsiveListItemFlexColumnRenderer": {"text": {"runs": [{"text": "MAGIC"}]}}},
                            {
                                "musicResponsiveListItemFlexColumnRenderer": {
                                    "text": {"runs": [{"text": "Song • Ado • Single"}]}
                                }
                            },
                        ],
                    }
                }
            ]
        }
        items = _extract_ytm_items(payload)
        self.assertEqual(items, [("MAGIC", "Ado", "abc123")])

        urls = resolve_music_track_urls(
            [("MAGIC", "Ado"), ("Unknown Track", "Nobody")],
            provider="youtube",
            youtube_cookie="SAPISID=secret123",
            history_fetcher=lambda _c: items,
            search_fetcher=lambda _t, _a: None,
        )
        self.assertEqual(
            urls,
            [
                "https://music.youtube.com/watch?v=abc123",
                "https://music.youtube.com/search?q=Unknown+Track+Nobody",
            ],
        )

    def test_split_steam_card_produces_valid_slices_with_embedded_appids(self):
        from xml.etree import ElementTree

        def game_block(heading, game_title, ach_title):
            return (
                '<div class="games">'
                f'<h2 class="field">{ICON}{heading}</h2>'
                '<div class="medias"><div class="media">'
                '<img src="data:image/jpg;base64,AAA" alt="" />'
                '<div class="about">'
                f'<div class="name">{game_title}</div>'
                '<div class="achievements"><div class="achievement">'
                f'<div><div class="name"><div>{ach_title}</div></div></div>'
                '</div></div>'
                '</div></div></div></div>'
            )

        card = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="395">'
            '<defs><style/></defs>'
            '<style>svg{font-size:14px;}</style>'
            '<foreignObject x="0" y="0" width="100%" height="100%">'
            '<div xmlns="http://www.w3.org/1999/xhtml" class="items-wrapper">'
            '<section class="steam">'
            f'<h2 class="field">{ICON}Steam</h2>'
            '<div class="row"><section><div class="field">'
            f'{ICON}JΞD556'
            '</div></section></div>'
            + game_block("Most Played", "Forza Horizon 4", "Tortoise and the Hare")
            + game_block("Recently Played", "Crash Bandicoot™ N. Sane Trilogy", "C3 | Fruit Fighter")
            + '</section></div></foreignObject></svg>'
        )

        seen_names = []

        def fake_resolver(names, _tok, _uid):
            seen_names.extend(names)
            return ["1293830", "731490"]

        expected_heights = {
            "steam.svg": 82,
            "steam-most-played.svg": 158,
            "steam-recently-played.svg": 160,
        }
        slices = split_steam_card(
            card,
            measure_heights=lambda _s: expected_heights,
            appid_resolver=fake_resolver,
        )
        self.assertEqual(seen_names, ["Forza Horizon 4", "Crash Bandicoot™ N. Sane Trilogy"])
        self.assertEqual(set(slices.keys()), set(expected_heights.keys()))
        for name, content in slices.items():
            ElementTree.fromstring(content)
            self.assertIn(f'height="{expected_heights[name]}"', content)
        self.assertIn("JΞD556", slices["steam.svg"])
        self.assertNotIn("Forza Horizon 4", slices["steam.svg"])
        self.assertIn('<section class="steam">', slices["steam-most-played.svg"])
        self.assertIn("<!-- steam-appid: 1293830 -->", slices["steam-most-played.svg"])
        self.assertNotIn("Crash Bandicoot", slices["steam-most-played.svg"])
        self.assertIn('<section class="steam">', slices["steam-recently-played.svg"])
        self.assertIn("<!-- steam-appid: 731490 -->", slices["steam-recently-played.svg"])
        self.assertIn(".achievement img { height: 100%; width: auto;", slices["steam-recently-played.svg"])
        self.assertIn(".steam .games { padding-bottom: 7px; }", slices["steam-recently-played.svg"])
        self.assertNotIn(".steam .games { padding-bottom:", slices["steam-most-played.svg"])

        single_card = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="240">'
            '<defs><style/></defs>'
            '<style>svg{font-size:14px;}</style>'
            '<foreignObject x="0" y="0" width="100%" height="100%">'
            '<div xmlns="http://www.w3.org/1999/xhtml" class="items-wrapper">'
            '<section class="steam">'
            f'<h2 class="field">{ICON}Steam</h2>'
            '<div class="row"><section><div class="field">'
            f'{ICON}JΞD556'
            '</div></section></div>'
            + game_block("Most Played", "Forza Horizon 4", "Tortoise and the Hare")
            + '</section></div></foreignObject></svg>'
        )
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory)
            renders = profile / "renders"
            renders.mkdir()
            (profile / "steam-recently-played.svg").write_text("<svg/>", encoding="utf-8")
            (renders / "steam.svg").write_text(single_card, encoding="utf-8")
            single_slices = split_steam_card(
                single_card, measure_heights=lambda _: expected_heights,
                appid_resolver=lambda *_: ["1293830"],
            )
            self.assertIn(".steam .games { padding-bottom: 7px; }", single_slices["steam-most-played.svg"])
            with patch("update_profile_cards.split_steam_card", return_value=single_slices):
                update_cards(renders, profile, steam_token="tok", steam_user_id="123")
            self.assertTrue((profile / "steam.svg").is_file())
            self.assertTrue((profile / "steam-most-played.svg").is_file())
            self.assertFalse((profile / "steam-recently-played.svg").exists())

    def test_resolve_steam_appids_prefers_player_games_and_falls_back_to_store(self):
        store_calls = []

        def fake_player(_tok, _uid):
            return [
                ("Forza Horizon 4", "1293830"),
                ("Crash Bandicoot N. Sane Trilogy", "731490"),
            ]

        def fake_store(name):
            store_calls.append(name)
            return "999999" if name == "Unknown Game" else None

        result = resolve_steam_appids(
            ["Forza Horizon 4", "Crash Bandicoot™ N. Sane Trilogy", "Unknown Game"],
            steam_token="tok",
            steam_user_id="76561198000000000",
            player_games_fetcher=fake_player,
            store_search_fetcher=fake_store,
        )
        self.assertEqual(result, ["1293830", "731490", "999999"])
        self.assertEqual(store_calls, ["Unknown Game"])

    @patch("update_profile_cards.urllib.request.urlopen")
    def test_steam_fills_empty_achievement_descriptions_before_measuring(self, urlopen):
        import json

        achievements = [
            {"name": "C3 | Accept No Substitutes", "description": "Shoot the Imposter", "hidden": True},
            {"name": "A & B", "description": "Find <A> & <B>"},
            {"name": "Existing", "description": "Ignored"},
            {"name": "Invalid", "description": "Invalid\x00XML"},
        ]
        query = {
            "queryKey": ["achievements", 731490, "schema_v2"],
            "state": {"data": {"groups": [{"achievements": achievements}]}},
        }
        context = {"queryData": json.dumps({"queries": [query]})}
        payload = json.dumps({"renderContext": context})
        urlopen.return_value.__enter__.return_value.read.return_value = (
            f'<script type="application/json" id="valve-ssr-data">{payload}</script>'.encode()
        )

        def achievement(name, description=""):
            return (
                f'<div class="achievement"><div class="name"><div>{name}</div>'
                '<div class="unlocked">26 Dec 2026</div></div>'
                f'<div class="description">{description}</div></div>'
            )

        card = (
            '<svg width="480" height="395"><div class="games">'
            f'{HEADING}<div class="about"><div class="name">Crash Bandicoot</div>'
            + achievement("C3 | Accept No Substitutes")
            + achievement("A &amp; B", " ")
            + achievement("Existing", "Keep")
            + achievement("Invalid")
            + '</div></div></svg>'
        )

        def measure(slices):
            recent = slices["steam-recently-played.svg"]
            self.assertIn(achievement("C3 | Accept No Substitutes", "Shoot the Imposter"), recent)
            self.assertIn(achievement("A &amp; B", "Find &lt;A&gt; &amp; &lt;B&gt;"), recent)
            self.assertIn(achievement("Existing", "Keep"), recent)
            self.assertIn(achievement("Invalid"), recent)
            return {name: 150 for name in slices}

        split_steam_card(card, measure_heights=measure, appid_resolver=lambda *_: ["731490"])
        urlopen.assert_called_once_with("https://steamcommunity.com/achievements/731490?l=english", timeout=10)

    @patch("update_profile_cards.urllib.request.urlopen")
    def test_steam_description_lookup_is_optional(self, urlopen):
        from update_profile_cards import _fill_steam_achievement_descriptions as fill

        card = '<div class="name"><div>Example</div></div><div class="description"></div>'
        complete = card.replace('description">', 'description">Keep')
        self.assertEqual(fill(complete, "731490"), complete)
        self.assertEqual(fill(card, None), card)
        urlopen.assert_not_called()
        for page in (b"", b'<script id="valve-ssr-data">bad</script>', b'<script id="valve-ssr-data">{}</script>'):
            urlopen.return_value.__enter__.return_value.read.return_value = page
            self.assertEqual(fill(card, "731490"), card)
        urlopen.side_effect = TimeoutError
        self.assertEqual(fill(card, "731490"), card)


if __name__ == "__main__":
    unittest.main()
