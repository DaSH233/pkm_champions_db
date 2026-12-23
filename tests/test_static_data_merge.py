from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

from scripts.collectors.update_champions_tables import (
    AbilityRow,
    ItemRow,
    MoveRow,
    apply_move_description_variants,
    merge_ability_text,
    merge_item_text,
    merge_move_text,
    parse_items,
    retain_move_metadata,
    write_tsv,
)
from scripts.collectors.update_pokemon_names import NationalName, enrich_entries


class StaticDataMergeTests(unittest.TestCase):
    def test_move_variant_catalog_fills_blank_export_description(self) -> None:
        rows = apply_move_description_variants(
            [{"id": "7", "description_sch": ""}],
            [
                {
                    "id": "7",
                    "label_name": "WAZAINFO_SYN_007",
                    "description_sch": "有10%的机率会让对手陷入灼伤状态。",
                }
            ],
        )
        self.assertEqual(rows[0]["description_sch"], "有10%的机率会让对手陷入灼伤状态。")

    def test_game_move_text_overrides_wiki_text_without_losing_stats(self) -> None:
        rows = [
            MoveRow(
                id="7",
                name_zh="旧火焰拳",
                name_ja="",
                name_en="",
                type="火",
                category="物理",
                pp="16",
                power="75",
                accuracy="100%",
                description="旧说明",
                available="✔",
                in_text_export="",
            )
        ]
        merged = merge_move_text(
            rows,
            [
                {
                    "id": "7",
                    "name_sch": "火焰拳",
                    "name_jpn": "ほのおのパンチ",
                    "name_usa": "Fire Punch",
                    "description_sch": "有10%的概率使对手灼伤。",
                }
            ],
        )
        self.assertEqual(merged[0].name_zh, "火焰拳")
        self.assertEqual(merged[0].power, "75")
        self.assertEqual(merged[0].in_text_export, "✔")

    def test_move_metadata_fills_gaps_without_restoring_old_provenance(self) -> None:
        old = MoveRow(
            id="157", name_zh="岩崩", name_ja="いわなだれ", name_en="Rock Slide",
            type="岩石", category="物理", pp="12", power="75", accuracy="90%",
            description="30%畏缩", available="✔", in_text_export="✔",
        )
        current = replace(old, name_ja="", power="", accuracy="95%", description="20%畏缩",
                          available="", in_text_export="")
        with TemporaryDirectory() as directory:
            previous = Path(directory) / "moves.tsv"
            write_tsv(previous, [old])
            merged = retain_move_metadata([current], previous)
        self.assertEqual(merged, [replace(current, name_ja="いわなだれ", power="75")])

    def test_item_article_thumbnail_retains_original_icon_filename(self) -> None:
        icon = quote("Bag_讲究头带_Champions_Sprite.png")
        html = f"""
            <table><tr><th>图标</th><th>中文</th><th>日文</th><th>英文</th><th>道具说明</th></tr>
            <tr><td><a href="/wiki/讲究头带"><img src="/wiki/thumb/8/8e/{icon}/40px-{icon}"></a></td>
            <td>讲究头带</td><td>こだわりハチマキ</td><td>Choice Band</td><td>提高攻击。</td></tr></table>
        """
        item, = parse_items(html)
        self.assertEqual(item.icon_file, "Bag_讲究头带_Champions_Sprite.png")

    def test_wiki_only_item_is_preserved_and_marked(self) -> None:
        rows = [
            ItemRow(
                section="票券",
                id="",
                icon_file="ticket.png",
                name_zh="训练券",
                name_ja="",
                name_en="",
                description="",
                in_text_export="",
            )
        ]
        merged = merge_item_text(rows, [])
        self.assertEqual(merged[0].name_zh, "训练券")
        self.assertEqual(merged[0].in_text_export, "✘")

    def test_export_ability_missing_from_wiki_is_appended(self) -> None:
        merged = merge_ability_text(
            [],
            [
                {
                    "id": "313",
                    "name_sch": "鳗鳗高升",
                    "name_jpn": "うなぎのぼり",
                    "name_usa": "Eel-evating",
                    "description_sch": "会变为不在地面上。",
                }
            ],
        )
        self.assertEqual(merged[0].id, "313")
        self.assertEqual(merged[0].section, "游戏解包")
        self.assertEqual(merged[0].in_text_export, "✔")

    def test_game_pokemon_name_overrides_national_fallback(self) -> None:
        champions = [
            {
                "number": "0006",
                "form": "",
                "zh": "Wiki喷火龙",
                "normal_icon": "normal.png",
                "shiny_icon": "shiny.png",
            }
        ]
        national = {
            "0006": NationalName("0006", "", "旧喷火龙", "旧リザードン", "Old Charizard")
        }
        game = {
            "0006": NationalName("0006", "", "喷火龙", "リザードン", "Charizard")
        }
        entry = enrich_entries(champions, national, game)[0]
        self.assertEqual((entry.zh, entry.ja, entry.en), ("喷火龙", "リザードン", "Charizard"))


if __name__ == "__main__":
    unittest.main()
