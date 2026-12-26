"""Prepare the cards rendered by lowlighter/metrics before publishing them."""

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from textwrap import dedent
from urllib.parse import quote, quote_plus
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from update_repository_card import validated_card


# BitChord's logo-mark.svg and the Steam, AniList and WakaTime marks from
# https://github.com/simple-icons/simple-icons/tree/develop/icons
ICONS = Path(__file__).resolve().parents[1] / "icons"
PROFILE = Path(__file__).resolve().parents[2] / "profile"
BRANDS = {"steam": "Steam", "anilist": "AniList", "wakatime": "WakaTime", "music": "From "}
STEAM_HEADINGS = {"most played": "most-played", "recently played": "history"}
STEAM_ACHIEVEMENT_ELLIPSIS = re.compile(
    r'(?:\r?\n)?[ \t]*<div class="achievement">\s*<div>\s*'
    r'<div class="description ellipsis">[^<]+</div>\s*'
    r'</div>\s*</div>',
    re.DOTALL,
)
# Reuse the original 16px field icons. The first Steam detail is the player's name.
ANILIST_HEADINGS = {
    "favorites animes": ("anilist", "div", r"\bminutes? watched$"),
    "favorite anime": ("anilist", "div", r"\bminutes? watched$"),
    "favorites mangas": ("anilist", "div", r"\bchapters? read$"),
    "favorite manga": ("anilist", "div", r"\bchapters? read$"),
    "favorites characters": ("steam", "div", r".+"),
    "favorite characters": ("steam", "div", r".+"),
    "currently watching": ("music", "h2", r"^recently played$"),
    "currently reading": ("repositories", "div", r"\bwatchers?$"),
}
ANILIST_SLICES = {
    "favorite anime": "anilist-favorite-anime.svg",
    "currently watching": "anilist-watching.svg",
    "favorite manga": "anilist-favorite-manga.svg",
    "currently reading": "anilist-reading.svg",
    "favorite characters": "anilist-characters.svg",
}
STEAM_SLICES = {
    "most played": "steam-most-played.svg",
    "recently played": "steam-recently-played.svg",
}
# At the native 480px width, leave 24px from the last icon to the next
# section's heading icon. The README adds the same line break in both columns.
SECTION_GAP = 24
# Right headings start 11px down. The last character and achievement already
# have 4px and 6px of clearance respectively, including the measurement inset.
CHARACTER_PADDING = SECTION_GAP - 11 - 4
STEAM_PADDING = SECTION_GAP - 11 - 6
# Top-aligned headers keep the heading in place when a phone's text line
# is taller than the image. Put the desktop baseline space inside the SVG.
HEADER_PADDING = 7
STEAM_SLICE_SPACING_CSS = ".steam .games h2 { margin-top: 0; } .steam .media { margin-bottom: 0; }"
STEAM_LAST_SLICE_CSS = STEAM_SLICE_SPACING_CSS + f" .steam .games {{ padding-bottom: {STEAM_PADDING}px; }}"
STEAM_GAMES_OPEN = re.compile(r'<div class="games">')
STEAM_GAME_NAME = re.compile(r'<div class="about">\s*<div class="name">(.*?)</div>', re.DOTALL)
STEAM_APPID_COMMENT = re.compile(r"<!--\s*steam-appid:\s*(\d+)\s*-->")
SLICE_SPACING_CSS = "div.anilist { margin-top: 0; } .anilist h2 { margin-top: 4px; }"
BITCHORD_URL = "https://bitchord.kushagrasingh.in/"
# With the 2px added during measurement, each pair of covers is 9px apart.
MUSIC_SLICE_SPACING_CSS = ".tracklist { margin-top: 0; padding: 3.5px 0; } .track { margin-bottom: 0; }"
# Extend only the final canvas from 5.5px of clearance to the 8px above the avatar.
MUSIC_BOTTOM_INSET = 2.5
MUSIC_URL_COMMENT = re.compile(r"<!--\s*music-url:\s*(\S+)\s*-->")
MUSIC_TRACKLIST_OPEN = re.compile(r'<div class="tracklist">')
MUSIC_TRACK_OPEN = re.compile(r'<div class="track">')
MUSIC_TRACK_NAME = re.compile(r'<div class="name">(.*?)</div>', re.DOTALL)
MUSIC_TRACK_ARTIST = re.compile(r'<div class="artist">(.*?)</div>', re.DOTALL)
YTM_ORIGIN = "https://music.youtube.com"
YTM_CLIENT_CONTEXT = {
    "client": {
        "clientName": "WEB_REMIX",
        "clientVersion": "1.20250101.01.00",
        "hl": "en",
        "gl": "US",
    }
}
ROOT_SVG_OPEN = re.compile(r"<svg\b[^>]*>", re.DOTALL)
DIV_TOKEN = re.compile(r"<div\b[^>]*>|</div>", re.IGNORECASE)
FIRST_ANILIST_ROW = re.compile(
    r'<div class="row fill-width">\s*<section>\s*(?=<div class="anilist">)',
    re.DOTALL,
)
STYLE_BLOCK = re.compile(r"<style(?:\s[^>]*)?(?<!/)>.*?</style>", re.DOTALL)
DEFS_BLOCK = re.compile(r"<defs\b[^>]*>.*?</defs>", re.DOTALL)

