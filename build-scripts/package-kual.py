#!/usr/bin/env python3
"""Package the Git index, never an installed game profile or untracked data."""
import argparse
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_AUDIO = "extension/engine/Mods/vcmi/Content/Sounds/we5.wav"
UPSTREAM_AUDIO_BLOB = b"47901221e184fd2074be4aad377096b2d0aaa57b"
INSTALL_FILES = ("README.md", "docs", "tools/prepare-game-data.py", "tools/animation-frames.json",
                 "tools/make-white-cursors.py", "tools/make-map-flags.py",
                 "tools/make-town-contrast.py", "tools/make-hero-bars.py",
                 "installer/Install-Vcmi-Kindle.exe")
PRIVATE = re.compile(r"(?:^|/)(?:profile|saves|maps|mp3|__pycache__)(?:/|$)|"
                     r"\.(?:lod|snd|vid|h3m|img|vsgm\d|vcgm\d|log|zip|7z|mp3|wav|pyc)$", re.I)


def git(*args):
    return subprocess.check_output(["git", "-c", f"safe.directory={ROOT.as_posix()}",
                                    "-C", str(ROOT), *args])


def collect():
    entries = git("ls-files", "-z", "--stage", "--", "extension", *INSTALL_FILES).split(b"\0")
    selected = {}
    for entry in filter(None, entries):
        metadata, raw_path = entry.split(b"\t", 1)
        mode, digest, indexed_stage = metadata.split()
        name = raw_path.decode()
        if indexed_stage != b"0" or mode not in (b"100644", b"100755"):
            raise ValueError(f"Unexpected indexed file type: {name}")
        if (PRIVATE.search(name) and name != UPSTREAM_AUDIO) or name.endswith("/input-trace.jsonl"):
            raise ValueError(f"Refusing to package local/proprietary data: {name}")
        if name == UPSTREAM_AUDIO:
            if digest != UPSTREAM_AUDIO_BLOB:
                raise ValueError("Unexpected change to the upstream VCMI audio file")
        selected[name] = (mode, digest)
    if not {"extension/config.xml", "extension/menu.json", "extension/engine/vcmiclient"} <= selected.keys():
        raise ValueError("The distributable extension is not staged in Git.")
    return selected


def make_archive():
    selected = collect()
    command = ["git", "-c", f"safe.directory={ROOT.as_posix()}", "-C", str(ROOT), "cat-file", "--batch"]
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    target = dist / "VCMI-Kindle-KUAL-v1.0.1.zip"
    partial = target.with_suffix(".zip.tmp")
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as blobs:
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as archive:
            for name,(mode,digest) in selected.items():
                blobs.stdin.write(digest + b"\n")
                blobs.stdin.flush()
                obj,kind,length = blobs.stdout.readline().split()
                if obj != digest or kind != b"blob":
                    raise ValueError(f"Unexpected object for {name}")
                remaining = int(length)
                if name.startswith("extension/"):
                    dest = PurePosixPath("vcmi-kindle", *PurePosixPath(name).parts[1:]).as_posix()
                elif name == "installer/Install-Vcmi-Kindle.exe":
                    dest = "Install-Vcmi-Kindle.exe"
                else:
                    dest = name
                item = zipfile.ZipInfo(dest)
                item.create_system = 3
                item.external_attr = int(mode, 8) << 16
                item.compress_type = zipfile.ZIP_DEFLATED
                with archive.open(item, "w") as out:
                    while remaining:
                        data = blobs.stdout.read(min(remaining, 1024*1024))
                        if not data:
                            raise ValueError("Truncated git blob")
                        out.write(data)
                        remaining -= len(data)
                if blobs.stdout.read(1) != b"\n":
                    raise ValueError("Truncated git blob")
        blobs.stdin.close()
        if blobs.wait():
            raise OSError("git cat-file failed")
    with zipfile.ZipFile(partial) as archive:
        bad = archive.testzip()
        if bad:
            raise OSError(f"Invalid ZIP entry: {bad}")
    os.replace(partial, target)
    print(f"{target} ({len(selected)} files, no installation profile)")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    make_archive()
