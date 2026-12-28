"""Render README.md from .github/templates/README.md with configured social links."""

import html
import os
import re
from pathlib import Path
from typing import Mapping
from urllib.parse import quote, quote_plus


ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / ".github" / "templates" / "README.md"
OUTPUT = ROOT / "README.md"
PROFILE_DIR = ROOT / "profile"
DEFAULT_GITHUB_USER = "Jed556"
DEFAULT_GITHUB_BRANCH = "Jed"
DEFAULT_STEAM_USER = "JED556"
DEFAULT_ANILIST_USER = DEFAULT_GITHUB_USER
PROFILE_BASE_URL = f"https://github.com/{DEFAULT_GITHUB_USER}/{DEFAULT_GITHUB_USER}/blob/{DEFAULT_GITHUB_BRANCH}/profile"
SOCIAL_ICONS = ROOT / ".github" / "icons" / "socials"
ICON_BASE_URL = f"https://github.com/{DEFAULT_GITHUB_USER}/{DEFAULT_GITHUB_USER}/blob/{DEFAULT_GITHUB_BRANCH}/.github/icons/socials"
BITCHORD_URL = "https://bitchord.kushagrasingh.in/"
MUSIC_URL_COMMENT = re.compile(r"<!--\s*music-url:\s*(\S+)\s*-->")
MUSIC_TRACK_NAME = re.compile(r'<div class="name">(.*?)</div>', re.DOTALL)
MUSIC_TRACK_ARTIST = re.compile(r'<div class="artist">(.*?)</div>', re.DOTALL)
STEAM_APPID_COMMENT = re.compile(r"<!--\s*steam-appid:\s*(\d+)\s*-->")
STEAM_SLICE_FILES = ("steam-most-played.svg", "steam-recently-played.svg")
YT_HANDLE = re.compile(r"youtube\.com/@([^/?#]+)", re.IGNORECASE)

SOCIALS = (
    ("SOCIAL_WEBSITE", "Portfolio", "portfolio.svg", "10%"),
    ("SOCIAL_LINKEDIN", "LinkedIn", "linkedin.svg", "8%"),
    ("SOCIAL_FACEBOOK", "Facebook", "facebook.svg", "8%"),
    ("SOCIAL_INSTAGRAM", "Instagram", "instagram.svg", "8%"),
    ("SOCIAL_X", "X", "x.svg", "8%"),
    ("SOCIAL_TIKTOK", "TikTok", "tiktok.svg", "8%"),
    ("SOCIAL_YOUTUBE", "YouTube", "youtube.svg", "8%"),
    ("SOCIAL_TELEGRAM", "Telegram", "telegram.svg", "8%"),
    ("SOCIAL_VIBER", "Viber", "viber.svg", "8%"),
    ("SOCIAL_WHATSAPP", "WhatsApp", "whatsapp.svg", "8%"),
    ("SOCIAL_DISCORD", "Discord", "discord.svg", "8%"),
    ("SOCIAL_EMAIL", "Email", "gmail.svg", "8%"),
    ("SOCIAL_KOFI", "Ko-fi", "kofi.svg", "8%"),
)


def normalize_link(env_var: str, raw: str | None) -> str | None:
    if raw is None:
        return None
    value = raw.strip()
    if not value or value.lower() in {"null", "none"}:
        return None
    if (
        env_var == "SOCIAL_EMAIL"
        and not value.lower().startswith(("http://", "https://", "mailto:"))
        and "@" in value
    ):
        return f"mailto:{value}"
    return value


def render_socials(
    env: Mapping[str, str],
    icon_base_url: str = ICON_BASE_URL,
) -> str:
    enabled = []
    for env_var, label, icon, width in SOCIALS:
        url = normalize_link(env_var, env.get(env_var))
        if url:
            enabled.append((url, label, icon, int(width.rstrip("%"))))
    if not enabled:
        return ""

    # Keep the usual icon sizes unless the row needs room for the spacer.
    total = sum(width for _, _, _, width in enabled)
    scale = min(1, 99 / total)
    links = []
    for url, label, icon, width in enabled:
        escaped_url = html.escape(url, quote=True)
        # GitHub preserves absmiddle (CSS vertical-align: middle). HTML "middle"
        # aligns to the text baseline and "left" adds 20px of float padding.
        links.append(
            f'<a href="{escaped_url}">'
            f'<img align="absmiddle" src="{icon_base_url}/{icon}" width="{width * scale:.4g}%" alt="{label}" />'
            f"</a>"
        )
    # GitHub strips inline styles. Its sub/sup rules give the inner block zero
    # line height and their vertical offsets nearly cancel. This lets the row
    # shrink below one text line on phones, with no fixed-height spacer.
    # The 1:28 spacer scales to 40px at the cards' native width of 480px.
    spacer = f"{icon_base_url}/row-height.svg"
    body = "".join(links) + f'<img align="absmiddle" src="{spacer}" width="0.298%" alt="" />'
    return (
        '  <tr></tr>\n'
        '  <tr>\n'
        '    <td valign="middle" align="left">\n'
        f'      <sub><sup><sub><div>{body}</div></sub></sup></sub>\n'
        '    </td>\n'
        '  </tr>'
    )


