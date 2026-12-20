#!/usr/bin/env python3
"""Enable the new visual mod only in the two E Ink presets."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('launcher', type=Path)
ns = p.parse_args()
s = ns.launcher.read_bytes().decode('utf-8')
sep = '\r\n' if '\r\n' in s else '\n'
s = s.replace('\r\n', '\n')
old = '        if eink:\n            modsettings=CONFIG/"modSettings.json"'
new_marker = '        modsettings=CONFIG/"modSettings.json"'
begin = s.index(old) if old in s else s.index(new_marker)
end = s.index('        keep_game_windowed()', begin)
new = '''        modsettings=CONFIG/"modSettings.json"
        bundled=("eink-town-contrast","eink-hero-bars")
        available=tuple(name for name in bundled if (BASE/"engine/Mods"/name/"mod.json").is_file())
        if eink or modsettings.is_file() or available:
            data=json.loads(modsettings.read_text(encoding="utf-8")) if modsettings.is_file() else {}
            selected=data.setdefault("activePreset","default")
            preset=data.setdefault("presets",{}).setdefault(selected,{"mods":["vcmi","core"],"settings":{}})
            mods=preset.setdefault("mods",["vcmi","core"])
            optional=("eink-static","eink-white-cursors")+bundled
            configured=[name for name in mods if eink or name not in optional]
            if eink:
                configured.extend(name for name in optional if name not in configured and (
                    name not in bundled or name in available
                ))
            if configured != mods or not modsettings.is_file():
                preset["mods"]=configured
                CONFIG.mkdir(parents=True,exist_ok=True)
                with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=CONFIG,delete=False) as out:
                    json.dump(data,out,indent=2)
                    temp=Path(out.name)
                os.replace(temp,modsettings)
'''
s = s[:begin] + new + s[end:]
compile(s, str(ns.launcher), 'exec')
ns.launcher.write_bytes(s.replace('\n', sep).encode('utf-8'))
