#!/usr/bin/env python3
"""Switch the launcher to the single Hybrid UI; stop collecting test inputs."""
import argparse
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('launcher',type=Path)
ns=p.parse_args()
s=ns.launcher.read_bytes().decode('utf-8')
sep='\r\n' if '\r\n' in s else '\n'
s=s.replace('\r\n','\n')
a=s.index('                pad.one_finger_adjust=')
b=s.index('                print(f"HEROES_XI2_TOUCH',a)
s=s[:a]+'                print("HEROES_HYBRID_CORNER",flush=True)\n'+s[b:]
s=s.replace('from hero_input import HeroPointer, XITouch, RawTouchProbe','from hero_input import HeroPointer, XITouch')
s=s.replace('; panel_output=None; raw_touch=None','; panel_output=None')
s=s.replace('                    if raw_touch:\n                        raw_touch.poll()\n','')
s=s.replace('                if raw_touch is not None: raw_touch.close()\n','')
compile(s,str(ns.launcher),'exec')
ns.launcher.write_bytes(s.replace('\n',sep).encode('utf-8'))
