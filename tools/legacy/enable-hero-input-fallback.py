#!/usr/bin/env python3
"""Wire the one-finger fallback and optional passive multi-touch diagnostic."""
import argparse
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('launcher',type=Path)
ns=p.parse_args()
s=ns.launcher.read_bytes().decode('utf-8')
sep='\r\n' if '\r\n' in s else '\n'
s=s.replace('\r\n','\n')
def once(old,new):
    global s
    if s.count(old)!=1:
        raise ValueError(f'Unsupported launcher: {old!r}')
    s=s.replace(old,new,1)
once('from hero_input import HeroPointer, XITouch',
     'from hero_input import HeroPointer, XITouch, RawTouchProbe')
once('child=pic=gc=None; server=game=None; panel_output=None',
     'child=pic=gc=None; server=game=None; panel_output=None; raw_touch=None')
once('                xi=XITouch(x,parent,w)\n',
     '''                xi=XITouch(x,parent,w)
                pad.one_finger_adjust=not xi.opcode or xi.capacity==1
                raw_touch=RawTouchProbe() if not os.environ.get("KINDLE_TEST_EMULATOR") and pad.one_finger_adjust else None
                if raw_touch:
                    print(f"HEROES_RAW_TOUCH devices={len(raw_touch.devices)}",flush=True)
                print(f"HEROES_HYBRID fallback={pad.one_finger_adjust}",flush=True)
''')
once('                    while pending(parent):\n',
     '''                    if raw_touch:
                        raw_touch.poll()
                    while pending(parent):
''')
once('                if panel_output is not None: panel_output.close()\n',
     '''                if raw_touch is not None: raw_touch.close()
                if panel_output is not None: panel_output.close()
''')
compile(s,str(ns.launcher),'exec')
ns.launcher.write_bytes(s.replace('\n',sep).encode('utf-8'))
