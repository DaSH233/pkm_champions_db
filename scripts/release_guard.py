"""Offline checks and explicit GitHub preconditions for a local maintainer."""
import os
from pathlib import Path
import re
import subprocess
import sys

if __package__:
    from . import snapshot_gate as gate
else:
    import snapshot_gate as gate

ROOT = Path(__file__).resolve().parents[1]
REPO = "DaSH233/pkm_champions_db"


def local():
    if os.environ.get("GITHUB_ACTIONS"):
        raise ValueError("Use a local maintainer checkout")
    os.environ["GH_REPO"] = REPO


def audit(*paths):
    args = ["files", *paths] if paths else ["history"]
    subprocess.run([sys.executable, "-B", ROOT / ".githooks/privacy.py", *args], cwd=ROOT, check=True)


def clean():
    local()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        raise ValueError("A clean checkout is required for publication")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def check_head(commit, stable):
    branch = "main" if stable else "dev"
    if clean() != commit or gate.api("commits/" + branch)["sha"] != commit:
        raise ValueError("Expected the current remote " + branch + " commit")
    if not stable:
        return
    for pr in gate.api(f"commits/{commit}/pulls"):
        if not (pr["merged_at"] and pr["merge_commit_sha"] == commit and pr["base"]["ref"] == "main"
                and pr["head"]["ref"] == "dev" and (pr["head"]["repo"] or {}).get("full_name") == REPO):
            continue
        reviews = {}
        page = 1
        while True:
            rows = gate.api(f"pulls/{pr['number']}/reviews?per_page=100&page={page}")
            for row in rows:
                if row["commit_id"] == pr["head"]["sha"] and row["state"] in (
                        "APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
                    reviews[row["user"]["id"]] = row["state"]
            if len(rows) < 100:
                break
            page += 1
        if "APPROVED" in reviews.values() and "CHANGES_REQUESTED" not in reviews.values():
            return
    raise ValueError("Expected an approved dev to main merge at this commit")


def next_number(current, title):
    if current is None:
        return 1
    match = re.fullmatch(re.escape(title) + r" [0-9]+\.[0-9]+\.[0-9]+(?:-r[1-9][0-9]*)?-dev\.([1-9][0-9]*)",
                         current["name"])
    if not match or current["draft"] or not current["prerelease"] or current["tag_name"] != "snapshot":
        raise ValueError("Unexpected Snapshot release or title")
    return int(match[1]) + 1


def check_snapshot(previous, commit):
    current = gate.api("releases/tags/snapshot")
    if (bool(current) != bool(previous) or current and (
            current["updated_at"] != previous["updated_at"] or
            gate.stamp(current, commit) != gate.stamp(previous, commit))):
        raise ValueError("Snapshot changed during build")


def readback(tag, commit, paths):
    release = gate.api("releases/tags/" + tag)
    if (not release or release["draft"] or release["prerelease"] != (tag == "snapshot")
            or release["tag_name"] != tag or gate.api("commits/" + tag)["sha"] != commit):
        raise ValueError("Published release or tag mismatch")
    expected = gate.asset_hashes(paths)
    if len(expected) != len(release["assets"]) or any(
            a["state"] != "uploaded" or a["name"] not in expected or
            a.get("digest") != "sha256:" + expected[a["name"]] for a in release["assets"]):
        raise ValueError("Published assets differ from verified files")
    print("Verified", tag, commit, expected)
