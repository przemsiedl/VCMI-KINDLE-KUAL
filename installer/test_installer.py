from pathlib import Path
import json
import subprocess
import sys
import tempfile
import zipfile

repo=Path(sys.argv[1])
game=Path(sys.argv[2])
z=repo/"dist/VCMI-Kindle-KUAL-v1.0.1.zip"
with tempfile.TemporaryDirectory(prefix="vcmi-v101-installer-test-") as tmp:
    root=Path(tmp).resolve()
    package=root/"package"
    with zipfile.ZipFile(z) as f:
        assert "Install-Vcmi-Kindle.exe" in f.namelist()
        assert not any("/profile/" in n.lower() or n.lower().endswith((".lod",".h3m")) for n in f.namelist())
        f.extractall(package)
    exe=package/"Install-Vcmi-Kindle.exe"
    drive=root/"mock-kindle"
    ext=drive/"extensions"
    ext.mkdir(parents=True)
    (ext/"unrelated-extension").mkdir()
    (ext/"unrelated-extension/KEEP").write_text("unchanged")
    report=root/"report.json"
    def invoke(*args,expected=0):
        report.unlink(missing_ok=True)
        p=subprocess.run([str(exe),"--game",str(game),"--extensions",str(ext),"--report",str(report),*args],
                         timeout=135,creationflags=subprocess.CREATE_NO_WINDOW)
        val=json.loads(report.read_text())
        assert p.returncode==expected and val["ok"]==(expected==0),(p.returncode,val)
        return val
    v=invoke()
    target=Path(v["extension"])
    assert target==ext/"vcmi-kindle" and v["backup"] is None
    assert (target/"profile/data/vcmi/Data/H3sprite.lod").stat().st_size>10000
    assert (target/"engine/Mods/eink-map-flags/Content.zip").is_file()
    menu=json.loads((target/"menu.json").read_text())
    assert len(menu["items"][0]["items"])==2
    save=target/"profile/data/vcmi/Saves/test-marker"
    save.parent.mkdir()
    save.write_text("test-only")
    config=target/"profile/config-static"
    config.mkdir()
    (config/"test-marker").write_text("preferences")
    denied=invoke(expected=1)
    assert "confirmation" in denied["error"]
    assert save.read_text()=="test-only"
    v=invoke("--replace")
    backup=Path(v["backup"])
    assert backup.parent==drive/"vcmi-kindle-backups"
    assert (backup/"profile/data/vcmi/Saves/test-marker").read_text()=="test-only"
    assert save.read_text()=="test-only" and (config/"test-marker").read_text()=="preferences"
    assert (ext/"unrelated-extension/KEEP").read_text()=="unchanged"
    assert not list(drive.glob(".vcmi-kindle-install-*"))
    print("Standalone EXE verified from ZIP: fresh install, confirmation guard, update, backup and preserved save/settings")
