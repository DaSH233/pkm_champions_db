#!/usr/bin/env python3
"""Update Pokemon Champions icon assets from 52poke.

The script preserves the source image filenames and separates regular and
shiny sprites into normal/ and shiny/ subdirectories.
"""

from __future__ import annotations

import csv
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import Request, urlopen


PAGE_URL = (
    "https://wiki.52poke.com/wiki/"
    "%E5%AE%9D%E5%8F%AF%E6%A2%A6%E5%88%97%E8%A1%A8%EF%BC%88Champions%EF%BC%89"
)
USER_AGENT = "Mozilla/5.0 (compatible; champions-icons-updater/1.0)"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
PNG_IEND = b"IEND\xaeB`\x82"


@dataclass(frozen=True)
class IconEntry:
    kind: str
    filename: str
    url: str


class ChampionsIconParser(HTMLParser):
    def __init__(self, page_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.page_url = page_url
        self.current_filename: str | None = None
        self.entries: list[IconEntry] = []
        self.seen: set[tuple[str, str]] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {name: value or "" for name, value in attrs}
        if tag == "a":
            href = attr.get("href", "")
            if href.startswith("/wiki/File:") and "Champions_" in href and href.endswith("_Sprite.png"):
                self.current_filename = unquote(href.rsplit("File:", 1)[1])
            return

        if tag != "img" or not self.current_filename:
            return

        src = attr.get("src", "")
        srcset = attr.get("data-loginonly-srcset", "")
        url = select_best_image_url(src, srcset, self.page_url)
        kind = "shiny" if "_s_Sprite.png" in self.current_filename else "normal"
        key = (self.current_filename, url)
        if key not in self.seen:
            self.entries.append(IconEntry(kind, self.current_filename, url))
            self.seen.add(key)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self.current_filename = None


def select_best_image_url(src: str, srcset: str, page_url: str) -> str:
    if srcset:
        candidates = []
        for part in srcset.split(","):
            bits = part.strip().split()
            if bits:
                candidates.append(bits[0])
        if candidates:
            return urljoin(page_url, candidates[-1])
    return urljoin(page_url, src)


def fetch_bytes(url: str, timeout: float, retries: int) -> bytes:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=timeout) as response:
                return response.read()
        except URLError as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(min(2 * attempt, 5))
    assert last_error is not None
    raise last_error


def parse_entries(page_html: str, page_url: str) -> list[IconEntry]:
    parser = ChampionsIconParser(page_url)
    parser.feed(page_html)
    return parser.entries


def is_valid_png(data: bytes) -> bool:
    return data.startswith(PNG_MAGIC) and data.endswith(PNG_IEND)


def apply_icon_mirrors(entries: list[IconEntry], manifest: Path) -> list[IconEntry]:
    if not manifest.is_file():
        return entries
    with manifest.open(encoding="utf-8", newline="") as handle:
        mirrors = {
            (row["kind"], row["filename"]): IconEntry(**row)
            for row in csv.DictReader(handle, delimiter="\t")
            if row["url"].startswith("https://raw.githubusercontent.com/PokeAPI/sprites/")
            and "/champions/icons/" in row["url"]
        }
    return [mirrors.get((entry.kind, entry.filename), entry) for entry in entries]


def write_manifest(path: Path, entries: list[IconEntry]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["kind", "filename", "url"])
        for entry in entries:
            writer.writerow([entry.kind, entry.filename, entry.url])


def update_icons(
    entries: list[IconEntry],
    output_dir: Path,
    timeout: float,
    retries: int,
    offline: bool,
) -> None:
    if not entries or len({(e.kind, e.filename) for e in entries}) != len(entries):
        raise ValueError("Missing or duplicate sprite entries")
    for entry in entries:
        url = urlsplit(entry.url)
        if (entry.kind not in ("normal", "shiny") or Path(entry.filename).name != entry.filename
                or not entry.filename.endswith(".png") or "\\" in entry.filename
                or url.scheme != "https" or url.hostname not in {"media.52poke.com", "raw.githubusercontent.com"}):
            raise ValueError(f"Unexpected sprite source: {entry}")
    if not offline:
        for index, entry in enumerate(entries, start=1):
            target = output_dir / entry.kind / entry.filename
            data = fetch_bytes(entry.url, timeout, retries)
            if not is_valid_png(data):
                raise ValueError(f"Downloaded file is not a valid PNG: {entry.url}")
            target.write_bytes(data)
            if index % 50 == 0:
                print(f"Downloaded/checked {index}/{len(entries)}")