# Only replace an inline icon and its label. Re-serializing the whole document
# would also rewrite namespaces, embedded artwork and XHTML in foreignObject.
FIELD = re.compile(
    r'<(?P<tag>h2|div) class="field">(?P<space>\s*)'
    r'(?P<icon><svg\b(?:(?!</svg>).)*</svg>)\s*(?P<label>[^<]+?)\s*</(?P=tag)>',
    re.DOTALL,
)
CARD_HEADING_LABELS = {
    "user": {
        "community stats": "Community Stats",
    },
    "anilist": {
        "anilist": "AniList",
        "favorites animes": "Favorite Anime",
        "currently watching": "Currently Watching",
        "favorites mangas": "Favorite Manga",
        "currently reading": "Currently Reading",
        "favorites characters": "Favorite Characters",
    },
    "steam": {
        "most played": "Most Played",
        "recently played": "Recently Played",
    },
    "music": {
        "recently played": "Recently Played",
    },
}
WAKATIME_SUBHEADINGS = {
    "projects activity": "Projects Activity",
    "language activity": "Language Activity",
}
SUBHEADING = re.compile(r"<h3>(?P<space>\s*)(?P<label>[^<]+?)(?P<end>\s*)</h3>", re.DOTALL)
ROOT_SVG_HEIGHT = re.compile(r'^(\s*<svg\b[^>]*\bheight=")(\d+(?:\.\d+)?)(")', re.DOTALL)
MUSIC_TRACK = re.compile(r'<div class="track">')


def trim_music_height(content: str) -> str:
    track_count = len(MUSIC_TRACK.findall(content))
    if not track_count:
        return content
    target_height = 54 + 36 * track_count
    return ROOT_SVG_HEIGHT.sub(
        lambda m: f"{m[1]}{min(float(m[2]), target_height):g}{m[3]}",
        content,
        count=1,
    )


def rename_headings(content: str, name: str) -> str:
    labels = CARD_HEADING_LABELS.get(name)
    if labels:
        for field in reversed(list(FIELD.finditer(content))):
            label = field["label"]
            label_key = label.lower()
            if field["tag"] == "h2" and label_key in labels:
                content = content[:field.start("label")] + labels[label_key] + content[field.end("label"):]
            elif (
                name == "anilist"
                and field["tag"] == "div"
                and label_key.startswith("favorites genres:")
            ):
                fixed = "Favorite genres:" + label[len("Favorites genres:"):]
                content = content[:field.start("label")] + fixed + content[field.end("label"):]

    if name == "wakatime":
        for match in reversed(list(SUBHEADING.finditer(content))):
            label_key = match["label"].lower()
            if label_key in WAKATIME_SUBHEADINGS:
                content = (
                    content[:match.start("label")]
                    + WAKATIME_SUBHEADINGS[label_key]
                    + content[match.end("label"):]
                )

    return content


AVATAR_SIZE = "44"
CALENDAR_EMPTY_DAY = re.compile(
    r'(<rect\b[^>]*\bclass="day"[^>]*\bfill=")(?:#ebedf0|#5d758f)(")(?:\s+fill-opacity="[^"]+")?',
    re.IGNORECASE,
)
USER_HEADING = re.compile(
    r'<h1 class="field">(?P<space>\s*)'
    r'(?P<avatar><img\b[^>]*\bclass="avatar"[^>]*/>)(?P<gap>\s*)'
    r'(?:<span>(?P<name>[^<]+?)</span>|'
    r'<span class="user-identity">\s*<span>[^<]+?</span>'
    r'(?:\s*<span class="user-name">(?P<current_name>[^<]+?)</span>)?\s*</span>)'
    r'(?P<end>\s*)</h1>',
    re.DOTALL,
)


def user_card(content: str, login: str = "Jed556") -> str:
    match = USER_HEADING.search(content)
    if not match:
        raise ValueError("Expected user heading was not found")

    avatar = re.sub(r'\b(width|height)="\d+"', f'\\1="{AVATAR_SIZE}"', match["avatar"])
    login_text = escape((login or "").strip() or "Jed556")
    full_name = (match["name"] or match["current_name"] or "").strip()
    gap = match["gap"]
    child_gap = f"{gap}    " if "\n" in gap else ""

    identity = f'{child_gap}<span>{login_text}</span>'
    if full_name and full_name.lower() != login_text.lower():
        identity += f'{child_gap}<span class="user-name">{full_name}</span>'

    replacement = (
        f'<h1 class="field">{match["space"]}{avatar}{gap}'
        f'<span class="user-identity">{identity}{gap}</span>'
        f'{match["end"]}</h1>'
    )
    content = content[:match.start()] + replacement + content[match.end():]
    content = CALENDAR_EMPTY_DAY.sub(r'\g<1>#5e6c7c\g<2> fill-opacity="0.12"', content)
    return rename_headings(content, "user")


def load_icon(name: str) -> str:
    return (ICONS / f"{name}.svg").read_text(encoding="utf-8").strip()


def anilist_icon(heading: str, content: str) -> str | None:
    card, tag, pattern = ANILIST_HEADINGS[heading]
    # Other cards may not run on the AniList schedule. Use the checked-out copies.
    if card != "anilist":
        source = PROFILE / f"{card}.svg"
        if not source.is_file():
            return None
        content = source.read_text(encoding="utf-8")
    for field in FIELD.finditer(content):
        if field["tag"] == tag and re.search(pattern, field["label"], re.IGNORECASE):
            return dedent(field["space"] + field["icon"]).strip()
    return None


