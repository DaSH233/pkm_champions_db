#!/usr/bin/env python3
"""Update Champions reference tables from 52poke and game text exports.

The wiki supplies gameplay metadata that is not present in localized text
assets (move type/power, item section/icon, ability generation/counts).  When
a game export is supplied, the unpacked game catalog is authoritative
for localized names and descriptions and is also recorded as provenance.
"""

from __future__ import annotations

import csv
import time
from dataclasses import asdict, dataclass, replace
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import URLError
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

from scripts.catalog import unique


USER_AGENT = "Mozilla/5.0 (compatible; champions-table-updater/1.0)"
PAGES = {
    "moves": {
        "url": "https://wiki.52poke.com/zh-hans/%E6%8B%9B%E5%BC%8F%E5%88%97%E8%A1%A8%EF%BC%88Champions%EF%BC%89",
        "cache": "champions_moves_page.html",
    },
    "items": {
        "url": "https://wiki.52poke.com/zh-hans/%E9%81%93%E5%85%B7%E5%88%97%E8%A1%A8%EF%BC%88Champions%EF%BC%89",
        "cache": "champions_items_page.html",
    },
    "abilities": {
        "url": "https://wiki.52poke.com/zh-hans/%E7%89%B9%E6%80%A7%E5%88%97%E8%A1%A8",
        "cache": "abilities_page.html",
    },
}


@dataclass(frozen=True)
class MoveRow:
    id: str
    name_zh: str
    name_ja: str
    name_en: str
    type: str
    category: str
    pp: str
    power: str
    accuracy: str
    description: str
    available: str
    in_text_export: str


@dataclass(frozen=True)
class ItemRow:
    section: str
    id: str
    icon_file: str
    name_zh: str
    name_ja: str
    name_en: str
    description: str
    in_text_export: str


@dataclass(frozen=True)
class AbilityRow:
    section: str
    id: str
    name_zh: str
    name_ja: str
    name_en: str
    description: str
    common_count: str
    hidden_count: str
    in_text_export: str


@dataclass
class Cell:
    tag: str
    text: list[str]
    files: list[str]


@dataclass
class Table:
    section: str
    rows: list[list[Cell]]


class WikiTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.heading_level: str | None = None
        self.heading_text: list[str] = []
        self.section = ""

        self.table_depth = 0
        self.current_table: Table | None = None
        self.current_row: list[Cell] | None = None
        self.current_cell: Cell | None = None
        self.tables: list[Table] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {name: value or "" for name, value in attrs}
        if tag in {"h2", "h3"}:
            self.heading_level = tag
            self.heading_text = []
            return

        if tag == "table":
            self.table_depth += 1
            if self.table_depth == 1:
                self.current_table = Table(section=self.section, rows=[])
            return

        if self.table_depth == 1 and tag == "tr":
            self.current_row = []
            return

        if self.table_depth == 1 and tag in {"th", "td"} and self.current_row is not None:
            self.current_cell = Cell(tag=tag, text=[], files=[])
            return

        if self.current_cell is not None and tag == "a":
            href = attr.get("href", "")
            if href.startswith("/wiki/File:"):
                self.current_cell.files.append(unquote(href.rsplit("File:", 1)[1]))
        if self.current_cell is not None and tag == "img" and not self.current_cell.files:
            # Some icons now link to an item article rather than the file page.
            path = unquote(urlsplit(attr.get("src", "")).path)
            parts = path.split("/")
            filename = parts[-2] if "/thumb/" in path else parts[-1]
            if filename:
                self.current_cell.files.append(filename)

    def handle_endtag(self, tag: str) -> None:
        if tag == self.heading_level:
            heading = normalize_text("".join(self.heading_text))
            if heading:
                self.section = heading
            self.heading_level = None
            self.heading_text = []
            return

        if tag in {"th", "td"} and self.current_cell is not None and self.current_row is not None:
            self.current_row.append(self.current_cell)
            self.current_cell = None
            return

        if tag == "tr" and self.table_depth == 1 and self.current_row is not None:
            if self.current_table is not None and self.current_row:
                self.current_table.rows.append(self.current_row)
            self.current_row = None
            return

        if tag == "table" and self.table_depth:
            if self.table_depth == 1 and self.current_table is not None:
                self.tables.append(self.current_table)
                self.current_table = None
            self.table_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.heading_level is not None:
            self.heading_text.append(data)
        if self.current_cell is not None:
            self.current_cell.text.append(data)


def normalize_text(text: str) -> str:
    return " ".join(text.split())


def fetch_text(url: str, timeout: float, retries: int) -> str:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=timeout) as response:
                return response.read().decode("utf-8")
        except URLError as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(min(2 * attempt, 5))
    assert last_error is not None
    raise last_error