def normalize_username(raw: str | None, default: str = DEFAULT_ANILIST_USER) -> str:
    if raw is None:
        return default
    value = raw.strip()
    if not value or value.lower() in {"null", "none"}:
        return default
    return value


def _music_search_url(title: str, artist: str, provider: str) -> str:
    q = quote_plus(f"{title} {artist}".strip())
    prov = (provider or "youtube").strip().lower()
    if prov == "spotify":
        return f"https://open.spotify.com/search/{q}" if q else "https://open.spotify.com"
    if prov == "lastfm":
        return f"https://www.last.fm/search/tracks?q={q}" if q else "https://www.last.fm"
    if prov == "apple":
        return f"https://music.apple.com/search?term={q}" if q else "https://music.apple.com"
    return f"https://music.youtube.com/search?q={q}" if q else "https://music.youtube.com"


def resolve_music_header_url(env: Mapping[str, str]) -> str:
    show_bitchord = (env.get("MUSIC_SHOW_BITCHORD") or "").strip().lower()
    if show_bitchord in {"1", "true"}:
        return BITCHORD_URL

    provider = (env.get("MUSIC_PROVIDER") or "youtube").strip().lower()
    raw_user = (env.get("MUSIC_USER") or "").strip()
    user = "" if raw_user.lower() in {"null", "none"} else raw_user
    encoded_user = quote(user, safe="") if user else ""

    if provider == "lastfm":
        return f"https://www.last.fm/user/{encoded_user}" if encoded_user else "https://www.last.fm"
    if provider == "spotify":
        return f"https://open.spotify.com/user/{encoded_user}" if encoded_user else "https://open.spotify.com"
    if provider == "apple":
        return f"https://music.apple.com/profile/{encoded_user}" if encoded_user else "https://music.apple.com"
    if provider == "youtube":
        if user.startswith("UC"):
            return f"https://music.youtube.com/channel/{encoded_user}"
        social_yt = (env.get("SOCIAL_YOUTUBE") or "").strip()
        handle_match = YT_HANDLE.search(social_yt)
        if handle_match:
            return f"https://music.youtube.com/@{handle_match.group(1)}"
        return "https://music.youtube.com"
    return BITCHORD_URL


def read_track_url(track_svg: Path, provider: str = "youtube") -> str:
    content = track_svg.read_text(encoding="utf-8")
    match = MUSIC_URL_COMMENT.search(content)
    if match:
        return match.group(1).replace("%2D%2D", "--")
    name_m = MUSIC_TRACK_NAME.search(content)
    artist_m = MUSIC_TRACK_ARTIST.search(content)
    title = html.unescape(re.sub(r"<[^>]+>", "", name_m.group(1))).strip() if name_m else ""
    artist = html.unescape(re.sub(r"<[^>]+>", "", artist_m.group(1))).strip() if artist_m else ""
    return _music_search_url(title, artist, provider)


def render_music(
    env: Mapping[str, str],
    profile_dir: Path = PROFILE_DIR,
    profile_base_url: str = PROFILE_BASE_URL,
) -> str:
    provider = (env.get("MUSIC_PROVIDER") or "youtube").strip().lower()
    header_url = html.escape(resolve_music_header_url(env), quote=True)
    # Full-width floats stack without a minimum text line between tracks on
    # narrow screens. Right alignment keeps GitHub's float padding on the left.
    lines = [
        f'      <a href="{header_url}">'
        f'<img align="right" src="{profile_base_url}/music.svg" width="100%" />'
        "</a>"
    ]
    if profile_dir.is_dir():
        track_files = sorted(
            profile_dir.glob("music-track-*.svg"),
            key=lambda p: int(m.group(1)) if (m := re.search(r"(\d+)", p.stem)) else 999,
        )
        for track_file in track_files:
            url = html.escape(read_track_url(track_file, provider), quote=True)
            lines.append(
                f'      <a href="{url}">'
                f'<img align="right" src="{profile_base_url}/{track_file.name}" width="100%" />'
                "</a>"
            )
    return "\n".join(lines)


def resolve_github_user(env: Mapping[str, str]) -> str:
    return normalize_username(
        env.get("GITHUB_USER") or env.get("GITHUB_REPOSITORY_OWNER"),
        DEFAULT_GITHUB_USER,
    )


def resolve_asset_base_url(env: Mapping[str, str]) -> str:
    github_user = resolve_github_user(env)
    repo = normalize_username(env.get("GITHUB_REPOSITORY"), f"{github_user}/{github_user}")
    branch = normalize_username(env.get("GITHUB_REF_NAME"), DEFAULT_GITHUB_BRANCH)
    encoded_repo = "/".join(quote(part, safe="") for part in repo.split("/") if part)
    encoded_branch = quote(branch, safe="/")
    return f"https://github.com/{encoded_repo}/blob/{encoded_branch}"


