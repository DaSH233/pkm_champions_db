"""Local test receipts. Shared implementation, no workspace dependency."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def inputs(root, extra=()):
    """Cover dirty and untracked source as well as ignored inputs used by the suite."""
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root)
    paths = {root / os.fsdecode(n) for n in names.split(b"\0") if n}
    for name in extra:
        path = root / name
        if path.is_dir():
            paths.update(p for p in path.rglob("*") if p.is_file())
        else:
            paths.add(path)
    result = hashlib.sha256()
    for path in sorted(paths):
        data = hashlib.sha256()
        if path.is_file():
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    data.update(block)
        result.update(digest([str(path.relative_to(root)), path.is_file(), data.hexdigest(),
                              os.readlink(path) if path.is_symlink() else None]).encode())
    return result.hexdigest()


def environment(python, tools):
    packages = subprocess.check_output([
        str(python), "-B", "-c",
        "import importlib.metadata as m,sys; print(sys.version, sorted((d.name or '',d.version) "
        "for d in m.distributions()))"], text=True)
    binaries = {}
    for name in tools:
        path = shutil.which(name)
        if path:
            stat = Path(path).stat()
            binaries[name] = [os.path.realpath(path), stat.st_size, stat.st_mtime_ns]
        else:
            binaries[name] = None
    flags = {k: v for k, v in os.environ.items() if k in (
        "PYTHONPATH", "PYTHONOPTIMIZE", "RUSTFLAGS", "RUSTUP_TOOLCHAIN", "CC", "CXX",
        "PLAYWRIGHT_CHANNEL", "PKM_CHAMPIONS_CHANNEL", "PKM_SDK_CHANNEL",
    ) or k.startswith("PKM_RECOGNIZER_")}
    return digest([platform.platform(), platform.machine(), str(python), packages, binaries, flags])


def run_suite(root, cache, name, command, *, context, python=sys.executable, tools=(), extra=(),
              verify=False, counts=None, action=None):
    """Publish a pass atomically only if the tested inputs survived execution."""
    def key():
        return digest([1, name, list(map(str, command)), context, inputs(root, extra),
                       environment(python, tools)])

    token = key()
    path = cache / (token + ".json")
    receipt = {"suite": name, "key": token, "result": "passed"}
    if not path.is_symlink() and path.is_file():
        try:
            if json.loads(path.read_bytes()) == receipt:
                print("Reused tests", name, token[:12], flush=True)
                return token
        except (ValueError, UnicodeError):
            pass
    if verify:
        raise ValueError("Missing or stale test result: " + name)
    print("Running tests", name, flush=True)
    if action:
        action()
    elif counts:
        result = subprocess.run(command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace")
        print(result.stdout, end="", flush=True)
        result.check_returncode()
        if counts == "cargo":
            passed = sum(map(int, re.findall(r"test result: ok\. (\d+) passed", result.stdout)))
        else:
            skipped = sum(map(int, re.findall(r"^OK \(.*?skipped=(\d+)", result.stdout, re.M)))
            passed = sum(map(int, re.findall(r"^Ran (\d+) tests? in ", result.stdout, re.M))) - skipped
            if skipped and counts == "ocr":
                raise ValueError("OCR requires all private test inputs")
        if passed <= 0:
            raise ValueError("No passing tests: " + name)
    else:
        subprocess.run(command, cwd=root, check=True)
    if token != key():
        raise ValueError("Test inputs changed during execution: " + name)
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        pending = Path(tmp) / "pass.json"
        pending.write_text(json.dumps(receipt), encoding="utf8")
        pending.replace(path)
    return token


ROOT = Path(__file__).resolve().parents[1]


def check(stable=False):
    cache = ROOT / "dist/test-results"
    py = [sys.executable, "-B"]
    channel = "release" if stable else "snapshot"
    results = {"default": run_suite(ROOT, cache, "db-default", [*py, "-m", "unittest", "discover", "-s", "tests"],
                                    context=channel, counts="python")}
    if stable:
        results["rules"] = run_suite(ROOT, cache, "db-rules", [*py, "scripts/rules.py"], context=channel)
    return results


if __name__ == "__main__":
    if sys.argv[1:] not in (["snapshot"], ["release"]):
        sys.exit("Expected snapshot or release")
    check(stable=sys.argv[1] == "release")
