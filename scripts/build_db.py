"""Build and check Champions DB bundles without uploading."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import download
from scripts import build_checks, publish_guard as guard, release_notes, rules, catalog as db, changes, derive, locales, team_pool, export_protocol

DIST = ROOT / "dist"
NOTICES = ("LICENSE", "DATA_LICENSE.md", "THIRD_PARTY_NOTICES")


def load(name):
    return json.loads((ROOT / name).read_bytes(), object_pairs_hook=rules.unique)


def read(name):
    path = ROOT / name
    if ((name not in NOTICES and not re.fullmatch(r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*\.[a-z]+", name))
            or path.resolve() != path or not path.is_file()):
        raise ValueError(f"Unsafe input: {name}")
    raw = path.read_bytes()
    return raw if path.suffix in (".png", ".webp") else raw.replace(b"\r\n", b"\n")


def notices():
    files = {name: read(name) for name in NOTICES}
    if not all(raw.strip() for raw in files.values()):
        raise ValueError("Empty license or notice")
    for source in ("battle/NOTICE.txt", "teams/NOTICE.txt"):
        original = read(source).strip()
        if not original or original not in files["THIRD_PARTY_NOTICES"]:
            raise ValueError(f"Update THIRD_PARTY_NOTICES from {source}")
    return files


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
    meta.update(schema=9, version=download.version(version, game=True),
                counts=db.counts(), files=dict(sorted(sources.items())))
    (ROOT / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def sources():
    data = load("manifest.json")
    catalog = load("battle/rules/manifest.json")
    config = load("release.json")
    locales.verify()
    lock = derive.generate()
    if (data["schema"] != 9 or rules.build(catalog["version"]) != catalog
            or data["game_build"] != "{version} ({build})".format(**lock["game"])
            or data["sources_sha256"] != db.digest(lock)):
        raise ValueError("Stale manifest or incompatible rules")
    versions = dict(core=data["version"], icons=config["icons"], text=config["text"],
                    rules=catalog["version"], teams=config["teams"], full=config["bundle"])
    download.bundle_version(versions[download.BUNDLE])
    for name in ("core", "text", download.BUNDLE):
        if not download.version(versions[name], game=True).startswith(lock["game"]["version"] + "-r"):
            raise ValueError(f"{name} must match the game version")
    parts = {k: {} for k in versions if k != download.BUNDLE}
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
        elif name.startswith("battle/locales/"):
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
    parts[download.BUNDLE] = {path: raw for files in parts.values() for path, raw in files.items()}
    parts[download.BUNDLE]["manifest.json"] = read("manifest.json")
    # Subpackages can share an extraction directory without overlapping paths.
    # The complete archive needs only one copy of each notice.
    legal = notices()
    for name, files in parts.items():
        prefix = "" if name == download.BUNDLE else f"licenses/{name}/"
        files.update({prefix + filename: raw for filename, raw in legal.items()})
    return versions, parts


def fingerprint(prepared=None):
    versions, parts = prepared or sources()
    # Use the same validated, partitioned bytes as build(), including all notices.
    members = {name: {key: sha256(raw).hexdigest() for key, raw in files.items()}
               for name, files in parts.items()}
    return sha256(download.encoded([versions, members])).hexdigest()


def build(dest, previous=None, *, initial=False, prepared=None):
    versions, parts = prepared or sources()
    dest.mkdir(parents=True, exist_ok=True)
    changes.report(dest, parts[download.BUNDLE], versions[download.BUNDLE], previous, initial=initial)
    (dest / "reports").mkdir(exist_ok=True)
    (dest / "reports/coverage.json").write_bytes(download.encoded(rules.coverage()))
    (dest / "reports/parameters.md").write_bytes(export_protocol.manual().encode())
    index = {"schema": download.SCHEMA, "bundle": versions[download.BUNDLE], "packages": {}}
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
        entry = dict(version=ver, url=download.url(name, index["bundle"]), bytes=path.stat().st_size,
                     sha256=sha256(path.read_bytes()).hexdigest())
        if name in ("rules", "teams", "text"):
            entry["requires_core"] = versions["core"]
        index["packages"][name] = entry
        (folder / f"{name}.manifest.json").write_bytes(download.encoded({
            "name": name, **entry, "files": {k: sha256(v).hexdigest() for k, v in files.items()}}))
        print(f"{name} {ver}: {len(files)} files, {entry['bytes']} bytes")
    download.validate(index)
    for filename in NOTICES:
        (dest / download.BUNDLE / filename).write_bytes(parts[download.BUNDLE][filename])
    (dest / download.BUNDLE / "download.py").write_bytes(read("download.py"))
    (dest / download.BUNDLE / "versions.json").write_bytes(download.encoded(index))
    return index


def build_local(dest):
    """Produce a verified bundle and the module subsets used by local clients."""
    if dest.is_symlink() or (dest.exists() and (not dest.is_dir() or any(dest.iterdir()))):
        raise ValueError("Choose a new or empty local output directory")
    index = build(dest, initial=True)
    assets = []
    for name, entry in index["packages"].items():
        path = dest / name / (name + ".zip")
        if path.stat().st_size != entry["bytes"] or sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError("Local module differs from its manifest: " + name)
        assets.append(path)
    subprocess.run([sys.executable, "-B", ROOT / ".githooks/privacy.py", "files", *assets], cwd=ROOT, check=True)
    for target, names in (("engine", ("core", "text", "teams", "rules")), ("logs", ("core", "text", "icons"))):
        lock = dict(index, packages={name: index["packages"][name] for name in names})
        download.validate(lock)
        (dest / f"{target}.lock.json").write_bytes(download.encoded(lock))


def run(*cmd):
    return subprocess.check_output(cmd, cwd=ROOT, text=True).strip()


def publish(index, tag, *, merged=False):
    if tag != "bundle-v" + download.bundle_version(index["bundle"]):
        raise ValueError("Tag must match release.json bundle")
    commit = run("git", "rev-parse", "HEAD")
    tags = set(run("git", "tag", "--list").splitlines())
    guard.check_head(commit, True)
    if tag not in tags and not merged:
        raise ValueError("Expected checkout of bundle tag")
    if tag in tags and run("git", "rev-parse", tag + "^{commit}") != commit:
        raise ValueError("Expected checkout of bundle tag")
    download.validate(index)
    if index["packages"].keys() != download.PACKAGES:
        raise ValueError("Incomplete bundle")
    release_notes.check_index(ROOT, index)
    assets = [DIST / name / (name + ".zip") for name in sorted(download.PACKAGES)]
    releases = json.loads(run("gh", "api", "--paginate", "--slurp", "repos/{owner}/{repo}/releases?per_page=100"))
    existing = next((r for page in releases for r in page if r["tag_name"] == tag), None)
    if existing:
        hashes = {a["name"]: a.get("digest") for a in existing["assets"]}
        if existing["draft"] or existing["prerelease"] or any(
                hashes.get(p.name) != "sha256:" + sha256(p.read_bytes()).hexdigest() for p in assets):
            raise ValueError(f"{tag} already exists with different assets. Bump its version.")
        print("Reusing", tag)
        return
    target = ["--verify-tag"] if tag in tags else ["--target", commit]
    print(run("gh", "release", "create", tag, *map(str, assets), *target, "--latest=true",
              "--title", f"Champions {download.BUNDLE} {index['bundle']}", "--notes-file", str(DIST / "reports/release.md")))

    guard.readback(tag, commit, assets)

def main(*, publishing=False):
    description = "Publish a verified DB Snapshot or reviewed merge" if publishing else __doc__
    parser = argparse.ArgumentParser(description=description, allow_abbrev=False)
    parser.add_argument("--force-build", action="store_true")
    mode = parser.add_mutually_exclusive_group(required=publishing)
    if publishing:
        mode.add_argument("--snapshot", choices=("publish",))
        mode.add_argument("--publish-merged", action="store_true")
        parser.set_defaults(local=None, fingerprint=False, stable_gate=False, check_release=False,
                            refresh_core=None, write_index=False, previous=None)
    else:
        build_options(parser, mode)
    args = parser.parse_args()
    return execute(parser, args)


def build_options(parser, mode):
    parser.set_defaults(publish_merged=False)
    mode.add_argument("--local", metavar="DIR", type=Path, help="Build offline modules and local locks")
    mode.add_argument("--fingerprint", action="store_true")
    mode.add_argument("--snapshot", choices=("build",))
    parser.add_argument("--stable-gate", action="store_true")
    mode.add_argument("--check-release", action="store_true")
    mode.add_argument("--refresh-core", metavar="VERSION")
    parser.add_argument('--write-index', action='store_true', help='Save the reviewed index with --check-release')
    parser.add_argument('--previous', type=Path, help='Compare against this earlier complete bundle')


def execute(parser, args):
    if args.snapshot or args.publish_merged or args.check_release:
        guard.local()
    if args.publish_merged or args.check_release:
        guard.audit()
    if args.publish_merged or args.snapshot == "publish":
        guard.check_head(guard.clean(), args.publish_merged)
    if args.write_index and not args.check_release:
        parser.error('--write-index requires --check-release')
    if args.local is not None:
        if args.previous or args.stable_gate or args.force_build:
            parser.error("--local cannot select a release baseline")
        return build_local(args.local)
    if args.fingerprint:
        print(fingerprint())
        return
    if args.snapshot:
        from scripts import db_snapshot as snapshot
        build_checks.check()
        prepared = sources()
        snapshot.generate(ROOT, DIST / "snapshot", run,
                          lambda *a, **kw: build(*a, **kw, prepared=prepared),
                          upload=args.snapshot == "publish", inputs=fingerprint(prepared),
                          force=args.force_build)
        return
    if args.refresh_core:
        refresh_core(args.refresh_core)
        return
    args.publish = "bundle-v" + load("release.json")["bundle"] if args.publish_merged else None
    if args.publish and args.previous:
        parser.error("Published releases require the official baseline")
    if args.publish or args.check_release:
        build_checks.check(stable=True)
        gated = args.stable_gate or args.publish_merged
        prepared = None
        if gated:
            from scripts import release_gate
            if args.previous or args.write_index:
                parser.error("Stable checks require the published baseline and committed index")
            prepared = sources()
            bundle = prepared[0][download.BUNDLE]
            tag = "bundle-v" + bundle
            index_path = f"versions/{bundle}.json"
            if not (ROOT / index_path).is_file():
                parser.error(f"Commit {index_path} using --check-release --write-index before merging")
            reviewed = load(index_path)
            script = sha256(read("scripts/build_db.py")).hexdigest()
            inputs = release_gate.digest([fingerprint(prepared), reviewed, script])
            _, rebuild = release_gate.stable_plan(tag, inputs, args.force_build)
            if not rebuild:
                print("Stable inputs and reviewed index unchanged", tag)
                return
        previous = (release_notes.verified(args.previous) if args.previous else
                    release_notes.baseline(run, DIST / "baseline"))
        index = build(DIST, previous[1] if previous else None, initial=previous is None,
                      prepared=prepared)
        changed = release_notes.generate(ROOT, DIST, previous, index)
        packages = [DIST / name / (name + ".zip") for name in sorted(download.PACKAGES)]
        assets = [*packages, DIST / "reports/release.md"] if changed else packages
        if args.write_index:
            release_notes.check_index(ROOT, index, write=True)
        elif gated or (args.check_release and os.environ.get("GITHUB_BASE_REF") == "main"):
            release_notes.check_index(ROOT, index)
        if gated:
            notes = DIST / "reports/release.md" if args.publish and changed else None
            publishable = release_gate.stable_compare(tag, inputs, packages, notes=notes, commit=guard.clean() if notes else None)
        subprocess.run([sys.executable, "-B", ROOT / ".githooks/privacy.py", "files", *assets], check=True)
        if gated:
            if not publishable:
                print("Stable delivery unchanged")
                return
            if not changed:
                raise ValueError("Stable release differs from the reviewed bundle")
        if not changed:
            print("Already released, verified unchanged packages")
            return
    else:
        index = build(DIST, args.previous)
        guard.audit(*(DIST / name / (name + ".zip") for name in sorted(download.PACKAGES)))
    if args.publish:
        publish(index, args.publish, merged=True)


if __name__ == "__main__":
    main()
