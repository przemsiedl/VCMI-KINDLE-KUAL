#!/usr/bin/env python3
"""Verify selectors and both public E Ink launch modes on a renamed extension."""
import json
from pathlib import Path
import shlex
import subprocess
import tempfile

extension = Path(__file__).resolve().parents[1] / "extension"
menu = json.loads((extension / "menu.json").read_text(encoding="utf-8"))
items=menu["items"][0]["items"]
expected=[["static"],["slow"]]
assert len(items)==len(expected)
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    installed = root / "renamed extension"
    (installed / "bin").mkdir(parents=True)
    (installed / "config.xml").write_bytes((extension / "config.xml").read_bytes())
    (installed / "bin/launch-vcmi.sh").write_text('printf "%s\\n" "$@"\n')
    commands=[]
    for item,args in zip(items,expected):
        argv=shlex.split(item["params"])
        argv[1]=argv[1].replace("/mnt/us/extensions",work)
        commands.append(argv)
        run=subprocess.run(["/bin/sh",*argv],text=True,capture_output=True,check=True)
        assert run.stdout.splitlines()==["play",*args]
    duplicate=root/"duplicate"
    (duplicate/"bin").mkdir(parents=True)
    (duplicate/"config.xml").write_bytes((extension/"config.xml").read_bytes())
    (duplicate/"bin/launch-vcmi.sh").touch()
    run=subprocess.run(["/bin/sh",*commands[0]],text=True,capture_output=True)
    assert run.returncode==1 and "multiple installations" in run.stderr
print("KUAL: both E Ink entries, renamed folder, and duplicate guard passed")