def load_page(name: str, cache_dir: Path, use_cache: bool, timeout: float, retries: int) -> str:
    page = PAGES[name]
    cache_path = cache_dir / page["cache"]
    if use_cache:
        return cache_path.read_text(encoding="utf-8")
    text = fetch_text(page["url"], timeout, retries)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(text, encoding="utf-8")
    return text


def parse_tables(html: str) -> list[Table]:
    parser = WikiTableParser()
    parser.feed(html)
    return parser.tables


def row_text(row: list[Cell]) -> list[str]:
    return [normalize_text("".join(cell.text)) for cell in row]


def header_of(table: Table) -> list[str]:
    for row in table.rows:
        if any(cell.tag == "th" for cell in row):
            return row_text(row)
    return []


def data_rows(table: Table) -> list[list[Cell]]:
    rows = []
    header_seen = False
    for row in table.rows:
        if any(cell.tag == "th" for cell in row) and not header_seen:
            header_seen = True
            continue
        if all(cell.tag == "td" for cell in row):
            rows.append(row)
    return rows


def parse_moves(html: str) -> list[MoveRow]:
    for table in parse_tables(html):
        header = header_of(table)
        if header[:4] == ["编号", "招式", "属性", "分类"]:
            moves = []
            for row in data_rows(table):
                values = row_text(row)
                if len(values) >= 9:
                    moves.append(
                        MoveRow(
                            id=values[0],
                            name_zh=values[1],
                            name_ja="",
                            name_en="",
                            type=values[2],
                            category=values[3],
                            pp=values[4],
                            power=values[5],
                            accuracy=values[6],
                            description=values[7],
                            available=values[8],
                            in_text_export="",
                        )
                    )
            return moves
    raise ValueError("Moves table not found")


def parse_items(html: str) -> list[ItemRow]:
    items: list[ItemRow] = []
    for table in parse_tables(html):
        header = header_of(table)
        if "中文" not in header or "日文" not in header or "英文" not in header or "道具说明" not in header:
            continue
        for row in data_rows(table):
            values = row_text(row)
            if len(values) < 5:
                continue
            icon = row[0].files[0] if row[0].files else ""
            items.append(
                ItemRow(
                    section=table.section,
                    id="",
                    icon_file=icon,
                    name_zh=values[1],
                    name_ja=values[2],
                    name_en=values[3],
                    description=values[4],
                    in_text_export="",
                )
            )
    return items


def parse_abilities(html: str) -> list[AbilityRow]:
    abilities: list[AbilityRow] = []
    for table in parse_tables(html):
        header = header_of(table)
        if header[:5] != ["编号", "中文名", "日文名", "英文名", "说明"]:
            continue
        for row in data_rows(table):
            values = row_text(row)
            if len(values) >= 7:
                abilities.append(
                    AbilityRow(
                        section=table.section,
                        id=values[0],
                        name_zh=values[1],
                        name_ja=values[2],
                        name_en=values[3],
                        description=values[4],
                        common_count=values[5],
                        hidden_count=values[6],
                        in_text_export="",
                    )
                )
    return abilities


def load_export_csv(export_dir: Path, filename: str) -> list[dict[str, str]]:
    path = export_dir / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing text export catalog: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def normalized_id(value: str, *, width: int = 0) -> str:
    value = (value or "").strip()
    if not value.isdigit():
        return value
    number = str(int(value))
    return number.zfill(width) if width else number


def export_value(row: dict[str, str], key: str, fallback: str) -> str:
    value = normalize_text(row.get(key) or "")
    return value or fallback


