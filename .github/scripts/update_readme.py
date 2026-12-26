"""Render README.md from .github/templates/README.md with configured social links."""

import html
import os
from pathlib import Path
from typing import Mapping


ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / ".github" / "templates" / "README.md"
OUTPUT = ROOT / "README.md"
SOCIAL_ICONS = ROOT / ".github" / "icons" / "socials"
ICON_BASE_URL = "https://github.com/Jed556/Jed556/blob/Jed/.github/icons/socials"

SOCIALS = (
    ("SOCIAL_WEBSITE", "Portfolio", "portfolio.svg"),
    ("SOCIAL_LINKEDIN", "LinkedIn", "linkedin.svg"),
    ("SOCIAL_DISCORD", "Discord", "discord.svg"),
    ("SOCIAL_X", "X", "x.svg"),
    ("SOCIAL_INSTAGRAM", "Instagram", "instagram.svg"),
    ("SOCIAL_TIKTOK", "TikTok", "tiktok.svg"),
    ("SOCIAL_YOUTUBE", "YouTube", "youtube.svg"),
    ("SOCIAL_EMAIL", "Email", "gmail.svg"),
    ("SOCIAL_FACEBOOK", "Facebook", "facebook.svg"),
    ("SOCIAL_TELEGRAM", "Telegram", "telegram.svg"),
    ("SOCIAL_VIBER", "Viber", "viber.svg"),
    ("SOCIAL_WHATSAPP", "WhatsApp", "whatsapp.svg"),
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


def render_socials(env: Mapping[str, str], icon_base_url: str = ICON_BASE_URL) -> str:
    links = []
    for env_var, label, icon in SOCIALS:
        url = normalize_link(env_var, env.get(env_var))
        if not url:
            continue
        escaped_url = html.escape(url, quote=True)
        links.append(
            f'<a href="{escaped_url}">'
            f'<img src="{icon_base_url}/{icon}" height="25" alt="{label}" />'
            f"</a>"
        )
    if not links:
        return ""
    body = "&nbsp;&nbsp;\n      ".join(links)
    return (
        '  <tr></tr>\n'
        '  <tr>\n'
        '    <td valign="bottom" align="left">\n'
        f'      &nbsp;&nbsp;&nbsp;{body}\n'
        '    </td>\n'
        '  </tr>'
    )


def render_readme(
    template: str,
    env: Mapping[str, str],
    icon_base_url: str = ICON_BASE_URL,
) -> str:
    if "{{SOCIALS}}" not in template:
        raise ValueError("Expected {{SOCIALS}} placeholder in README template")

    socials = render_socials(env, icon_base_url)
    if socials:
        content = template.replace("{{RIGHT_ROWSPAN}}", ' rowspan="3"').replace("{{SOCIALS}}", socials)
    else:
        content = (
            template.replace("{{RIGHT_ROWSPAN}}", "")
            .replace("\n{{SOCIALS}}", "")
            .replace("{{SOCIALS}}", "")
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
