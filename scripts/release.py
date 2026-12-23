"""Build validated release assets and publish a complete bundle last."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import download
from scripts import release_notes, rules, catalog as db, changes, derive, locales, team_pool, export_protocol

DIST = ROOT / "dist"


def load(name):
    return json.loads((ROOT / name).read_bytes(), object_pairs_hook=rules.unique)


def read(name):
    path = ROOT / name
    if (not re.fullmatch(r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*\.[a-z]+", name)
            or path.resolve() != path or not path.is_file()):
        raise ValueError(f"Unsafe input: {name}")
    raw = path.read_bytes()
    return raw if path.suffix in (".png", ".webp") else raw.replace(b"\r\n", b"\n")


def refresh_core(version):
    """Refresh only core, text and icon digests after reviewing changes to the source tables."""
    lock = derive.generate(write=True)
    locales.verify()
    meta = load("manifest.json")
    meta["game_build"] = "{version} ({build})".format(**lock["game"])
    meta["sources_sha256"] = db.digest(lock)
    sources = {}
    for folder in ("pokemon", "battle", "icons"):
        for p in sorted((ROOT / folder).rglob("*")):
            key = p.relative_to(ROOT).as_posix()
            if (p.is_file() and p.suffix != ".md" and not key.startswith("battle/rules/")
                    and key not in rules.mechanics.RESOURCES):
                sources[key] = sha256(read(key)).hexdigest()
    meta.update(schema=8, version=download.version(version), counts=db.counts(), files=dict(sorted(sources.items())))
    (ROOT / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def sources():
    data = load("manifest.json")
    catalog = load("battle/rules/manifest.json")
    config = load("release.json")
    locales.verify()
    lock = derive.generate()
    if (data["schema"] != 8 or rules.build(catalog["version"]) != catalog
            or data["game_build"] != "{version} ({build})".format(**lock["game"])
            or data["sources_sha256"] != db.digest(lock)):
        raise ValueError("Stale manifest or incompatible rules")
    versions = dict(core=data["version"], icons=config["icons"], text=config["text"],
                    rules=catalog["version"], teams=config["teams"], full=config["bundle"])
    parts = {k: {} for k in versions}
    checks = dict(data["files"])
    rule_files = {"battle/rules/" + k: v for k, v in catalog["files"].items()}
    rule_files.update(catalog["resources"])
    if checks.keys() & rule_files.keys():
        raise ValueError("Overlapping package manifests")
    for name, expected in (checks | rule_files).items():
        raw = read(name)
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f"Bad SHA-256: {name}")
        if name in rule_files:
            part = "rules"
        elif name == "battle/text.json" or name.startswith("battle/locales/"):
            part = "text"
        elif name.startswith("icons/"):
            part = "icons"
        elif name.startswith(("pokemon/", "battle/")):
            part = "core"
        else:
            raise ValueError(f"Unexpected file: {name}")
        parts[part][name] = raw
    actual = {p.relative_to(ROOT).as_posix() for folder in ("battle", "icons", "pokemon")
              for p in (ROOT / folder).rglob("*") if p.is_file() and p.suffix != ".md"}
    expected = set(checks) | set(rule_files) | {"battle/rules/manifest.json"}
    if actual != expected or not all(parts[k] for k in ("core", "text", "icons", "rules")):
        raise ValueError(f"Check package contents: {actual ^ expected}")
    parts["rules"]["battle/rules/manifest.json"] = read("battle/rules/manifest.json")
    parts["teams"].update(team_pool.verified_files())
    parts["teams"]["teams/NOTICE.txt"] = read("teams/NOTICE.txt")
    parts["full"] = {**parts["teams"], **parts["core"], **parts["text"], **parts["icons"], **parts["rules"],
                     "manifest.json": read("manifest.json")}
    return versions, parts


def build(dest, previous=None):
    versions, parts = sources()
    dest.mkdir(parents=True, exist_ok=True)
    changes.report(dest, parts["full"], versions["full"], previous,
                   initial=previous is None and versions["full"] == "1.0.0")
    (dest / "reports").mkdir(exist_ok=True)
    (dest / "reports/coverage.json").write_bytes(download.encoded(rules.coverage()))
    (dest / "reports/parameters.md").write_bytes(export_protocol.manual().encode())
    index = {"schema": 3, "bundle": versions["full"], "packages": {}}
    for name, files in parts.items():
        ver = versions[name]
        folder = dest / name
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (name + ".zip")
        with ZipFile(path, "w") as z:
            for key, raw in sorted(files.items()):
                info = ZipInfo(key, date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                z.writestr(info, raw, compress_type=ZIP_DEFLATED, compresslevel=6)
        entry = dict(version=ver, url=download.url(name, ver), bytes=path.stat().st_size,
                     sha256=sha256(path.read_bytes()).hexdigest())
        if name in ("rules", "teams", "text"):
            entry["requires_core"] = versions["core"]
        index["packages"][name] = entry
        (folder / "manifest.json").write_bytes(download.encoded({
            "name": name, **entry, "files": {k: sha256(v).hexdigest() for k, v in files.items()}}))
        print(f"{name} {ver}: {len(files)} files, {entry['bytes']} bytes")
    download.validate(index)
    (dest / "full/download.py").write_bytes(read("download.py"))
    (dest / "full/versions.json").write_bytes(download.encoded(index))
    return index


def run(*cmd):
    return subprocess.check_output(cmd, cwd=ROOT, text=True).strip()


def publish(index, tag):
    if tag != "bundle-v" + index["bundle"] or not re.fullmatch(r"bundle-v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Tag must match release.json bundle")
    commit = run("git", "rev-parse", "HEAD")
    tags = set(run("git", "tag", "--list").splitlines())
    if tag not in tags or run("git", "rev-parse", tag + "^{commit}") != commit:
        raise ValueError("Expected checkout of bundle tag")
    # Check all existing versions before creating any release. Never replace an asset.
    releases = json.loads(run("gh", "api", "--paginate", "--slurp", "repos/{owner}/{repo}/releases?per_page=100"))
    existing = {r["tag_name"]: r for page in releases for r in page}
    pending = []
    for name, entry in index["packages"].items():
        ref = download.PREFIX[name] + entry["version"]
        folder = DIST / name
        assets = [folder / (name + ".zip"), folder / "manifest.json"]
        if name == "full":
            assets += [folder / "versions.json", folder / "download.py"]
            if ref not in existing:
                assets += [DIST / "reports" / f for f in ("changes.json", "changes.md", "parameters.md", "release.md")]
        if ref in existing:
            release = existing[ref]
            hashes = {a["name"]: a.get("digest") for a in release["assets"]}
            if release["draft"] or any(hashes.get(p.name) != "sha256:" + sha256(p.read_bytes()).hexdigest()
                                       for p in assets):
                raise ValueError(f"{ref} already exists with different assets. Bump its version.")
            print("Reusing", ref)
            continue
        if ref in tags:
            paths = {"core": ["pokemon", "battle", ":(exclude)battle/rules",
                              ":(exclude)battle/text.json", ":(exclude)battle/locales",
                              *[":(exclude)" + r for r in rules.mechanics.RESOURCES]],
                     "text": ["battle/text.json", "battle/locales"],
                     "icons": ["icons"], "teams": ["teams", "sources/vgcpastes", "sources/battleteamtrace.json.gz", "sources/pokemonchamp.json.gz"], "rules": ["battle/rules", *rules.mechanics.RESOURCES],
                     "full": ["."]}[name]
            if run("git", "diff", "--name-only", ref, "HEAD", "--", *paths):
                raise ValueError(f"{ref} points to different data")
        pending.append((name, ref, assets))
    # versions.json sorts keys, so never depend on dict order for publication.
    for name, ref, assets in sorted(pending, key=lambda item: item[0] == "full"):
        options = ["--verify-tag"] if ref in tags else ["--target", commit]
        notes = DIST / "reports/release.md"
        if name != "full":
            notes = DIST / "reports" / (name + ".md")
            notes.write_text(f"{name}.zip 解压后保留仓库相对路径。下载校验值见 manifest.json。\n\n"
                             + (DIST / "reports/release.md").read_text(encoding="utf8"), encoding="utf8")
        print(run("gh", "release", "create", ref, *map(str, assets), *options,
                  "--latest=" + ("true" if name == "full" else "false"),
                  "--title", f"Champions {name} {index['packages'][name]['version']}", "--notes-file", str(notes)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", metavar="BUNDLE_TAG")
    mode.add_argument("--check-release", action="store_true")
    mode.add_argument("--refresh-core", metavar="VERSION")
    parser.add_argument('--previous', type=Path, help='Compare against this earlier complete bundle')
    args = parser.parse_args()
    if args.refresh_core:
        refresh_core(args.refresh_core)
        sys.exit(0)
    if args.publish and args.previous:
        parser.error("Published releases require the official baseline")
    if args.publish or args.check_release:
        if args.publish and args.publish != "bundle-v" + load("release.json")["bundle"]:
            parser.error("Tag must match release.json bundle")
        previous = (release_notes.verified(args.previous) if args.previous else
                    release_notes.baseline(run, DIST / "baseline"))
        index = build(DIST, previous[1] if previous else None)
        if not release_notes.generate(ROOT, DIST, previous, index):
            print("Already released, verified unchanged packages")
            sys.exit(0)
    else:
        index = build(DIST, args.previous)
    if args.publish:
        publish(index, args.publish)
