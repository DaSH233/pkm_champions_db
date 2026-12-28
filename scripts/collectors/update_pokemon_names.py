#!/usr/bin/env python3
"""Update Pokemon Champions name and icon mappings from game text and 52poke.

The national list supplies every species. Champions forms and icons take priority.  An optional unpacked game text export
is authoritative for localized base species names; the national Pokedex page
is retained as a fallback when no local catalog is supplied.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

from scripts.catalog import load


CHAMPIONS_PAGE_URL = (
    "https://wiki.52poke.com/zh-hans/"
    "%E5%AE%9D%E5%8F%AF%E6%A2%A6%E5%88%97%E8%A1%A8%EF%BC%88Champions%EF%BC%89"
)
NATIONAL_PAGE_URL = (
    "https://wiki.52poke.com/zh-hans/"
    "%E5%AE%9D%E5%8F%AF%E6%A2%A6%E5%88%97%E8%A1%A8%EF%BC%88%E6%8C%89"
    "%E5%85%A8%E5%9B%BD%E5%9B%BE%E9%89%B4%E7%BC%96%E5%8F%B7%EF%BC%89"
)


@dataclass(frozen=True)
class NationalName:
    number: str
    form: str
    zh: str
    ja: str
    en: str


@dataclass(frozen=True)
class ChampionsEntry:
    number: str
    form: str
    zh: str
    ja: str
    en: str
    normal_icon: str
    shiny_icon: str


class NationalDexParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_row = False
        self.current_row: dict[str, str] = {}
        self.current_cell: str | None = None
        self.cell_text: list[str] = []
        self.in_small = False
        self.name_text: list[str] = []
        self.form_text: list[str] = []
        self.entries: list[NationalName] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {name: value or "" for name, value in attrs}
        if tag == "tr":
            self.in_row = True
            self.current_row = {}
            return

        if not self.in_row:
            return

        if tag == "td":
            classes = set(attr.get("class", "").split())
            if "rdexn-id" in classes:
                self.start_cell("number")
            elif "rdexn-name" in classes:
                self.start_cell("zh")
            elif "rdexn-jpname" in classes:
                self.start_cell("ja")
            elif "rdexn-enname" in classes:
                self.start_cell("en")
            return

        if self.current_cell == "zh" and tag == "small":
            self.in_small = True

    def handle_endtag(self, tag: str) -> None:
        if self.current_cell == "zh" and tag == "small":
            self.in_small = False
            return

        if tag == "td" and self.current_cell:
            self.end_cell()
            return

        if tag == "tr" and self.in_row:
            self.end_row()

    def handle_data(self, data: str) -> None:
        if not self.current_cell:
            return
        text = data.strip()
        if not text:
            return
        if self.current_cell == "zh":
            target = self.form_text if self.in_small else self.name_text
            target.append(text)
        else:
            self.cell_text.append(text)

    def start_cell(self, name: str) -> None:
        self.current_cell = name
        self.cell_text = []
        self.in_small = False
        self.name_text = []
        self.form_text = []

    def end_cell(self) -> None:
        assert self.current_cell is not None
        if self.current_cell == "zh":
            self.current_row["zh"] = normalize_text("".join(self.name_text))
            self.current_row["form"] = normalize_text("".join(self.form_text))
        else:
            self.current_row[self.current_cell] = normalize_text("".join(self.cell_text))
        self.current_cell = None
        self.cell_text = []
        self.in_small = False

    def end_row(self) -> None:
        self.in_row = False
        required = {"number", "zh", "ja", "en"}
        if not required.issubset(self.current_row):
            return

        number = self.current_row["number"].lstrip("#")
        if not number.isdigit():
            return

        self.entries.append(
            NationalName(
                number=number.zfill(4),
                form=self.current_row.get("form", ""),
                zh=self.current_row["zh"].rstrip("*"),
                ja=self.current_row["ja"],
                en=self.current_row["en"],
            )
        )


class ChampionsParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_row = False
        self.in_cell = False
        self.in_small = False
        self.cell_index = -1
        self.cells: list[dict[str, list[str]]] = []
        self.rows: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {name: value or "" for name, value in attrs}
        if tag == "tr":
            self.in_row = True
            self.cell_index = -1
            self.cells = []
            return

        if not self.in_row:
            return

        if tag == "td":
            self.in_cell = True
            self.cell_index += 1
            self.cells.append({"text": [], "main": [], "form": [], "files": []})
            return

        if not self.in_cell:
            return

        if tag == "small":
            self.in_small = True
            return

        if tag == "a":
            href = attr.get("href", "")
            if href.startswith("/wiki/File:Champions_") and href.endswith("_Sprite.png"):
                self.cells[-1]["files"].append(unquote(href.rsplit("File:", 1)[1]))

    def handle_endtag(self, tag: str) -> None:
        if tag == "small" and self.in_cell:
            self.in_small = False
            return

        if tag == "td":
            self.in_cell = False
            self.in_small = False
            return

        if tag == "tr" and self.in_row:
            self.end_row()

    def handle_data(self, data: str) -> None:
        if not self.in_cell:
            return
        text = data.strip()
        if not text:
            return
        cell = self.cells[-1]
        cell["text"].append(text)
        if self.cell_index == 3:
            target = cell["form"] if self.in_small else cell["main"]
            target.append(text)

    def end_row(self) -> None:
        self.in_row = False
        self.in_cell = False
        self.in_small = False

        if len(self.cells) < 4:
            return

        number = normalize_text("".join(self.cells[0]["text"])).lstrip("#")
        normal_icons = self.cells[1]["files"]
        shiny_icons = self.cells[2]["files"]
        if not (number.isdigit() and normal_icons and shiny_icons):
            return

        self.rows.append(
            {
                "number": number.zfill(4),
                "zh": normalize_text("".join(self.cells[3]["main"])),
                "form": normalize_text("".join(self.cells[3]["form"])),
                "normal_icon": normal_icons[0],
                "shiny_icon": shiny_icons[0],
            }
        )


def normalize_text(text: str) -> str:
    return " ".join(text.split())


def parse_national_names(page_html: str) -> list[NationalName]:
    parser = NationalDexParser()
    parser.feed(page_html)
    return parser.entries


def parse_champions_rows(page_html: str) -> list[dict[str, str]]:
    parser = ChampionsParser()
    parser.feed(page_html)
    return parser.rows


def build_national_lookup(entries: list[NationalName]) -> dict[str, NationalName]:
    lookup: dict[str, NationalName] = {}
    for entry in entries:
        if entry.form == "":
            lookup[entry.number] = entry
    return lookup


def load_export_names(export_dir: Path) -> dict[str, NationalName]:
    path = export_dir / "pokemon_names.csv"
    if not path.exists():
        raise FileNotFoundError(f"Missing text export catalog: {path}")
    lookup: dict[str, NationalName] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            source_id = (row.get("id") or "").strip()
            if not source_id.isdigit() or int(source_id) <= 0:
                continue
            number = source_id.zfill(4)
            lookup[number] = NationalName(
                number=number,
                form="",
                zh=(row.get("name_sch") or "").strip(),
                ja=(row.get("name_jpn") or "").strip(),
                en=(row.get("name_usa") or "").strip(),
            )
    return lookup


def enrich_entries(
    champions_rows: list[dict[str, str]],
    national_lookup: dict[str, NationalName],
    export_lookup: dict[str, NationalName] | None = None,
) -> list[ChampionsEntry]:
    entries: list[ChampionsEntry] = []
    missing_names: list[str] = []
    # These appearances use an unlabeled sprite in the icon source.
    labels = load("battle/locales/sch.json")["names"]["forms"]
    base_form_aliases = {
        number: {labels[number + ":" + fid] for fid in forms}
        for number, forms in {"0778": ("000",), "0855": ("000", "001"), "1013": ("000", "001")}.items()
    }

    for row in champions_rows:
        form = row["form"]
        if (form.startswith("（") and form.endswith("）")) or (form.startswith("(") and form.endswith(")")):
            form = form[1:-1].strip()
        if form in base_form_aliases.get(row["number"], ()):
            form = ""
        national = (export_lookup or {}).get(row["number"]) or national_lookup.get(row["number"])
        if national is None:
            missing_names.append(row["number"])
            ja = ""
            en = ""
        else:
            ja = infer_form_ja(form, national.ja)
            en = infer_form_en(form, national.en)

        zh = row["zh"]
        if national is not None and not form and national.zh:
            zh = national.zh

        entries.append(
            ChampionsEntry(
                number=row["number"],
                form=form,
                zh=zh,
                ja=ja,
                en=en,
                normal_icon=row["normal_icon"],
                shiny_icon=row["shiny_icon"],
            )
        )

    if missing_names:
        joined = ", ".join(sorted(set(missing_names)))
        raise ValueError(f"Missing national names for {joined}")

    return list(dict.fromkeys(entries))


def infer_form_ja(form: str, base_ja: str) -> str:
    if form.startswith(("超级", "超級")):
        return f"メガ{base_ja}{mega_suffix(form).strip()}"
    return base_ja


def infer_form_en(form: str, base_en: str) -> str:
    if form.startswith(("超级", "超級")):
        return f"Mega {base_en}{mega_suffix(form)}"
    return base_en


def mega_suffix(form: str) -> str:
    if form.endswith(("Ｘ", "X")):
        return " X"
    if form.endswith(("Ｙ", "Y")):
        return " Y"
    return ""