def brand_card(content: str, name: str, show_bitchord: str = "") -> str:
    if name == "music" and show_bitchord.strip().lower() not in {"1", "true"}:
        return trim_music_height(rename_headings(content, name))

    brand_tag = "div" if name == "music" else "h2"
    found_brand = False
    # Work backwards so each replacement keeps earlier field offsets valid.
    for field in reversed(list(FIELD.finditer(content))):
        tag, label = field["tag"], field["label"].lower()
        if tag == brand_tag and label.startswith(BRANDS[name].lower()):
            found_brand = True
            icon = load_icon("bitchord" if name == "music" else name)
        elif name == "anilist" and tag == "h2" and label in ANILIST_HEADINGS:
            icon = anilist_icon(label, content)
            if not icon:
                continue
        elif name == "steam" and tag == "h2" and label in STEAM_HEADINGS:
            icon = load_icon(STEAM_HEADINGS[label])
        elif name == "steam" and tag == "div":
            counter = re.fullmatch(r"\d[\d.,]*[km]?\s+(games?|hours? played)", label)
            if not counter:
                continue
            icon = load_icon("gamepad" if counter[1].startswith("game") else "clock")
        else:
            continue

        icon = icon.replace("\n", field["space"])
        if name == "music":
            content = content[:field.start("label")] + "From BitChord" + content[field.end("label"):]
        content = content[:field.start("icon")] + icon + content[field.end("icon"):]

    if not found_brand:
        raise ValueError(f"Expected {name} field was not found")
    if name == "steam":
        content = STEAM_ACHIEVEMENT_ELLIPSIS.sub("", content)
    result = rename_headings(content, name)
    return trim_music_height(result) if name == "music" else result


def _find_balanced_div(content: str, start: int) -> int:
    depth = 0
    for token in DIV_TOKEN.finditer(content, start):
        tag = token.group(0)
        if tag.lower() == "</div>":
            depth -= 1
            if depth == 0:
                return token.end()
        elif not tag.endswith("/>"):
            depth += 1
    raise ValueError("Unbalanced <div> in AniList SVG")


def _extract_anilist_blocks(content: str) -> tuple[str, list[tuple[str, str]]]:
    row_match = FIRST_ANILIST_ROW.search(content)
    if not row_match:
        raise ValueError("Expected AniList section container was not found")

    row_start = row_match.start()
    row_end = _find_balanced_div(content, row_start)
    row_inner = content[row_start:row_end]

    blocks: list[tuple[str, str]] = []
    search_pos = 0
    marker = '<div class="anilist">'
    while True:
        idx = row_inner.find(marker, search_pos)
        if idx == -1:
            break
        end_idx = _find_balanced_div(row_inner, idx)
        block = row_inner[idx:end_idx]
        heading = FIELD.search(block)
        if heading and heading["tag"] == "h2":
            label_key = heading["label"].strip().lower()
            filename = ANILIST_SLICES.get(label_key)
            if filename:
                blocks.append((filename, block))
        search_pos = end_idx

    if not blocks:
        raise ValueError("No AniList subsections found to split")

    header_content = content[:row_start] + content[row_end:]
    return header_content, blocks


