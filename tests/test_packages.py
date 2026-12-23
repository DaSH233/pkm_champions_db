from hashlib import sha256
import json
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import download
from scripts import release


class Packages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.dist = Path(cls.tmp.name) / "dist"
        cls.index = release.build(cls.dist)

    def test_first_release_ignores_cached_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp)
            reports = dest / "reports"
            reports.mkdir()
            (reports / "previous.zip").write_bytes(b"stale preview")
            current = json.loads((self.dist / "full/versions.json").read_bytes())
            for name, entry in current["packages"].items():
                if name != "core":
                    entry["version"] = "1.0.0"
            current["bundle"] = "1.0.0"
            release.changes.report(dest, release.sources()[1]["full"], "1.0.0", initial=True)
            self.assertTrue(release.release_notes.generate(release.ROOT, dest, None, current))
            self.assertIsNone(json.loads((reports / "changes.json").read_bytes())["previous_bundle"])
            self.assertNotIn("→", (reports / "release.md").read_text(encoding="utf8"))
            current["packages"]["rules"]["version"] = "1.0.1"
            with self.assertRaisesRegex(ValueError, "initial modules"):
                release.release_notes.generate(release.ROOT, dest, None, current)

    def test_bundle_last_with_serialized_index(self):
        index = json.loads((self.dist / "full/versions.json").read_bytes())
        tag = "bundle-v" + index["bundle"]
        created = []
        with tempfile.TemporaryDirectory() as temp:
            dist = Path(temp)
            (dist / "reports").mkdir()
            (dist / "reports/release.md").write_text("Release notes", encoding="utf8")

            def commands(*args):
                if args[:2] == ("git", "tag"):
                    return tag
                if args[:2] == ("git", "diff"):
                    return ""
                if args[:2] == ("git", "rev-parse"):
                    return "head"
                if args[:2] == ("gh", "api"):
                    return "[[]]"
                self.assertEqual(args[:3], ("gh", "release", "create"))
                self.assertEqual(args[-2], "--notes-file")
                self.assertIn("Release notes", Path(args[-1]).read_text(encoding="utf8"))
                created.append(args[3])
                if args[3] == tag:
                    self.assertIn(str(dist / "reports/changes.json"), args)
                return args[3]

            with patch.object(release, "run", commands), patch.object(release, "DIST", dist):
                release.publish(index, tag)
            self.assertEqual(created[-1], tag)
            self.assertEqual(len(created), len(index["packages"]))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.cache = self.base / "cache"
        self.lock = self.base / "champions.lock.json"
        self.calls = []
        mock = patch.object(download, "read_url", self.fetch)
        mock.start()
        self.addCleanup(mock.stop)

    def fetch(self, address, limit):
        self.calls.append(address)
        if address.endswith("/versions.json"):
            return download.encoded(self.index)
        for name, entry in self.index["packages"].items():
            if address in (entry["url"], entry["url"].rsplit("/", 1)[0] + "/manifest.json"):
                return (self.dist / name / address.split("/")[-1]).read_bytes()
        self.fail(address)

    def test_readme_links(self):
        readme = (release.ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"({download.BASE})", readme)
        self.assertIn(f"**DB {self.index['bundle']}**", readme)
        self.assertNotIn("数据说明", readme)
        self.assertIn(f"({download.BASE}/latest/download/full.zip)", readme)
        rows = re.findall(r"^\| [^|]+ \| [^|]+ \| \[([a-z]+)\.zip · ([^\]]+)\]\(([^)]+)\) \|$", readme, re.M)
        packages = self.index["packages"]
        self.assertCountEqual([name for name, _, _ in rows], packages.keys())
        for name, version, url in rows:
            self.assertEqual(version, packages[name]["version"])
            self.assertEqual(url, packages[name]["url"])
            self.assertTrue((self.dist / name / (name + ".zip")).is_file())
        bundle = packages["full"]["url"].rsplit("/", 1)[0]
        for filename in ("versions.json", "download.py"):
            self.assertIn(f"({bundle}/{filename})", readme)

    def test_teams_is_optional_and_independently_pinned(self):
        version = self.index['packages']['teams']['version']
        download.pin(self.lock, ['teams@'+version])
        root = download.sync(self.lock,self.cache)
        for name in ['manifest.json', 'NOTICE.txt']:
            self.assertEqual((root/'teams'/name).read_bytes(), release.read('teams/'+name))
        for mode in ('singles', 'doubles'):
            for reg in ('ma', 'mb', 'mc', 'md'):
                path = f'teams/{mode}/{reg}.json'
                self.assertEqual((root/path).read_bytes(), release.read(path))
                self.assertFalse((root/f'teams/{reg}.json').exists())
        self.assertFalse((root/'teams/templates.json').exists())
        self.assertFalse((root/'battle').exists())
        download.pin(self.lock, ['core','rules'])
        self.assertFalse((download.sync(self.lock,self.cache)/'teams').exists())
        download.pin(self.lock, ['core','rules','teams'])
        self.assertTrue((download.sync(self.lock,self.cache)/'teams/doubles/md.json').exists())
        lock = json.loads(self.lock.read_bytes())
        lock['packages']['teams']['requires_core']='2.0.0'
        with self.assertRaises(ValueError):
            download.validate(lock)

    def test_text_is_independent_and_preserves_legacy_path(self):
        download.pin(self.lock, ['text@' + self.index['packages']['text']['version']])
        text = download.sync(self.lock, self.cache)
        self.assertEqual((text / 'battle/text.json').read_bytes(), release.read('battle/text.json'))
        self.assertFalse((text / 'pokemon').exists())
        self.assertFalse((text / 'battle/moves.json').exists())
        for lang in ('sch', 'tch', 'usa', 'jpn'):
            data = json.loads((text / f'battle/locales/{lang}.json').read_bytes())
            self.assertEqual((len(data['rows']), len(data['ui_rows'])), (882, 381))
        download.pin(self.lock, ['core'])
        core = download.sync(self.lock, self.cache)
        self.assertFalse((core / 'battle/text.json').exists())
        self.assertFalse((core / 'battle/locales').exists())
        download.pin(self.lock, ['core', 'text'], self.index['bundle'])
        both = download.sync(self.lock, self.cache)
        self.assertTrue((both / 'battle/text.json').is_file())
        self.assertTrue((both / 'battle/moves.json').is_file())
        self.assertEqual(download.sync(self.lock, self.cache, True), both)
        with self.assertRaisesRegex(ValueError, 'text requires core'):
            download.validate({'schema': 3, 'packages': {
                'text': self.index['packages']['text'],
                'core': dict(self.index['packages']['core'], version='1.3.1-r11',
                             url=download.url('core', '1.3.1-r11'))}})

    def test_round_trip(self):
        download.pin(self.lock, ["core", "rules"], self.index["bundle"])
        root = download.sync(self.lock, self.cache)
        self.assertFalse((root / "icons").exists())
        self.assertTrue((root / "battle/rules/lab_damage.lua").exists())
        self.assertEqual((root / "pokemon/dex.json").read_bytes(), release.read("pokemon/dex.json"))
        self.assertEqual(len(self.calls), 3)
        dex = json.loads((root / "pokemon/dex.json").read_bytes())
        mapping = json.loads((root / "pokemon/game_to_battle.json").read_bytes())
        self.assertNotIn("battle_form_id", dex["0670"]["forms"]["005"])
        self.assertEqual(set(mapping), {n+":"+f for n, s in dex.items() for f in s["forms"]})
        for name in ("moves.json", "abilities.json", "natures.json"):
            self.assertTrue((root / "battle" / name).is_file())
        self.assertFalse((root / "sources").exists())
        self.assertIsNone(mapping["0778:002"])
        profiles = json.loads((root / "battle/forms.json").read_bytes())
        self.assertEqual(profiles["0359:002"]["stats"][-1], 151)
        self.assertEqual(mapping["0670:001"], "0670:000")
        self.assertEqual(mapping["0670:005"], "0670:001")
        self.assertEqual(profiles["0670:000"], {"status": "unavailable"})
        self.assertEqual(profiles["0670:001"]["status"], "selectable")
        self.assertEqual(profiles["0670:002"]["status"], "battle_only")
        self.assertEqual(mapping["0676:007"], "0676:000")
        self.assertIn("0676:000", profiles)
        self.assertNotIn("0676:007", profiles)
        self.assertFalse((root / "pokemon/forms.csv").exists())
        self.assertIn("0727:000", json.loads((root / "battle/learnsets.json").read_bytes()))
        self.assertEqual(json.loads((root / "battle/rules/manifest.json").read_bytes())["schema"], 5)
        original = self.lock.read_bytes()
        download.pin(self.lock, ["core"])
        self.assertFalse((download.sync(self.lock, self.cache) / "battle/rules").exists())
        self.assertEqual(len(self.calls), 4)
        self.lock.write_bytes(original)
        self.assertEqual(download.sync(self.lock, self.cache, True), root)
        self.assertEqual(len(self.calls), 4)
        (root / "pokemon/dex.json").write_text("edited")
        with self.assertRaises(ValueError):
            download.sync(self.lock, self.cache, True)

    def test_exact_modules_and_lock_protection(self):
        entries = self.index["packages"]
        download.pin(self.lock, [f"{name}@{entries[name]['version']}" for name in ("core", "rules")])
        self.assertTrue(all("latest" not in addr for addr in self.calls))
        self.assertEqual(set(json.loads(self.lock.read_bytes())["packages"]), {"rules", "core"})
        with self.assertRaises(ValueError):
            download.pin(self.lock, ["full", "icons"])
        self.lock.write_bytes(b'{"schema": 2}')
        with self.assertRaises(ValueError):
            download.pin(self.lock, ["core"])
        self.assertEqual(self.lock.read_bytes(), b'{"schema": 2}')

    def test_full_and_reproducible(self):
        self.assertEqual(release.build(self.base / "second"), self.index)
        download.pin(self.lock, ["full"])
        root = download.sync(self.lock, self.cache)
        self.assertTrue((root / "manifest.json").is_file())
        for name, assets in release.sources()[1].items():
            with ZipFile(self.dist / name / (name + ".zip")) as z:
                self.assertEqual(set(z.namelist()), set(assets))
                for key, data in assets.items():
                    self.assertEqual(z.read(key), data)
                    self.assertEqual((root / key).read_bytes(), data)

    def test_corruption_and_invalid_locks(self):
        download.pin(self.lock, ["core", "rules"])
        meta = json.loads(self.lock.read_bytes())
        with patch.object(download, "read_url", return_value=b"bad"):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                download.sync(self.lock, self.cache)
        self.assertEqual(list(self.cache.iterdir()), [])
        for field, value in (("requires_core", "99.0.0"), ("url", "https://example.com/rules.zip")):
            changed = json.loads(download.encoded(meta))
            changed["packages"]["rules"][field] = value
            with self.assertRaises(ValueError):
                download.validate(changed)

    def test_traversal_and_duplicates(self):
        self.cache.mkdir()
        for name in ("../outside", "/outside", "a\\b", "A.json"):
            archive = self.base / "file.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("a.json", b"ok")
                z.writestr(name, b"no")
            with self.assertRaises(ValueError):
                download.unpack([archive], self.cache)
        self.assertFalse((self.base / "outside").exists())

    def test_published_hash_guard(self):
        tag = "bundle-v" + self.index["bundle"]
        releases = []
        for name, entry in self.index["packages"].items():
            assets = [{"name": p.name, "digest": "sha256:" + sha256(p.read_bytes()).hexdigest()}
                      for p in (self.dist / name).iterdir()]
            releases.append(dict(tag_name=download.PREFIX[name] + entry["version"], draft=False, assets=assets))
        def commands(*args):
            if args[:2] == ("git", "tag"):
                return tag
            if args[:2] == ("git", "rev-parse"):
                return "head"
            if args[:2] == ("gh", "api"):
                return json.dumps([releases])
            self.fail(args)
        with patch.object(release, "run", commands), patch.object(release, "DIST", self.dist):
            release.publish(self.index, tag)
            releases[0]["assets"][0]["digest"] = None
            with self.assertRaisesRegex(ValueError, "different assets"):
                release.publish(self.index, tag)
            with self.assertRaisesRegex(ValueError, "Tag must match"):
                release.publish(self.index, "wrong")


if __name__ == "__main__":
    unittest.main()
