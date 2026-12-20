#!/usr/bin/env python3
"""Read the actual game cursor at the start of aiming and drop the duplicate tooltip."""
import argparse
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('launcher',type=Path)
ns=p.parse_args()
s=ns.launcher.read_bytes().decode('utf-8')
sep='\r\n' if '\r\n' in s else '\n'
s=s.replace('\r\n','\n')
a=s.index('class RightPreview:')
b=s.index('def main():',a)
s=s[:a]+s[b:]
def once(old,new):
    global s
    if s.count(old)!=1:
        raise ValueError(f'Unsupported launcher: {old[:90]}')
    s=s.replace(old,new,1)
a=s.index('                preview=RightPreview()')
b=s.index('                xi=XITouch',a)
s=s[:a]+'''                def game_motion(px,py): motion(child,-1,px,py,0)
                def game_button(detail,pressed):
                    button(child,detail,int(pressed),0)

                def sample_game_pointer():
                    root_id, child_id = L(), L()
                    rx, ry, wx, wy, mask = I(), I(), I(), I(), U()
                    if query_pointer(child,root(child),C.byref(root_id),C.byref(child_id),
                                     C.byref(rx),C.byref(ry),C.byref(wx),C.byref(wy),C.byref(mask)):
                        return rx.value, ry.value
                    return None

                refresh_input=batch.input if batching else lambda now: None
                pad=HeroPointer(game_motion,game_button,refresh_input,sample_game_pointer)
'''+s[b:]
needle='flush=bp("XFlush",I,P);'
a=s.index(needle)
s=s[:a]+'''query_pointer=bp("XQueryPointer",I,P,L,C.POINTER(L),C.POINTER(L),C.POINTER(I),C.POINTER(I),C.POINTER(I),C.POINTER(I),C.POINTER(U))
'''+s[a:]
once('        # The cursor and its corner preview can be far apart. Keep them\n        # from turning into one mostly unchanged rectangle.\n','')
once('                        overlay=preview.rev!=preview_drawn or preview.waiting(now)\n','')
s=s.replace(' or overlay','')
once('                            preview.observe(frame,now)\n                            preview.paint(frame,pad_font)\n','')
once('                                preview_drawn=preview.rev\n','')
if 'RightPreview' in s or 'preview.' in s:
    raise ValueError('Unexpected PPM preview remnants')
compile(s,str(ns.launcher),'exec')
ns.launcher.write_bytes(s.replace('\n',sep).encode('utf-8'))