def resolve_wakatime_user(env: Mapping[str, str]) -> str:
    raw = normalize_username(env.get("WAKATIME_USER"), resolve_github_user(env))
    return raw.lstrip("@") or resolve_github_user(env)


def resolve_steam_url(env: Mapping[str, str]) -> str:
    raw = normalize_username(env.get("STEAM_USER"), DEFAULT_STEAM_USER)
    if raw.lower().startswith(("http://", "https://")):
        return raw
    if raw.isdigit():
        return f"https://steamcommunity.com/profiles/{raw}/"
    return f"https://steamcommunity.com/id/{quote(raw, safe='')}/"


def read_steam_appid(slice_svg: Path) -> str | None:
    content = slice_svg.read_text(encoding="utf-8")
    match = STEAM_APPID_COMMENT.search(content)
    return match.group(1) if match else None


def resolve_steam_game_url(env: Mapping[str, str], appid: str | None) -> str:
    profile_url = resolve_steam_url(env)
    if appid and appid.isdigit():
        return f"{profile_url.rstrip('/')}/achievements/{appid}"
    return profile_url


def render_steam(
    env: Mapping[str, str],
    profile_dir: Path = PROFILE_DIR,
    profile_base_url: str = PROFILE_BASE_URL,
) -> str:
    steam_url = html.escape(resolve_steam_url(env), quote=True)
    lines = [
        f'      <a href="{steam_url}">\n'
        f'        <img align="top" src="{profile_base_url}/steam.svg" width="100%" />\n'
        "      </a>"
    ]
    if profile_dir.is_dir():
        for name in STEAM_SLICE_FILES:
            slice_file = profile_dir / name
            if not slice_file.is_file():
                continue
            appid = read_steam_appid(slice_file)
            game_url = html.escape(resolve_steam_game_url(env, appid), quote=True)
            lines.append(
                f'      <a href="{game_url}">\n'
                f'        <img src="{profile_base_url}/{name}" width="100%" />\n'
                "      </a>"
            )
    return "\n".join(lines)


def render_readme(
    template: str,
    env: Mapping[str, str],
    icon_base_url: str | None = None,
    profile_dir: Path = PROFILE_DIR,
    profile_base_url: str | None = None,
) -> str:
    if "{{SOCIALS}}" not in template:
        raise ValueError("Expected {{SOCIALS}} placeholder in README template")

    github_user = resolve_github_user(env)
    asset_base = resolve_asset_base_url(env)
    resolved_icon_base = f"{asset_base}/.github/icons/socials" if icon_base_url is None else icon_base_url
    resolved_profile_base = f"{asset_base}/profile" if profile_base_url is None else profile_base_url

    github_user_q = html.escape(quote(github_user, safe=""), quote=True)
    wakatime_user_q = html.escape(quote(resolve_wakatime_user(env), safe=""), quote=True)
    anilist_user_q = html.escape(quote(normalize_username(env.get("ANILIST_USER"), github_user), safe=""), quote=True)
    steam_url = html.escape(resolve_steam_url(env), quote=True)
    asset_base_esc = html.escape(asset_base, quote=True)

    rendered = (
        template.replace("{{ASSET_BASE_URL}}", asset_base_esc)
        .replace("{{GITHUB_USER}}", github_user_q)
        .replace("{{WAKATIME_USER}}", wakatime_user_q)
        .replace("{{ANILIST_USER}}", anilist_user_q)
        .replace("{{STEAM_URL}}", steam_url)
    )
    if "{{STEAM}}" in rendered:
        rendered = rendered.replace(
            "{{STEAM}}",
            render_steam(env, profile_dir, resolved_profile_base),
        )
    if "{{MUSIC}}" in rendered:
        rendered = rendered.replace(
            "{{MUSIC}}",
            render_music(env, profile_dir, resolved_profile_base),
        )

    socials = render_socials(env, resolved_icon_base)
    if socials:
        content = rendered.replace("{{RIGHT_ROWSPAN}}", ' rowspan="3"').replace("{{SOCIALS}}", socials)
    else:
        content = (
            rendered.replace("{{RIGHT_ROWSPAN}}", "")
            .replace("\n{{SOCIALS}}", "")
            .replace("{{SOCIALS}}", "")
        )
    # GitHub strips target during Markdown sanitization. Other HTML viewers can
    # honor it for web links, leaving anchors and app links in the current tab.
    content = re.sub(
        r'(<a href="https?://[^"]*")>',
        r'\1 target="_blank" rel="noopener noreferrer">',
        content,
        flags=re.IGNORECASE,
    )
    return content.rstrip("\n") + "\n"


def update_readme(
    template_path: Path = TEMPLATE,
    output_path: Path = OUTPUT,
    env: Mapping[str, str] | None = None,
) -> None:
    source_env = os.environ if env is None else env
    template = template_path.read_text(encoding="utf-8")
    content = render_readme(template, source_env)
    output_path.write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    update_readme()
