# SPDX-License-Identifier: MIT
# MIT License
#
# Copyright (c) 2026 DaSH233 and pkm_champions_db contributors
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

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

REPOSITORY = "DaSH233/pkm_champions_db"
BASE = f"https://github.com/{REPOSITORY}/releases"
RAW = f"https://raw.githubusercontent.com/{REPOSITORY}/main"
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
BUNDLE = "full"
PACKAGES = {"core", "text", "icons", "rules", "teams", BUNDLE}
SCHEMA = 4
LIMIT = 128 * 1024 * 1024


def version(value, game=False):
    number = r"(?:0|[1-9][0-9]*)"
    pattern = rf"{number}\.{number}\.{number}" + (rf"-r{number}" if game else "")
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError(f"Invalid version: {value!r}")
    return value


def bundle_version(value):
    if version(value, game=True).endswith("-r0"):
        raise ValueError("Bundle revisions start at r1")
    return value


def url(name, bundle):
    return f"{BASE}/download/bundle-v{bundle_version(bundle)}/{name}.zip"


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
    if meta.get("schema") != SCHEMA:
        raise ValueError(f"Expected a schema {SCHEMA} package lock. Use a new --lock path.")
    bundle = bundle_version(meta["bundle"])
    packages = meta["packages"]
    if not packages or not packages.keys() <= PACKAGES:
        raise ValueError("Missing or unknown package")
    for name, entry in packages.items():
        version(entry["version"], name in ("core", "text", BUNDLE))
        if name in ("core", "text") and entry["version"].split("-")[0] != bundle.split("-")[0]:
            raise ValueError(f"{name} and full must use the same game version")
        if name == BUNDLE and entry["version"] != bundle:
            raise ValueError("Wrong bundle version")
        if entry["url"] != url(name, bundle):
            raise ValueError(f"Unexpected package URL: {name}")
        if not re.fullmatch("[a-f0-9]{64}", entry["sha256"]) or not 0 < entry["bytes"] <= LIMIT:
            raise ValueError(f"Invalid package metadata: {name}")
        if name in ("rules", "teams", "text"):
            required = version(entry["requires_core"], game=True)
            if "core" in packages and packages["core"]["version"] != required:
                raise ValueError(f"{name} requires core {required}. Update both modules together.")
    return packages


def index_url(bundle):
    return f"{RAW}/versions/{bundle_version(bundle)}.json"


def release_index(bundle=None):
    if bundle is None:
        release = json.loads(read_url(LATEST, 1024 * 1024))
        tag = release["tag_name"]
        if release["draft"] or release["prerelease"] or not tag.startswith("bundle-v"):
            raise ValueError("Expected a stable bundle release")
        bundle = tag[len("bundle-v"):]
    index = json.loads(read_url(index_url(bundle), 1024 * 1024))
    if validate(index).keys() != PACKAGES or index["bundle"] != bundle:
        raise ValueError("Wrong or incomplete bundle")
    return index


def pin(path, names, bundle=None):
    """Replace the selection explicitly. Never change the lock during sync."""
    if path.exists():
        validate(json.loads(path.read_bytes()))
    selected = {}
    index = release_index(bundle)
    packages = index["packages"]
    for spec in names:
        name, sep, ver = spec.partition("@")
        if name not in packages or name in selected:
            raise ValueError(f"Unknown or repeated package: {name}")
        if sep and ver != packages[name]["version"]:
            raise ValueError(f"{spec} unavailable in bundle {index['bundle']}")
        selected[name] = packages[name]
    if BUNDLE in selected and len(selected) != 1:
        raise ValueError("Select full alone or choose individual packages")
    lock = {"schema": SCHEMA, "bundle": index["bundle"], "packages": selected}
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
    if BUNDLE in packages and len(packages) != 1:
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
            command.add_argument("--bundle", help="Exact bundle version, e.g. 1.3.1-r1")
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
