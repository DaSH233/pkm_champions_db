from hashlib import sha256
import json
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import download
from scripts import locales, build_db as release, release_gate


class Packages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.dist = Path(cls.tmp.name) / "dist"
        cls.index = release.build(cls.dist)

    def test_stable_gate_uses_reviewed_index_and_six_verified_packages(self):
        tag = "bundle-v" + self.index["bundle"]
        paths = [self.dist / name / (name + ".zip") for name in self.index["packages"]]
        prior = self.index, self.dist / "full/full.zip"
        with tempfile.TemporaryDirectory() as tmp, patch.object(release, "DIST", Path(tmp)), \
                patch.object(release.sys, "argv", ["publish_db.py", "--publish-merged"]) as argv, \
                patch.object(release.release_notes, "baseline", return_value=prior) as download, \
                patch.object(release_gate, "stable_baseline") as remote, \
                patch.object(release.guard, "clean", return_value="a"*40), \
                patch.object(release.guard, "check_head"), patch.object(release.guard, "audit"), \
                patch.object(release.build_checks, "check") as checks, \
                patch.object(release, "publish") as publish:
            def baseline(proposed):
                self.assertEqual(proposed, tag)
                return tag, release_gate.asset_hashes(paths), None, None
            remote.side_effect = baseline
            with patch.object(release_gate, "stable_plan", wraps=release_gate.stable_plan) as plan:
                release.main(publishing=True)
                inputs = plan.call_args.args[1]
            remote.side_effect = None
            remote.return_value = tag, release_gate.asset_hashes(paths), inputs, release_gate.payload(paths)
            with patch.object(release, "build") as build:
                release.main(publishing=True)
                build.assert_not_called()
            argv.append("--force-build")
            release.main(publishing=True)
            self.assertEqual(checks.call_count, 3)
            checks.assert_called_with(stable=True)
            self.assertEqual(download.call_count, 2)
            publish.assert_not_called()

    def test_first_release_ignores_cached_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp)
            reports = dest / "reports"
            reports.mkdir()
            (reports / "previous.zip").write_bytes(b"stale preview")
            current = json.loads((self.dist / "full/versions.json").read_bytes())
            for name, entry in current["packages"].items():
                if name not in ("core", "text", "full"):
                    entry["version"] = "1.0.0"
            current["bundle"] = current["packages"]["full"]["version"] = "1.3.1-r1"
            release.changes.report(dest, release.sources()[1]["full"], current["bundle"], initial=True)
            self.assertTrue(release.release_notes.generate(release.ROOT, dest, None, current))
            self.assertIsNone(json.loads((reports / "changes.json").read_bytes())["previous_bundle"])
            self.assertEqual((reports / "release.md").read_text(encoding="utf8"),
                             release.release_notes.changes_only(release.release_notes.summary(release.ROOT, current["bundle"])))
            current["packages"]["rules"]["version"] = "1.0.1"
            with self.assertRaisesRegex(ValueError, "initial modules"):
                release.release_notes.generate(release.ROOT, dest, None, current)

    def test_merge_creates_a_new_release_at_the_checked_main_commit(self):
        index = self.index
        tag = "bundle-v" + index["bundle"]
        with patch.object(release, "run", side_effect=["head", "", "[[]]", "created"]) as run, \
                patch.object(release, "DIST", self.dist), \
                patch.object(release.guard, "check_head"), patch.object(release.guard, "readback"), \
                patch.object(release.release_notes, "check_index") as check:
            release.publish(index, tag, merged=True)
            check.assert_called_once_with(release.ROOT, index)
            args = run.call_args.args
            self.assertEqual(args[:4], ("gh", "release", "create", tag))
            self.assertEqual(args[args.index("--target") + 1], "head")
            self.assertNotIn("--prerelease", args)
        with patch.object(release, "run", side_effect=["head", ""]), \
                patch.object(release.guard, "check_head", side_effect=ValueError("merged main")):
            with self.assertRaisesRegex(ValueError, "merged main"):
                release.publish(index, tag, merged=True)

    def test_one_release_with_only_six_zip_assets(self):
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
                    self.assertIn("--latest=true", args)
                    self.assertIn("--verify-tag", args)
                    expected = [str(dist / name / f"{name}.zip") for name in sorted(download.PACKAGES)]
                    self.assertEqual(list(args[4:args.index("--verify-tag")]), expected)
                return args[3]

            release.release_notes.check_index(dist, index, write=True)
            with (patch.object(release, "run", commands), patch.object(release, "DIST", dist),
                  patch.object(release, "ROOT", dist), patch.object(release.guard, "check_head"),
                  patch.object(release.guard, "readback") as readback):
                release.publish(index, tag)
                readback.assert_called_once()
            self.assertEqual(created, [tag])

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
        if address == download.LATEST:
            return download.encoded(dict(tag_name='bundle-v' + self.index['bundle'], draft=False, prerelease=False))
        if address == download.index_url(self.index['bundle']):
            return download.encoded(self.index)
        for name, entry in self.index["packages"].items():
            if address == entry["url"]:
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
            manifest = json.loads((self.dist / name / f"{name}.manifest.json").read_bytes())
            self.assertEqual(manifest.pop("name"), name)
            self.assertTrue(manifest.pop("files"))
            self.assertEqual(manifest, packages[name])
        usage = (release.ROOT / "USAGE.md").read_text(encoding="utf-8")
        for entry in packages.values():
            self.assertIn(f"({entry['url']})", usage)
        for address in (download.index_url(self.index["bundle"]), download.RAW + "/download.py"):
            self.assertIn(f"({address})", readme)
            self.assertIn(f"({address})", usage)
        for doc in (readme, usage):
            links = re.findall(r"/releases/(?:latest/download|download/bundle-v[^/]+)/([^)]+)\)", doc)
            self.assertTrue(all(link.endswith(".zip") for link in links))

    def test_latest_index_is_pinned_and_validated(self):
        self.assertEqual(download.release_index(), self.index)
        self.assertEqual(self.calls, [download.LATEST, download.index_url(self.index['bundle'])])
        with self.assertRaisesRegex(ValueError, 'Wrong or incomplete'), \
                patch.object(download, 'read_url', return_value=download.encoded(self.index)):
            download.release_index('1.3.1-r999')
        with self.assertRaisesRegex(ValueError, 'stable bundle'), \
                patch.object(download, 'read_url', return_value=download.encoded(dict(tag_name='bundle-v1.3.1-r1',
                                                                                    draft=True, prerelease=False))):
            download.release_index()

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

    def test_text_contains_only_locales_and_notices(self):
        download.pin(self.lock, ['text@' + self.index['packages']['text']['version']])
        text = download.sync(self.lock, self.cache)
        self.assertEqual({p.relative_to(text).as_posix() for p in text.rglob('*') if p.is_file()},
                         {f'battle/locales/{lang}.json' for lang in (*locales.LANGUAGES, 'coverage')} |
                         {f'licenses/text/{name}' for name in release.NOTICES})
        self.assertFalse((text / 'pokemon').exists())
        self.assertFalse((text / 'battle/moves.json').exists())
        for lang in locales.LANGUAGES:
            data = json.loads((text / f'battle/locales/{lang}.json').read_bytes())
            self.assertEqual(data['language'], lang)
            self.assertEqual((len(data['rows']), len(data['ui_rows'])), (884, 381))
        download.pin(self.lock, ['core'])
        core = download.sync(self.lock, self.cache)
        self.assertFalse((core / 'battle/text.json').exists())
        self.assertFalse((core / 'battle/locales').exists())
        download.pin(self.lock, ['core', 'text'], self.index['bundle'])
        both = download.sync(self.lock, self.cache)
        self.assertTrue((both / 'battle/locales/sch.json').is_file())
        self.assertTrue((both / 'battle/moves.json').is_file())
        self.assertEqual(download.sync(self.lock, self.cache, True), both)
        with self.assertRaisesRegex(ValueError, 'text requires core'):
            download.validate(dict(self.index, packages={
                'text': self.index['packages']['text'],
                'core': dict(self.index['packages']['core'], version='1.3.1-r11')}))

    def test_release_urls_and_revisions(self):
        bundle = self.index['bundle']
        for name, entry in self.index['packages'].items():
            self.assertEqual(entry['url'], f'{download.BASE}/download/bundle-v{bundle}/{name}.zip')
        for bad in ('3.0.0', '1.3.1-r0', '1.3.1-r01'):
            with self.assertRaises(ValueError):
                download.bundle_version(bad)
        for name in ('core', 'text', 'full'):
            invalid = dict(self.index['packages'][name], version='1.3.1')
            with self.assertRaisesRegex(ValueError, 'Invalid version'):
                download.validate(dict(self.index, packages={name: invalid}))
        invalid = dict(self.index['packages']['text'], url=download.url('text', '1.3.1-r999'))
        with self.assertRaisesRegex(ValueError, 'Unexpected package URL'):
            download.validate(dict(self.index, packages={'text': invalid}))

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
        self.assertEqual(len(self.calls), 5)
        self.lock.write_bytes(original)
        self.assertEqual(download.sync(self.lock, self.cache, True), root)
        self.assertEqual(len(self.calls), 5)
        (root / "pokemon/dex.json").write_text("edited")
        with self.assertRaises(ValueError):
            download.sync(self.lock, self.cache, True)

    def test_exact_modules_and_lock_protection(self):
        entries = self.index["packages"]
        download.pin(self.lock, [f"{name}@{entries[name]['version']}" for name in ("core", "rules")], self.index["bundle"])
        self.assertEqual(self.calls, [download.index_url(self.index['bundle'])])
        with self.assertRaisesRegex(ValueError, "unavailable"):
            download.pin(self.lock, ["text@1.3.1-r99"], self.index["bundle"])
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
        self.assertFalse((root / "battle/text.json").exists())
        for name, assets in release.sources()[1].items():
            with ZipFile(self.dist / name / (name + ".zip")) as z:
                self.assertEqual(set(z.namelist()), set(assets))
                for key, data in assets.items():
                    self.assertEqual(z.read(key), data)
                    target = Path(key).name if key.startswith("licenses/") else key
                    self.assertEqual((root / target).read_bytes(), data)

    def test_notices_in_archives_and_standalone_download(self):
        notices = {"LICENSE", "DATA_LICENSE.md", "THIRD_PARTY_NOTICES"}
        for name in self.index["packages"]:
            folder = self.dist / name
            prefix = "" if name == "full" else f"licenses/{name}/"
            manifest = json.loads((folder / f"{name}.manifest.json").read_bytes())
            with ZipFile(folder / f"{name}.zip") as z:
                paths = {p for p in z.namelist() if Path(p).name in notices}
                self.assertEqual(paths, {prefix + n for n in notices})
                for path in paths:
                    original = release.read(Path(path).name)
                    self.assertEqual(z.read(path), original)
                    self.assertEqual(manifest["files"][path], sha256(original).hexdigest())
                    if name == "full":
                        self.assertEqual((folder / path).read_bytes(), original)
        script = (self.dist / "full/download.py").read_text(encoding="utf8")
        self.assertIn(release.read("LICENSE").decode().strip(),
                      "\n".join(line[2:] for line in script.splitlines() if line.startswith("#")))

    def test_notices_do_not_collide_in_combined_install(self):
        modules = sorted(download.PACKAGES - {"full"})
        download.pin(self.lock, modules)
        root = download.sync(self.lock, self.cache)
        for name in modules:
            for filename in release.NOTICES:
                path = root / "licenses" / name / filename
                self.assertEqual(path.read_bytes(), release.read(filename))
        self.assertEqual(download.sync(self.lock, self.cache, offline=True), root)

    def test_empty_notice_is_rejected(self):
        original = release.read
        with patch.object(release, "read", side_effect=lambda key: b" " if key == "DATA_LICENSE.md"
                          else original(key)):
            with self.assertRaisesRegex(ValueError, "Empty license"):
                release.notices()

    def test_notices_must_include_upstream_terms(self):
        original = release.read
        for filename in ("battle/NOTICE.txt", "teams/NOTICE.txt"):
            with patch.object(release, "read", side_effect=lambda key: b"updated terms" if key == filename
                              else original(key)):
                with self.assertRaisesRegex(ValueError, "Update THIRD_PARTY_NOTICES"):
                    release.notices()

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

    @patch.object(release.guard, "check_head")
    def test_published_hash_guard(self, check_head):
        tag = "bundle-v" + self.index["bundle"]
        assets = [{"name": p.name, "digest": "sha256:" + sha256(p.read_bytes()).hexdigest()}
                  for name in self.index["packages"] for p in (self.dist / name).glob("*.zip")]
        releases = [dict(tag_name=tag, draft=False, prerelease=False, assets=assets)]

        def commands(*args):
            if args[:2] == ("git", "tag"):
                return tag
            if args[:2] == ("git", "rev-parse"):
                return "head"
            if args[:2] == ("gh", "api"):
                return json.dumps([releases])
            self.fail(args)
        release.release_notes.check_index(self.base, self.index, write=True)
        with patch.object(release, "run", commands), patch.object(release, "DIST", self.dist), patch.object(release, "ROOT", self.base):
            release.publish(self.index, tag)
            releases[0]["assets"][0]["digest"] = None
            with self.assertRaisesRegex(ValueError, "different assets"):
                release.publish(self.index, tag)
            with self.assertRaisesRegex(ValueError, "Tag must match"):
                release.publish(self.index, "wrong")


if __name__ == "__main__":
    unittest.main()
