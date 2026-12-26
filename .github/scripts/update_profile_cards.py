"""Prepare the cards rendered by lowlighter/metrics before publishing them."""

import os
import re
import sys
from pathlib import Path
from textwrap import dedent
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from update_repository_card import update_card as update_repository_card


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
ROOT_SVG_HEIGHT = re.compile(r'^(\s*<svg\b[^>]*\bheight=")(\d+)(")', re.DOTALL)
MUSIC_TRACK = re.compile(r'<div class="track">')


def trim_music_height(content: str) -> str:
    track_count = len(MUSIC_TRACK.findall(content))
    if not track_count:
        return content
    target_height = 54 + 36 * track_count
    return ROOT_SVG_HEIGHT.sub(
        lambda m: f"{m[1]}{min(int(m[2]), target_height)}{m[3]}",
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


def update_cards(
    renders: Path,
    profile: Path,
    show_bitchord: str = "",
    login: str = "Jed556",
    include_repositories: bool = True,
) -> None:
    # Scheduled and manual runs only render the requested subset of cards.
    user = renders / "user.svg"
    if user.is_file():
        try:
            content = user_card(user.read_text(encoding="utf-8"), login)
            ElementTree.fromstring(content)
        except (ValueError, ElementTree.ParseError) as error:
            print(f"::warning::Keeping the previous user card. {error}")
        else:
            (profile / user.name).write_text(content, encoding="utf-8", newline="\n")

    repositories = renders / "repositories.svg"
    if include_repositories and repositories.is_file():
        update_repository_card(repositories, profile / repositories.name)

    for name in BRANDS:
        rendered = renders / f"{name}.svg"
        if not rendered.is_file():
            continue
        try:
            content = brand_card(rendered.read_text(encoding="utf-8"), name, show_bitchord)
            ElementTree.fromstring(content)
        except (ValueError, ElementTree.ParseError) as error:
            print(f"::warning::Keeping the previous {name} card. {error}")
            continue
        (profile / rendered.name).write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    update_cards(
        Path(sys.argv[1]),
        Path("profile"),
        os.getenv("MUSIC_SHOW_BITCHORD", ""),
        os.getenv("GITHUB_REPOSITORY_OWNER") or "Jed556",
        include_repositories="--skip-repositories" not in sys.argv[2:],
    )
