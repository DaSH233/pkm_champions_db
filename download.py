"""Optional standalone downloader for Pokémon Champions data. Python 3.10+, stdlib only."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile, BadZipFile

BASE = "https://github.com/DaSH233/pkm_champions_db/releases"
PREFIX = {"core": "v", "text": "text-v", "icons": "icons-v", "rules": "rules-v", "teams": "teams-v", "full": "bundle-v"}
LIMIT = 128 * 1024 * 1024


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-r[0-9]+)?", value):
        raise ValueError(f"Invalid version: {value!r}")
    return value


def url(name, ver):
    return f"{BASE}/download/{PREFIX[name]}{version(ver)}/{name}.zip"


def read_url(address, limit):
    with urlopen(address, timeout=90) as response:
        if not response.url.startswith("https://"):
            raise ValueError("Expected HTTPS")
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"Download too large: {address}")
    return data


def encoded(obj):
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def validate(meta):
    if meta.get("schema") != 3:
        raise ValueError("Expected a schema 3 package lock. Keep existing Git locks separate.")
    packages = meta["packages"]
    if not packages or not packages.keys() <= PREFIX.keys():
        raise ValueError("Missing or unknown package")
    for name, entry in packages.items():
        if entry["url"] != url(name, entry["version"]):
            raise ValueError(f"Unexpected package URL: {name}")
        if not re.fullmatch("[a-f0-9]{64}", entry["sha256"]) or not 0 < entry["bytes"] <= LIMIT:
            raise ValueError(f"Invalid package metadata: {name}")
        if name in ("rules", "teams", "text"):
            required = version(entry["requires_core"])
            if "core" in packages and packages["core"]["version"] != required:
                raise ValueError(f"{name} requires core {required}. Update both modules together.")
    return packages


def pin(path, names, bundle=None):
    """Replace the selection explicitly. Never change the lock during sync."""
    if path.exists():
        validate(json.loads(path.read_bytes()))
    selected = {}
    index = None
    for spec in names:
        name, sep, ver = spec.partition("@")
        if name not in PREFIX or name in selected:
            raise ValueError(f"Unknown or repeated package: {name}")
        if sep:
            if bundle:
                raise ValueError("Select a bundle or use explicit module versions")
            address = url(name, ver).rsplit("/", 1)[0] + "/manifest.json"
            entry = json.loads(read_url(address, 4 * 1024 * 1024))
            if entry.pop("name") != name or entry["version"] != ver:
                raise ValueError("Wrong module manifest")
            entry.pop("files")
            selected[name] = entry
        else:
            if index is None:
                ref = f"download/bundle-v{version(bundle)}" if bundle else "latest/download"
                index = json.loads(read_url(f"{BASE}/{ref}/versions.json", 1024 * 1024))
                validate(index)
                if bundle and index["bundle"] != bundle:
                    raise ValueError("Wrong bundle")
            selected[name] = index["packages"][name]
    if "full" in selected and len(selected) != 1:
        raise ValueError("Select full alone or choose individual packages")
    lock = {"schema": 3, "packages": selected}
    validate(lock)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(encoded(lock))
    os.replace(f.name, path)
    print(f"Locked {', '.join(names)} in {path}", file=sys.stderr)


def archive(entry, cache, offline):
    digest = entry["sha256"]
    path = cache / (digest + ".zip")
    if path.is_file():
        if path.stat().st_size != entry["bytes"] or sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Damaged cache. Remove {path} and sync again.")
        return path
    if offline:
        raise FileNotFoundError(path)
    print(f"Downloading {entry['url']}", file=sys.stderr)
    data = read_url(entry["url"], entry["bytes"])
    if len(data) != entry["bytes"] or sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 or size mismatch: {entry['url']}")
    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)
    return path


def unpack(archives, root, check=False):
    seen = set()
    total = 0
    for path in archives:
        with ZipFile(path) as z:
            for member in z.infolist():
                name = member.filename
                total += member.file_size
                if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(/[A-Za-z0-9_][A-Za-z0-9_.-]*)*", name)
                        or name.casefold() in seen or stat.S_ISLNK(member.external_attr >> 16)
                        or total > LIMIT):
                    raise ValueError(f"Unsafe or duplicate entry: {name}")
                seen.add(name.casefold())
                target = root / name
                if target.resolve() != target:
                    raise ValueError(f"Unexpected symlink: {target}")
                if check:
                    if target.stat().st_size != member.file_size or target.read_bytes() != z.read(member):
                        raise ValueError(f"Changed file: {target}")
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(z.read(member))
    if not seen:
        raise ValueError("Empty package")
    if check:
        for p in root.rglob("*"):
            if p.is_symlink() or (not p.is_dir() and p.relative_to(root).as_posix().casefold() not in seen):
                raise ValueError(f"Unexpected file: {p}")


def sync(lock, cache, offline=False):
    packages = validate(json.loads(lock.read_bytes()))
    if "full" in packages and len(packages) != 1:
        raise ValueError("Overlapping packages")
    cache = cache.resolve()
    if not offline:
        cache.mkdir(parents=True, exist_ok=True)
    files = [archive(entry, cache, offline) for entry in packages.values()]
    root = cache / sha256(encoded(packages)).hexdigest()
    if root.exists() or offline:
        unpack(files, root, check=True)
    else:
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            stage = Path(tmp) / "data"
            unpack(files, stage)
            try:
                stage.rename(root)
            except OSError:
                if not root.is_dir():
                    raise
                unpack(files, root, check=True)
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("lock", "sync", "verify"):
        command = actions.add_parser(action)
        command.add_argument("--lock", type=Path, default=Path("champions.lock.json"))
        if action == "lock":
            command.add_argument("packages", nargs="+", help="core, text, icons, rules, teams, full or name@version")
            command.add_argument("--bundle", help="Exact bundle version, e.g. 1.0.0")
        else:
            command.add_argument("--cache", type=Path, default=Path(".champions"))
    args = parser.parse_args()
    if args.action == "lock":
        pin(args.lock, args.packages, args.bundle)
    else:
        print(sync(args.lock, args.cache, offline=args.action == "verify"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, BadZipFile) as exc:
        sys.exit(f"Champions: {exc}")
