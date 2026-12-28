import csv
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.collectors import export_game_text as game


class GameTextExportTests(unittest.TestCase):
    def test_csv_joins_by_label_and_preserves_locale_parameters(self):
        def row(key, text):
            return {"LabelName": key, "OriginalText": text}

        def read(name):
            with (folder / name).open(encoding="utf-8", newline="") as file:
                return list(csv.DictReader(file))

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for index, code in enumerate(game.LANGUAGES):
                data = {"item_ticket": [row("item_ticket_1", code)], "item_ticket_info": [],
                        "monsname_syn": [row("MONSNAME_006", code)]}
                for _, names, infos in game.TABLES:
                    data[names] = [row(f"{names.upper()}_00{n}", code + str(n)) for n in (1, 2)]
                    if index:
                        data[names].reverse()
                    data[infos] = [row(f"{infos.upper()}_001", code + "\n1")]
                data["wazainfo_syn"].append(row("WAZAINFO_SYN_174_00", code))
                for key in ("btl_set", "btl_std", "btl_attack_syn"):
                    data[key] = [dict(row("same", code), Index=0, LabelHash=1, TextInfos=[index])]
                (folder / f"{code}.json").write_text(json.dumps(data), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                game.export_csv(folder)
            pokemon = read("pokemon_names.csv")[0]
            for code in game.LANGUAGES:
                self.assertEqual(pokemon[f"name_{code}"], code)
            self.assertEqual(read("moves.csv")[0]["name_usa"], "usa1")
            self.assertEqual(read("items.csv")[0]["description_jpn"], "jpn\n1")
            self.assertEqual(read("move_description_variants.csv")[0]["description_tch"], "tch")
            rows = read("text_templates.csv")
            self.assertEqual(len(rows), 3 * len(game.LANGUAGES))
            self.assertEqual({r["language"] for r in rows}, set(game.LANGUAGES))
            self.assertEqual({r["dataset"] for r in rows}, {"btl_set", "btl_std", "btl_attack_syn"})
            for r in rows:
                self.assertEqual(r["language"], r["original_text"])
                self.assertEqual(json.loads(r["text_infos_json"]), [game.LANGUAGES.index(r["language"])])

    def test_duplicate_labels_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            game.texts([{"LabelName": "X", "OriginalText": "A"}] * 2)
