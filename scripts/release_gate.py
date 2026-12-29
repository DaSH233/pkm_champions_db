"""Standalone Snapshot and stable release gate. Only a completed upload can establish a baseline."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HEX = r"[0-9a-f]{64}"
MARK = re.compile(r"<!-- pkm-snapshot-v1 (" + HEX + ") (" + HEX + ") (" + HEX + ") -->")


def snapshot_version(base, number=None):
    """Local publishers supply the next sequence number explicitly."""
    if number is None:
        number = os.environ.get("GITHUB_RUN_NUMBER", "")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-r[1-9][0-9]*)?", base):
        raise ValueError("Expected a base version without a prerelease suffix")
    if not re.fullmatch(r"[1-9][0-9]*", str(number)):
        raise ValueError("Expected a positive GITHUB_RUN_NUMBER")
    return f"{base}-dev.{number}"


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def file_digest(stream):
    h = sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
    return h.hexdigest()


def zip_member(item, checksum):
    return [item.external_attr, item.comment.hex(), checksum]


def payload(paths):
    """Ignore ZIP ordering, compression and timestamps. Keep modes, notices and signed bytes."""
    files = {}
    for path in paths:
        if path.name in files or path.is_symlink():
            raise ValueError("Expected distinct delivery files")
        if path.is_dir():
            # Hash the signed bundle used to create the disk image, not HFS+ timestamps.
            members = {}
            for entry in path.rglob("*"):
                if entry.is_symlink() or not (entry.is_file() or entry.is_dir()):
                    raise ValueError("Unexpected package member")
                data = None
                if entry.is_file():
                    with entry.open("rb") as stream:
                        data = file_digest(stream)
                members[entry.relative_to(path).as_posix()] = [entry.stat().st_mode, data]
            if not members:
                raise ValueError("Empty bundle")
            files[path.name] = members
        elif path.suffix.lower() in {".zip", ".whl", ".aar"}:
            with ZipFile(path) as archive:
                members = {}
                for item in archive.infolist():
                    if item.filename in members:
                        raise ValueError("Duplicate package member")
                    with archive.open(item) as stream:
                        members[item.filename] = zip_member(item, file_digest(stream))
                if not members:
                    raise ValueError("Empty package")
                files[path.name] = [archive.comment.hex(), members]
        else:
            with path.open("rb") as stream:
                files[path.name] = file_digest(stream)
    if not files:
        raise ValueError("No delivery files")
    return digest(files)


def api(endpoint, *, body=None):
    cmd = ["gh", "api", "repos/{owner}/{repo}/" + endpoint]
    if body is not None:
        cmd += ["--method", "PATCH", "--input", "-"]
    result = subprocess.run(cmd, input=json.dumps(body).encode() if body is not None else None,
                            stdout=subprocess.PIPE)
    if result.returncode:
        if endpoint == "releases/tags/snapshot" and result.stdout:
            if str(json.loads(result.stdout).get("status")) == "404":
                return None
        result.check_returncode()
    return json.loads(result.stdout)


def stamp(release, commit):
    # Asset IDs change on --clobber, even if an interrupted run left the old notes.
    return digest([release["id"], commit, sorted(
        (a["name"], a["id"], a["size"], a["state"]) for a in release["assets"])])


def baseline():
    release = api("releases/tags/snapshot")
    if release is None:
        return None, None
    if not release["prerelease"] or release["draft"]:
        raise ValueError("Refusing to overwrite a draft or stable release")
    if release.get("tag_name") != "snapshot":
        raise ValueError("Snapshot release tag mismatch")
    marker = MARK.search(release.get("body") or "")
    if marker and release["assets"] and all(a["state"] == "uploaded" for a in release["assets"]):
        commit = api("git/ref/tags/snapshot")["object"]["sha"]
        if marker[3] == stamp(release, commit):
            return marker[1], marker[2]
    return None, None


def record(inputs, content, *, expected=None):
    if not all(re.fullmatch(HEX, value) for value in (inputs, content)):
        raise ValueError("Invalid snapshot digest")
    release = api("releases/tags/snapshot")
    commit = api("git/ref/tags/snapshot")["object"]["sha"]
    if (not release or release.get("tag_name") != "snapshot" or not release["prerelease"] or release["draft"] or
            commit != (expected or os.environ["GITHUB_SHA"]) or not release["assets"] or
            any(a["state"] != "uploaded" for a in release["assets"])):
        raise ValueError("Snapshot upload incomplete or tag moved")
    notes = MARK.sub("", release.get("body") or "").rstrip()
    marker = f"<!-- pkm-snapshot-v1 {inputs} {content} {stamp(release, commit)} -->"
    api(f"releases/{release['id']}", body={"body": notes + "\n\n" + marker})


STABLE = re.compile(MARK.pattern.replace("pkm-snapshot", "pkm-stable"))


def version_key(tag):
    match = re.fullmatch(r"(bundle-)?v([0-9]+[.][0-9]+[.][0-9]+)(?:-r([1-9][0-9]*))?", tag)
    if not match or (match[3] and not match[1]):
        raise ValueError(f"Invalid stable tag {tag}")
    # DB switched from standalone semver to game version + revision.
    return (bool(match[3]), *map(int, match[2].split(".")), int(match[3] or 0))


def releases():
    pages = json.loads(subprocess.check_output([
        "gh", "api", "--paginate", "--slurp", "repos/{owner}/{repo}/releases?per_page=100"]))
    return [release for page in pages for release in page]


def stable_baseline(tag):
    version = version_key(tag)
    candidates = []
    for release in releases():
        name = release["tag_name"]
        if release["draft"] or release["prerelease"]:
            if name == tag:
                raise ValueError(f"{tag} already reserved by a draft or prerelease")
            continue
        if name.startswith("bundle-") != tag.startswith("bundle-"):
            continue
        try:
            key = version_key(name)
        except ValueError:
            continue
        candidates.append((key, release))
    previous, old = max(candidates, key=lambda pair: pair[0], default=(None, None))
    last = old["tag_name"] if old else ""
    if old and version < previous:
        raise ValueError(f"Version decreased from {last} to {tag}")
    if last != tag:
        refs = api("git/matching-refs/tags/" + tag)
        if any(ref["ref"] == "refs/tags/" + tag for ref in refs):
            raise ValueError(f"Refusing to reuse existing tag {tag}")
    if not old:
        return "", {}, None, None
    hashes = {}
    for asset in old["assets"]:
        name, checksum = asset["name"], asset.get("digest") or ""
        if (asset["state"] != "uploaded" or name in hashes or
                not re.fullmatch("sha256:" + HEX, checksum)):
            raise ValueError(f"Incomplete or unverifiable assets on {last}")
        hashes[name] = checksum[7:]
    if not hashes:
        raise ValueError(f"No assets on {last}")
    body = old.get("body") or ""
    if "<!-- pkm-stable-" not in body:
        return last, hashes, None, None
    marker = STABLE.search(body)
    commit = api("commits/" + last)["sha"]
    if not marker or marker[3] != digest([last, commit, hashes]):
        raise ValueError(f"Stable tag or assets changed on {last}")
    return last, hashes, marker[1], marker[2]


def stable_plan(tag, inputs, force=False, *, preflight=False, approved=None, declared=None):
    last, assets, previous, content = stable_baseline(tag)
    build = force or inputs != previous or last != tag
    if approved and list(assets.values()) != [approved]:
        build = True
    if last == tag and content and declared:
        if declared != content:
            raise ValueError(f"Declared delivery contents changed. Bump the version above {tag} before merging.")
    elif preflight and last == tag and build:
        # Signing keys and private models are unavailable to PR jobs.
        print(f"::warning::Inputs differ or are unrecorded. Bump {tag} if delivery contents change.")
    return last, build


def asset_hashes(paths):
    result = {}
    for path in paths:
        if path.is_symlink() or path.name in result:
            raise ValueError("Expected distinct release assets")
        with path.open("rb") as stream:
            result[path.name] = file_digest(stream)
    if not result:
        raise ValueError("Missing release assets")
    return result


def legacy_payload(tag, hashes, paths):
    # Only fetch the already known package names. Verify bytes before parsing.
    with TemporaryDirectory() as folder:
        copies = []
        for path in paths:
            copy = Path(folder) / path.name
            subprocess.run(["gh", "release", "download", tag, "--pattern", path.name,
                            "--dir", folder], check=True)
            if asset_hashes([copy])[path.name] != hashes[path.name]:
                raise ValueError(f"Invalid legacy asset on {tag}")
            copies.append(copy)
        return payload(copies)


def stable_compare(tag, inputs, paths, *, assets=None, notes=None, commit=None):
    if not re.fullmatch(HEX, inputs):
        raise ValueError("Invalid input digest")
    last, old, _, prior = stable_baseline(tag)
    content = payload(paths)
    hashes = asset_hashes(assets or paths)
    if last and prior is None and old.keys() == hashes.keys():
        if hashes == old:
            return False
        if all(p.name in old for p in paths):
            prior = legacy_payload(last, old, paths)
    if content == prior:
        return False
    if last and version_key(tag) <= version_key(last):
        raise ValueError(f"Delivery contents changed. Bump the version above {last} before merging.")
    if notes is not None:
        if commit is None:
            if os.environ["GITHUB_REF"] != "refs/heads/main":
                raise ValueError("Expected the current main commit")
            commit = os.environ["GITHUB_SHA"]
        if api("commits/main")["sha"] != commit:
            raise ValueError("Expected the current main commit")
        stamp = digest([tag, commit, hashes])
        with notes.open("a", encoding="utf8") as stream:
            print(f"\n<!-- pkm-stable-v1 {inputs} {content} {stamp} -->", file=stream)
    return True


def output(**values):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as stream:
        for key, value in values.items():
            print(f"{key}={value}", file=stream)
    print("Release gate", *[f"{k}={v}" for k, v in values.items()])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("version").add_argument("base")
    plan = commands.add_parser("plan")
    plan.add_argument("inputs")
    plan.add_argument("--force", action="store_true")
    plan.add_argument("--stable")
    plan.add_argument("--approved", help="Expected SHA-256 for a single approved asset")
    plan.add_argument("--preflight", action="store_true")
    plan.add_argument("--declared", help="Payload digest derived from pinned delivery members")
    compare = commands.add_parser("compare")
    compare.add_argument("files", nargs="+", type=Path)
    compare.add_argument("--stable")
    compare.add_argument("--inputs")
    compare.add_argument("--assets", nargs="+", type=Path)
    compare.add_argument("--notes", type=Path)
    save = commands.add_parser("record")
    save.add_argument("inputs")
    save.add_argument("content")
    args = parser.parse_args()
    if args.command == "version":
        print(snapshot_version(args.base))
    elif args.command == "plan":
        if not re.fullmatch(HEX, args.inputs):
            parser.error("Invalid input digest")
        if args.stable:
            previous, build = stable_plan(args.stable, args.inputs, args.force, preflight=args.preflight,
                                          approved=args.approved, declared=args.declared)
            output(inputs=args.inputs, build=str(build).lower(), previous=previous)
            return
        build = args.force or args.inputs != baseline()[0]
        output(inputs=args.inputs, build=str(build).lower())
    elif args.command == "compare":
        if args.stable:
            publish = stable_compare(args.stable, args.inputs or "", args.files, assets=args.assets, notes=args.notes)
            output(publish=str(publish).lower())
            return
        content = payload(args.files)
        output(content=content, publish=str(content != baseline()[1]).lower())
    else:
        record(args.inputs, args.content)


if __name__ == "__main__":
    main()