def apply_move_description_variants(
    export_rows: list[dict[str, str]],
    variant_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Fill blank move descriptions from the unpacked variant catalog."""
    variants: dict[str, list[dict[str, str]]] = {}
    for row in variant_rows:
        variants.setdefault(normalized_id(row.get("id", "")), []).append(row)

    enriched: list[dict[str, str]] = []
    for original in export_rows:
        row = dict(original)
        key = normalized_id(row.get("id", ""))
        if not normalize_text(row.get("description_sch") or "") and key in variants:
            descriptions = variants[key]
            if len(descriptions) == 1:
                row["description_sch"] = descriptions[0].get("description_sch", "")
            else:
                row["description_sch"] = " ".join(
                    f"[{item.get('label_name', '')}] {normalize_text(item.get('description_sch') or '')}".strip()
                    for item in descriptions
                    if normalize_text(item.get("description_sch") or "")
                )
        enriched.append(row)
    return enriched


def merge_move_text(rows: list[MoveRow], export_rows: list[dict[str, str]]) -> list[MoveRow]:
    source = unique((normalized_id(row.get("id", "")), row) for row in export_rows)
    merged: list[MoveRow] = []
    seen: set[str] = set()
    for row in rows:
        key = normalized_id(row.id)
        game = source.get(key)
        if game is None:
            merged.append(replace(row, in_text_export="✘"))
            continue
        seen.add(key)
        merged.append(
            replace(
                row,
                id=key,
                name_zh=export_value(game, "name_sch", row.name_zh),
                name_ja=export_value(game, "name_jpn", row.name_ja),
                name_en=export_value(game, "name_usa", row.name_en),
                description=export_value(game, "description_sch", row.description),
                in_text_export="✔",
            )
        )
    for key in sorted(source.keys() - seen, key=lambda value: int(value)):
        game = source[key]
        merged.append(
            MoveRow(
                id=key,
                name_zh=export_value(game, "name_sch", ""),
                name_ja=export_value(game, "name_jpn", ""),
                name_en=export_value(game, "name_usa", ""),
                type="",
                category="",
                pp="",
                power="",
                accuracy="",
                description=export_value(game, "description_sch", ""),
                available="",
                in_text_export="✔",
            )
        )
    return sorted(merged, key=lambda row: int(row.id) if row.id.isdigit() else 10**9)


def merge_item_text(rows: list[ItemRow], export_rows: list[dict[str, str]]) -> list[ItemRow]:
    source = unique(((row.get("name_sch") or "").strip(), row) for row in export_rows)
    merged: list[ItemRow] = []
    seen: set[str] = set()
    for row in rows:
        game = source.get(row.name_zh)
        if game is None:
            merged.append(replace(row, in_text_export="✘"))
            continue
        seen.add(row.name_zh)
        merged.append(
            replace(
                row,
                id=normalized_id(game.get("id", "")),
                name_zh=export_value(game, "name_sch", row.name_zh),
                name_ja=export_value(game, "name_jpn", row.name_ja),
                name_en=export_value(game, "name_usa", row.name_en),
                description=export_value(game, "description_sch", row.description),
                in_text_export="✔",
            )
        )
    for name in sorted(source.keys() - seen):
        game = source[name]
        merged.append(
            ItemRow(
                section=game.get("section") or "游戏解包",
                id=normalized_id(game.get("id", "")),
                icon_file="",
                name_zh=export_value(game, "name_sch", name),
                name_ja=export_value(game, "name_jpn", ""),
                name_en=export_value(game, "name_usa", ""),
                description=export_value(game, "description_sch", ""),
                in_text_export="✔",
            )
        )
    return merged


def merge_ability_text(rows: list[AbilityRow], export_rows: list[dict[str, str]]) -> list[AbilityRow]:
    source = unique((normalized_id(row.get("id", ""), width=3), row) for row in export_rows)
    merged: list[AbilityRow] = []
    seen: set[str] = set()
    for row in rows:
        key = normalized_id(row.id, width=3)
        game = source.get(key)
        if game is None:
            merged.append(replace(row, id=key, in_text_export="✘"))
            continue
        seen.add(key)
        merged.append(
            replace(
                row,
                id=key,
                name_zh=export_value(game, "name_sch", row.name_zh),
                name_ja=export_value(game, "name_jpn", row.name_ja),
                name_en=export_value(game, "name_usa", row.name_en),
                description=export_value(game, "description_sch", row.description),
                in_text_export="✔",
            )
        )
    for key in sorted(source.keys() - seen, key=lambda value: int(value)):
        game = source[key]
        merged.append(
            AbilityRow(
                section="游戏解包",
                id=key,
                name_zh=export_value(game, "name_sch", ""),
                name_ja=export_value(game, "name_jpn", ""),
                name_en=export_value(game, "name_usa", ""),
                description=export_value(game, "description_sch", ""),
                common_count="",
                hidden_count="",
                in_text_export="✔",
            )
        )
    return sorted(
        merged,
        key=lambda row: (int(row.id) if row.id.isdigit() else 10**9, row.name_zh),
    )


def retain_move_metadata(rows: list[MoveRow], previous: Path) -> list[MoveRow]:
    """Keep translations and stats omitted by the current sources, never old provenance."""
    with previous.open(encoding="utf-8-sig", newline="") as handle:
        by_id = {row["id"]: row for row in csv.DictReader(handle, delimiter="\t")}
    result = []
    for row in rows:
        old = by_id.get(row.id)
        if old and old["name_zh"] == row.name_zh:
            fields = ("name_ja", "name_en", "type", "category", "pp", "power", "accuracy")
            row = replace(row, **{key: old[key] for key in fields if not getattr(row, key)})
            if not row.available and old["available"] == "✘":
                row = replace(row, available="✘")
        result.append(row)
    return result


def write_tsv(path: Path, rows: list[object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError(f"No rows to write for {path}")
    fieldnames = list(asdict(rows[0]).keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))