def _find_chrome_binary() -> str | None:
    env_bin = os.getenv("CHROME_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    for path in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if Path(path).is_file():
            return path
    return None


# Keep the same line boxes on the Linux runner and in Windows/macOS image viewers.
# Each card is an independent SVG, so an extra line cannot flow into the next card.
SLICE_LINE_CSS = """h2.field { line-height: 22px; }
div.field { display: block; line-height: 19px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
div.field svg { float: left; margin-top: 1.5px; }
.fill-width div.field { letter-spacing: -0.15px; }
.row section { min-width: 0; }"""
MEDIA_LINE_CSS = """.items-wrapper .media .name, .media .infos, .media .description { line-height: 16px; }
.media .name, .media .description { overflow-wrap: anywhere; }"""
# Five 16px lines plus the 2px gap below the title. Let the viewer's font
# determine how much of that space is left for the description.
ANILIST_MEDIA_CSS = """.anilist .media { height: 82px; }
.anilist .media img { height: 100%; width: auto; aspect-ratio: 2 / 3; object-fit: cover; }
.anilist .media .about { display: flex; flex-direction: column; }
.anilist .media .name {
    display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2;
    flex: none; overflow: hidden; margin-bottom: 2px;
}
.anilist .media .infos { display: flex; flex: none; white-space: nowrap; overflow: hidden; }
.anilist .summary { flex: 1; container-type: size; overflow: hidden; }
@container (max-height: 16px) {
    .anilist .media .description { -webkit-line-clamp: 1; }
}"""
STEAM_ACHIEVEMENT_CSS = """.steam .media .achievement { display: grid; grid-template-columns: auto minmax(0, 1fr); }
.steam .media .achievement img { height: 100%; width: auto; aspect-ratio: 1; min-height: 32px; }
.steam .media .achievement .name { gap: 6px; }"""
MUSIC_LINE_CSS = """.track .name { height: auto; line-height: 18px; }
.track .artist { line-height: 14px; }"""


def _estimate_slice_height(filename: str) -> int:
    if filename in ("anilist.svg", "steam.svg"):
        return 76 + HEADER_PADDING
    if filename == "anilist-characters.svg":
        return 100 + CHARACTER_PADDING
    if filename == "music.svg":
        return 60
    if filename.startswith("music-track-"):
        return 41
    if filename.startswith("steam-"):
        return 186
    return 122


def _measure_card_heights(slices: dict[str, str]) -> dict[str, int]:
    chrome = _find_chrome_binary()
    if not chrome:
        return {}

    # Parse the actual SVG, including its XHTML, with a separate style scope per
    # image. Rewriting svg selectors for HTML also changes nested icon sizing.
    payload = json.dumps(slices).replace("<", r"\u003c")
    html_doc = """<!doctype html><meta charset="utf-8">
        <meta http-equiv="Content-Security-Policy"
              content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'nonce-measure'">
        <pre id="out"></pre>
        <script nonce="measure">
        const slices = """ + payload + """;
        const heights = {};
        const parser = new DOMParser();
        for (const [name, source] of Object.entries(slices)) {
            const svg = parser.parseFromString(source, 'image/svg+xml').documentElement;
            const host = document.body.appendChild(document.createElement('div'));
            host.attachShadow({mode: 'closed'}).appendChild(svg);
            const frame = svg.querySelector('foreignObject');
            const end = svg.querySelector('#metrics-end') || svg.querySelector('.items-wrapper');
            if (frame && end) {
                const height = () => end.getBoundingClientRect().bottom - frame.getBoundingClientRect().top;
                let measured = height();
                // Leave room for differences in wrapping across system fonts.
                if (svg.querySelector('.steam .media')) {
                    svg.style.width = svg.getBoundingClientRect().width * 0.96 + 'px';
                    measured = Math.max(measured, height());
                }
                heights[name] = Math.ceil(measured) + 2;
            }
            host.remove();
        }
        document.getElementById('out').textContent = 'SLICE_HEIGHTS=' + JSON.stringify(heights);
        </script>"""

    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            html_path = tmp_dir / "measure.html"
            profile_dir = tmp_dir / "profile"
            html_path.write_text(html_doc, encoding="utf-8")
            proc = subprocess.run(
                [
                    chrome,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-sandbox",
                    f"--user-data-dir={profile_dir}",
                    "--dump-dom",
                    html_path.as_uri(),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
                check=False,
            )
            match = re.search(r"SLICE_HEIGHTS=(\{[^<]+\})", proc.stdout)
            if match:
                parsed = json.loads(match.group(1))
                return {name: int(height) for name, height in parsed.items() if height}
    except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
        pass

    return {}


def _measure_slice_heights(slices: dict[str, str]) -> dict[str, int]:
    measured = _measure_card_heights(slices)
    return {name: measured.get(name, _estimate_slice_height(name)) for name in slices}


def _set_root_svg_height(svg_content: str, height: float) -> str:
    return ROOT_SVG_HEIGHT.sub(lambda m: f"{m[1]}{height}{m[3]}", svg_content, count=1)


def _size_slices(
    slices: dict[str, str], measure_heights=None, *, bottom_inset: float = 0,
) -> dict[str, str]:
    styled = {}
    for filename, content in slices.items():
        css = SLICE_LINE_CSS
        if filename in ("anilist.svg", "steam.svg"):
            css += f"\n.items-wrapper {{ padding-bottom: {HEADER_PADDING}px; }}"
        elif filename == "anilist-characters.svg":
            css += f"\n.anilist .characters {{ padding-bottom: {CHARACTER_PADDING}px; }}"
        elif filename.startswith("anilist-") and '<div class="about">' in content:
            css += "\n" + MEDIA_LINE_CSS + "\n" + ANILIST_MEDIA_CSS
            # AniList descriptions may contain blank lines padded with spaces.
            content = re.sub(r"[ \t]+(?=\r?\n)", "", content)
            content = re.sub(
                r'<div class="description">.*?</div>',
                r'<div class="summary">\g<0></div>',
                content,
                flags=re.DOTALL,
            )
        elif filename.startswith("steam-"):
            css += "\n" + MEDIA_LINE_CSS + "\n" + STEAM_ACHIEVEMENT_CSS
        elif filename.startswith("music-track-"):
            css += "\n" + MUSIC_LINE_CSS
        elif filename == "music.svg":
            css += "\n.items-wrapper { padding-bottom: 5px; }"
        styled[filename] = content.replace("<foreignObject", f"<style>{css}</style>\n    <foreignObject", 1)

    heights = (measure_heights or _measure_slice_heights)(styled)
    last = next(reversed(styled), None)
    result = {}
    for filename, content in styled.items():
        height = heights[filename] + (bottom_inset if filename == last else 0)
        sized = _set_root_svg_height(content, height)
        ElementTree.fromstring(sized)
        result[filename] = sized
    return result


def split_anilist_card(content: str, measure_heights=None) -> dict[str, str]:
    header_content, blocks = _extract_anilist_blocks(content)
    open_match = ROOT_SVG_OPEN.search(content)
    if not open_match:
        raise ValueError("Missing root <svg> tag in AniList card")
    svg_open = open_match.group(0)
    defs_match = DEFS_BLOCK.search(content)
    defs_part = f"\n    {defs_match.group(0)}" if defs_match else ""
    styles_part = "".join(f"\n    {s}" for s in STYLE_BLOCK.findall(content))

    slices: dict[str, str] = {"anilist.svg": header_content}
    for filename, block in blocks:
        slices[filename] = (
            f"{svg_open}{defs_part}{styles_part}\n"
            f"    <style>{SLICE_SPACING_CSS}</style>\n"
            '    <foreignObject x="0" y="0" width="100%" height="100%">\n'
            '        <div xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" class="items-wrapper">\n'
            "            <section>\n"
            '                <div class="row fill-width">\n'
            "                    <section>\n"
            f"                        {block}\n"
            "                    </section>\n"
            "                </div>\n"
            "            </section>\n"
            "        </div>\n"
            '        <div xmlns="http://www.w3.org/1999/xhtml" id="metrics-end"></div>\n'
            "    </foreignObject>\n"
            "</svg>\n"
        )

    return _size_slices(slices, measure_heights)


def _strip_tags_and_unescape(raw: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", raw))).strip()


def _extract_music_tracks(content: str) -> tuple[str, list[tuple[str, str, str]]]:
    tl_match = MUSIC_TRACKLIST_OPEN.search(content)
    if not tl_match:
        raise ValueError("Expected music tracklist container was not found")

    tl_start = tl_match.start()
    tl_end = _find_balanced_div(content, tl_start)
    tl_inner = content[tl_start:tl_end]

    tracks: list[tuple[str, str, str]] = []
    pos = 0
    while True:
        tr_match = MUSIC_TRACK_OPEN.search(tl_inner, pos)
        if not tr_match:
            break
        tr_start = tr_match.start()
        tr_end = _find_balanced_div(tl_inner, tr_start)
        block = tl_inner[tr_start:tr_end]
        name_m = MUSIC_TRACK_NAME.search(block)
        artist_m = MUSIC_TRACK_ARTIST.search(block)
        title = _strip_tags_and_unescape(name_m.group(1)) if name_m else ""
        artist = _strip_tags_and_unescape(artist_m.group(1)) if artist_m else ""
        tracks.append((block, title, artist))
        pos = tr_end

    if not tracks:
        raise ValueError("No music tracks found to split")

    header_content = content[:tl_start] + content[tl_end:]
    return header_content, tracks


def _parse_cookie_value(cookie: str, names: tuple[str, ...]) -> str | None:
    parts: dict[str, str] = {}
    for item in (cookie or "").split(";"):
        if "=" not in item:
            continue
        k, v = item.split("=", 1)
        parts[k.strip()] = v.strip()
    for name in names:
        if parts.get(name):
            return parts[name]
    return None


def _sapisid_hash(
    sapisid: str,
    origin: str = YTM_ORIGIN,
    timestamp: int | None = None,
) -> str:
    ts = int(time.time()) if timestamp is None else int(timestamp)
    digest = hashlib.sha1(f"{ts} {sapisid} {origin}".encode("utf-8")).hexdigest()
    return f"SAPISIDHASH {ts}_{digest}"


def _extract_runs_text(col: dict) -> str:
    renderer = col.get("musicResponsiveListItemFlexColumnRenderer") or {}
    runs = (renderer.get("text") or {}).get("runs") or []
    return "".join(str(r.get("text", "")) for r in runs).strip()


def _extract_ytm_items(payload: object) -> list[tuple[str, str, str]]:
    items: list[tuple[str, str, str]] = []
    media_labels = {"song", "video", "episode", "podcast", "single", "album"}

    def walk(node: object) -> None:
        if isinstance(node, dict):
            renderer = node.get("musicResponsiveListItemRenderer")
            if isinstance(renderer, dict):
                video_id = (renderer.get("playlistItemData") or {}).get("videoId")
                if not video_id:
                    play_btn = (
                        ((renderer.get("overlay") or {}).get("musicItemThumbnailOverlayRenderer") or {})
                        .get("content", {})
                        .get("musicPlayButtonRenderer", {})
                    )
                    video_id = (
                        (play_btn.get("playNavigationEndpoint") or {})
                        .get("watchEndpoint", {})
                        .get("videoId")
                    )
                cols = renderer.get("flexColumns") or []
                if not video_id and cols:
                    first_runs = (
                        (cols[0].get("musicResponsiveListItemFlexColumnRenderer") or {})
                        .get("text", {})
                        .get("runs")
                        or []
                    )
                    for run in first_runs:
                        vid = (
                            (run.get("navigationEndpoint") or {})
                            .get("watchEndpoint", {})
                            .get("videoId")
                        )
                        if vid:
                            video_id = vid
                            break
                title = _extract_runs_text(cols[0]) if len(cols) >= 1 else ""
                raw_sub = _extract_runs_text(cols[1]) if len(cols) >= 2 else ""
                sub_parts = [p.strip() for p in raw_sub.split("•") if p.strip()]
                if sub_parts and sub_parts[0].lower() in media_labels and len(sub_parts) > 1:
                    artist = sub_parts[1]
                else:
                    artist = sub_parts[0] if sub_parts else ""
                if video_id and title:
                    items.append((title, artist, str(video_id)))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for entry in node:
                walk(entry)

    walk(payload)
    return items


def _fetch_ytm_history(cookie: str, timeout: float = 10.0) -> list[tuple[str, str, str]]:
    if not cookie or not cookie.strip():
        return []
    sapisid = _parse_cookie_value(cookie, ("SAPISID", "__Secure-3PAPISID", "__Secure-1PAPISID"))
    headers = {
        "Content-Type": "application/json",
        "Origin": YTM_ORIGIN,
        "Referer": f"{YTM_ORIGIN}/history",
        "Cookie": cookie.strip(),
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
    }
    if sapisid:
        headers["Authorization"] = _sapisid_hash(sapisid)
    body = json.dumps({"context": YTM_CLIENT_CONTEXT, "browseId": "FEmusic_history"}).encode("utf-8")
    req = urllib.request.Request(
        f"{YTM_ORIGIN}/youtubei/v1/browse?prettyPrint=false",
        data=body,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return _extract_ytm_items(json.loads(resp.read().decode("utf-8", errors="replace")))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return []


def _search_ytm_video_id(title: str, artist: str, timeout: float = 10.0) -> str | None:
    query = f"{title} {artist}".strip()
    if not query:
        return None
    headers = {
        "Content-Type": "application/json",
        "Origin": YTM_ORIGIN,
        "Referer": f"{YTM_ORIGIN}/",
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
    }
    # params selects the "Songs" filter in YouTube Music search.
    body = json.dumps(
        {
            "context": YTM_CLIENT_CONTEXT,
            "query": query,
            "params": "EgWKAQIIAWoKEAkQBRAKEAMQBA%3D%3D",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{YTM_ORIGIN}/youtubei/v1/search?prettyPrint=false",
        data=body,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            results = _extract_ytm_items(json.loads(resp.read().decode("utf-8", errors="replace")))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return None
    if not results:
        return None
    nt, na = _norm_music_key(title), _norm_music_key(artist)
    for r_title, r_artist, vid in results:
        if _norm_music_key(r_title) == nt and (not na or na in _norm_music_key(r_artist)):
            return vid
    return results[0][2]


def _norm_music_key(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text or "").casefold()).strip()


def fallback_track_url(title: str, artist: str, provider: str = "youtube") -> str:
    q = quote_plus(f"{title} {artist}".strip())
    prov = (provider or "youtube").strip().lower()
    if prov == "spotify":
        return f"https://open.spotify.com/search/{q}" if q else "https://open.spotify.com"
    if prov == "lastfm":
        return f"https://www.last.fm/search/tracks?q={q}" if q else "https://www.last.fm"
    if prov == "apple":
        return f"https://music.apple.com/search?term={q}" if q else "https://music.apple.com"
    return f"https://music.youtube.com/search?q={q}" if q else YTM_ORIGIN


def resolve_music_track_urls(
    tracks: list[tuple[str, str]],
    provider: str = "youtube",
    youtube_cookie: str = "",
    history_fetcher=None,
    search_fetcher=None,
) -> list[str]:
    prov = (provider or "youtube").strip().lower()
    if prov != "youtube":
        return [fallback_track_url(t, a, prov) for t, a in tracks]

    h_fetch = _fetch_ytm_history if history_fetcher is None else history_fetcher
    s_fetch = _search_ytm_video_id if search_fetcher is None else search_fetcher
    history = h_fetch(youtube_cookie) if youtube_cookie else []

    by_pair: dict[tuple[str, str], str] = {}
    by_title: dict[str, str] = {}
    for h_title, h_artist, vid in history:
        nt, na = _norm_music_key(h_title), _norm_music_key(h_artist)
        by_pair.setdefault((nt, na), vid)
        by_title.setdefault(nt, vid)

    urls: list[str] = []
    for title, artist in tracks:
        nt, na = _norm_music_key(title), _norm_music_key(artist)
        vid = by_pair.get((nt, na)) or by_title.get(nt)
        if not vid:
            vid = s_fetch(title, artist)
        if vid:
            urls.append(f"{YTM_ORIGIN}/watch?v={vid}")
        else:
            urls.append(fallback_track_url(title, artist, prov))
    return urls


def split_music_card(
    content: str,
    provider: str = "youtube",
    youtube_cookie: str = "",
    measure_heights=None,
    url_resolver=None,
) -> dict[str, str]:
    header_content, tracks = _extract_music_tracks(content)
    open_match = ROOT_SVG_OPEN.search(content)
    if not open_match:
        raise ValueError("Missing root <svg> tag in music card")
    svg_open = open_match.group(0)
    defs_match = DEFS_BLOCK.search(content)
    defs_part = f"\n    {defs_match.group(0)}" if defs_match else ""
    styles_part = "".join(f"\n    {s}" for s in STYLE_BLOCK.findall(content))

    resolver = resolve_music_track_urls if url_resolver is None else url_resolver
    track_pairs = [(title, artist) for _, title, artist in tracks]
    urls = resolver(track_pairs, provider, youtube_cookie)

    slices: dict[str, str] = {"music.svg": header_content}
    for idx, ((block, _title, _artist), url) in enumerate(zip(tracks, urls), start=1):
        filename = f"music-track-{idx}.svg"
        safe_url = url.replace("--", "%2D%2D")
        slices[filename] = (
            f"{svg_open}{defs_part}{styles_part}\n"
            f"    <style>{MUSIC_SLICE_SPACING_CSS}</style>\n"
            f"    <!-- music-url: {safe_url} -->\n"
            '    <foreignObject x="0" y="0" width="100%" height="100%">\n'
            '        <div xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" class="items-wrapper">\n'
            "            <section>\n"
            '                <div class="row fill-width">\n'
            "                    <section>\n"
            '                        <div class="tracklist">\n'
            f"                            {block}\n"
            "                        </div>\n"
            "                    </section>\n"
            "                </div>\n"
            "            </section>\n"
            "        </div>\n"
            '        <div xmlns="http://www.w3.org/1999/xhtml" id="metrics-end"></div>\n'
            "    </foreignObject>\n"
            "</svg>\n"
        )

    return _size_slices(slices, measure_heights, bottom_inset=MUSIC_BOTTOM_INSET)


def _norm_steam_name(text: str) -> str:
    cleaned = html.unescape(text or "")
    cleaned = re.sub(r"[™®©]", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).casefold().strip()


def _resolve_steam_vanity(token: str, vanity: str, timeout: float = 10.0) -> str | None:
    if not token or not vanity:
        return None
    url = (
        "https://api.steampowered.com/ISteamUser/ResolveVanityURL/v0001/"
        f"?key={quote(token, safe='')}&vanityurl={quote(vanity, safe='')}&format=json"
    )
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return None
    response = data.get("response") if isinstance(data, dict) else None
    if isinstance(response, dict) and response.get("success") == 1:
        steamid = str(response.get("steamid") or "").strip()
        if steamid.isdigit():
            return steamid
    return None


def _fetch_steam_player_games(
    token: str,
    steam_user_id: str,
    timeout: float = 10.0,
) -> list[tuple[str, str]]:
    token = (token or "").strip()
    user_id = (steam_user_id or "").strip()
    if not token or not user_id:
        return []
    steamid = user_id if user_id.isdigit() else _resolve_steam_vanity(token, user_id, timeout=timeout)
    if not steamid:
        return []

    endpoints = (
        "https://api.steampowered.com/IPlayerService/GetRecentlyPlayedGames/v0001/"
        f"?key={quote(token, safe='')}&steamid={quote(steamid, safe='')}&format=json",
        "https://api.steampowered.com/IPlayerService/GetOwnedGames/v0001/"
        f"?key={quote(token, safe='')}&steamid={quote(steamid, safe='')}"
        "&include_appinfo=1&include_played_free_games=1&format=json",
    )
    games: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for url in endpoints:
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
            continue
        response = data.get("response") if isinstance(data, dict) else None
        raw_games = response.get("games") if isinstance(response, dict) else None
        if not isinstance(raw_games, list):
            continue
        for entry in raw_games:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "").strip()
            appid = str(entry.get("appid") or "").strip()
            if name and appid.isdigit() and (name, appid) not in seen:
                seen.add((name, appid))
                games.append((name, appid))
    return games


def _search_steam_store_appid(name: str, timeout: float = 10.0) -> str | None:
    query = (name or "").strip()
    if not query:
        return None
    url = f"https://store.steampowered.com/api/storesearch/?term={quote_plus(query)}&l=english&cc=US"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return None
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        return None
    target = _norm_steam_name(query)
    for item in items:
        if not isinstance(item, dict):
            continue
        item_name = str(item.get("name") or "")
        item_id = str(item.get("id") or "").strip()
        if item_id.isdigit() and _norm_steam_name(item_name) == target:
            return item_id
    first = items[0]
    if isinstance(first, dict):
        first_id = str(first.get("id") or "").strip()
        if first_id.isdigit():
            return first_id
    return None


def resolve_steam_appids(
    game_names: list[str],
    steam_token: str = "",
    steam_user_id: str = "",
    player_games_fetcher=None,
    store_search_fetcher=None,
) -> list[str | None]:
    p_fetch = _fetch_steam_player_games if player_games_fetcher is None else player_games_fetcher
    s_fetch = _search_steam_store_appid if store_search_fetcher is None else store_search_fetcher

    player_games = p_fetch(steam_token, steam_user_id) if (player_games_fetcher or (steam_token and steam_user_id)) else []
    by_exact: dict[str, str] = {}
    by_norm: dict[str, str] = {}
    for g_name, g_appid in player_games:
        appid_str = str(g_appid).strip()
        if not appid_str.isdigit():
            continue
        exact_key = re.sub(r"\s+", " ", html.unescape(g_name or "")).casefold().strip()
        norm_key = _norm_steam_name(g_name)
        by_exact.setdefault(exact_key, appid_str)
        by_norm.setdefault(norm_key, appid_str)

    resolved: list[str | None] = []
    for name in game_names:
        exact_key = re.sub(r"\s+", " ", html.unescape(name or "")).casefold().strip()
        norm_key = _norm_steam_name(name)
        appid = by_exact.get(exact_key) or by_norm.get(norm_key)
        if not appid:
            candidate = s_fetch(name)
            appid = str(candidate).strip() if candidate is not None else None
        resolved.append(appid if appid and appid.isdigit() else None)
    return resolved


def _extract_steam_blocks(content: str) -> tuple[str, list[tuple[str, str, str]]]:
    blocks: list[tuple[str, str, str]] = []
    spans: list[tuple[int, int]] = []
    pos = 0
    while True:
        match = STEAM_GAMES_OPEN.search(content, pos)
        if not match:
            break
        start = match.start()
        end = _find_balanced_div(content, start)
        block = content[start:end]
        heading = FIELD.search(block)
        if heading and heading["tag"] == "h2":
            label_key = heading["label"].strip().lower()
            filename = STEAM_SLICES.get(label_key)
            if filename:
                name_match = STEAM_GAME_NAME.search(block)
                game_name = _strip_tags_and_unescape(name_match.group(1)) if name_match else ""
                blocks.append((filename, block, game_name))
                spans.append((start, end))
        pos = end

    if not blocks:
        raise ValueError("No Steam game subsections found to split")

    header_content = content
    for start, end in reversed(spans):
        header_content = header_content[:start] + header_content[end:]
    return header_content, blocks


def _fetch_steam_achievement_descriptions(appid: str) -> dict[str, str]:
    """Steam Community includes descriptions the player API omits for hidden achievements."""
    from http.client import HTTPException

    url = f"https://steamcommunity.com/achievements/{appid}?l=english"
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            page = response.read().decode("utf-8")
        script = re.search(r'<script\b[^>]*\bid="valve-ssr-data"[^>]*>(.*?)</script>', page, re.DOTALL)
        if not script:
            return {}
        context = json.loads(script[1])["renderContext"]
        for query in json.loads(context["queryData"])["queries"]:
            if query["queryKey"] != ["achievements", int(appid), "schema_v2"]:
                continue
            return {
                item["name"].strip(): item["description"].strip()
                for group in query["state"]["data"]["groups"]
                for item in group["achievements"]
                if isinstance(item, dict) and isinstance(item.get("name"), str)
                and isinstance(item.get("description"), str)
                and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", item["description"])
            }
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        pass  # A changed or unavailable page should not prevent publishing the card.
    return {}


def _fill_steam_achievement_descriptions(content: str, appid: str | None) -> str:
    if not appid or not str(appid).isdigit():
        return content
    matches = list(re.finditer(
        r'<div class="name">\s*<div>([^<]+)</div>\s*'
        r'(?:<div class="unlocked">[^<]*</div>\s*)?</div>\s*'
        r'<div class="description">(\s*)</div>',
        content,
    ))
    if not matches:
        return content
    descriptions = _fetch_steam_achievement_descriptions(str(appid))
    for match in reversed(matches):
        description = descriptions.get(html.unescape(match[1]).strip())
        if description:
            content = content[:match.start(2)] + escape(description) + content[match.end(2):]
    return content


def split_steam_card(
    content: str,
    steam_token: str = "",
    steam_user_id: str = "",
    measure_heights=None,
    appid_resolver=None,
) -> dict[str, str]:
    header_content, blocks = _extract_steam_blocks(content)
    open_match = ROOT_SVG_OPEN.search(content)
    if not open_match:
        raise ValueError("Missing root <svg> tag in Steam card")
    svg_open = open_match.group(0)
    defs_match = DEFS_BLOCK.search(content)
    defs_part = f"\n    {defs_match.group(0)}" if defs_match else ""
    styles_part = "".join(f"\n    {s}" for s in STYLE_BLOCK.findall(content))

    resolver = resolve_steam_appids if appid_resolver is None else appid_resolver
    game_names = [game_name for _, _, game_name in blocks]
    appids = resolver(game_names, steam_token, steam_user_id)

    slices: dict[str, str] = {"steam.svg": header_content}
    for idx, ((filename, block, _game_name), appid) in enumerate(zip(blocks, appids), start=1):
        slice_css = STEAM_LAST_SLICE_CSS if idx == len(blocks) else STEAM_SLICE_SPACING_CSS
        block = _fill_steam_achievement_descriptions(block, appid)
        appid_comment = (
            f"    <!-- steam-appid: {appid} -->\n"
            if appid and str(appid).isdigit()
            else ""
        )
        slices[filename] = (
            f"{svg_open}{defs_part}{styles_part}\n"
            f"    <style>{slice_css}</style>\n"
            f"{appid_comment}"
            '    <foreignObject x="0" y="0" width="100%" height="100%">\n'
            '        <div xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" class="items-wrapper">\n'
            '            <section class="steam">\n'
            f"                {block}\n"
            "            </section>\n"
            "        </div>\n"
            '        <div xmlns="http://www.w3.org/1999/xhtml" id="metrics-end"></div>\n'
            "    </foreignObject>\n"
            "</svg>\n"
        )

    return _size_slices(slices, measure_heights)


def _update_overview(renders: Path, profile: Path, login: str, include_repositories: bool) -> None:
    cards = {}
    for name in ("user", "repositories", "gists", "languages"):
        rendered = renders / f"{name}.svg"
        if not rendered.is_file() or (name == "repositories" and not include_repositories):
            continue
        if name == "repositories":
            valid = validated_card(rendered)
            if valid is not None:
                cards[rendered.name] = valid.decode("utf-8")
            continue
        try:
            content = rendered.read_text(encoding="utf-8")
            if name == "user":
                content = user_card(content, login)
            ElementTree.fromstring(content)
            cards[rendered.name] = content
        except (ValueError, ElementTree.ParseError) as error:
            print(f"::warning::Keeping the previous {name} card. {error}")

    if not cards:
        return
    # The left heading and final field contribute 10.5px and 1.5px around
    # their icons. The measured height includes 2px of margin and 2px of inset.
    extra = SECTION_GAP - 12 - 4
    heights = _measure_card_heights(cards)
    for filename, content in cards.items():
        if filename in heights:
            content = _set_root_svg_height(content, heights[filename] + extra)
        (profile / filename).write_text(content, encoding="utf-8", newline="\n")


def update_cards(
    renders: Path,
    profile: Path,
    show_bitchord: str = "",
    login: str = "Jed556",
    include_repositories: bool = True,
    music_provider: str = "youtube",
    youtube_cookie: str = "",
    steam_token: str = "",
    steam_user_id: str = "",
) -> None:
    # Scheduled and manual runs only render the requested subset of cards.
    _update_overview(renders, profile, login, include_repositories)

    for name in BRANDS:
        rendered = renders / f"{name}.svg"
        if not rendered.is_file():
            continue
        try:
            content = brand_card(rendered.read_text(encoding="utf-8"), name, show_bitchord)
            ElementTree.fromstring(content)
            if name == "anilist" and FIRST_ANILIST_ROW.search(content):
                outputs = split_anilist_card(content)
            elif name == "steam" and STEAM_GAMES_OPEN.search(content):
                outputs = split_steam_card(
                    content,
                    steam_token=steam_token,
                    steam_user_id=steam_user_id,
                )
            elif name == "music" and '<div class="track">' in content:
                outputs = split_music_card(
                    content,
                    provider=music_provider,
                    youtube_cookie=youtube_cookie,
                )
            else:
                outputs = {rendered.name: content}
        except (ValueError, ElementTree.ParseError) as error:
            print(f"::warning::Keeping the previous {name} card. {error}")
            continue
        if name == "music" and len(outputs) > 1:
            for stale in profile.glob("music-track-*.svg"):
                if stale.name not in outputs:
                    stale.unlink(missing_ok=True)
        if name == "steam" and len(outputs) > 1:
            for stale_name in STEAM_SLICES.values():
                if stale_name not in outputs:
                    (profile / stale_name).unlink(missing_ok=True)
        for out_name, out_content in outputs.items():
            (profile / out_name).write_text(out_content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    update_cards(
        Path(sys.argv[1]),
        Path("profile"),
        os.getenv("MUSIC_SHOW_BITCHORD", ""),
        os.getenv("GITHUB_REPOSITORY_OWNER") or "Jed556",
        include_repositories="--skip-repositories" not in sys.argv[2:],
        music_provider=os.getenv("MUSIC_PROVIDER", "youtube"),
        youtube_cookie=os.getenv("YOUTUBE_MUSIC_TOKEN", ""),
        steam_token=os.getenv("STEAM_TOKEN", ""),
        steam_user_id=os.getenv("STEAM_USER_ID", ""),
    )
