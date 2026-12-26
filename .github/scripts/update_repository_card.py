"""Keep the previous repository card when the metrics query returns no details."""

import re
import sys
from pathlib import Path
from xml.etree import ElementTree


REPOSITORY_COUNTERS = {"Release", "Stargazer", "Forker", "Watcher"}
COUNTERS = REPOSITORY_COUNTERS | {"Package", "Sponsor"}


def validated_card(rendered: Path) -> bytes | None:
    try:
        content = rendered.read_bytes()
        svg = ElementTree.fromstring(content)
    except (FileNotFoundError, ElementTree.ParseError):
        print("::warning::Missing or malformed repository card. Keeping the previous card.")
        return

    heading = svg.find(".//{*}h2[@class='field']")
    title = "".join(heading.itertext()).strip() if heading is not None else ""
    total = re.match(r"(\d+)\s+Repositor(?:y|ies)\b", title)
    if not total or not int(total[1]):
        print("::warning::Missing or zero repository total. Keeping the previous card.")
        return

    # Total, storage, packages and sponsors can survive a failed repository query.
    counts = {}
    for field in svg.findall(".//{*}div[@class='field']"):
        parts = "".join(field.itertext()).split()
        if len(parts) == 2 and parts[0].isdecimal():
            counts[parts[1].removesuffix("s")] = int(parts[0])

    if not COUNTERS.issubset(counts):
        print("::warning::Incomplete repository metrics. Keeping the previous card.")
    elif not any(counts[name] for name in REPOSITORY_COUNTERS):
        print("::warning::All repository detail counters are zero. Keeping the previous card.")
    else:
        return content


def update_card(rendered: Path, published: Path) -> None:
    content = validated_card(rendered)
    if content is not None:
        published.write_bytes(content)


if __name__ == "__main__":
    update_card(Path(sys.argv[1]), Path("profile/repositories.svg"))
