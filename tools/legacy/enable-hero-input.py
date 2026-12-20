#!/usr/bin/env python3
"""Wire the separate pointer module into the existing Kindle VCMI launcher."""
import argparse
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('launcher',type=Path)
ns=p.parse_args()
s=ns.launcher.read_bytes().decode('utf-8')
sep='\r\n' if '\r\n' in s else '\n'
s=s.replace('\r\n','\n')
a=s.index('class BattleTouchpad:')
b=s.index('def main():',a)
s=s[:a]+s[b:]
s=s.replace('from pathlib import Path\n','from pathlib import Path\nfrom hero_input import HeroPointer, XITouch\n',1)
s=s.replace('pad=BattleTouchpad(game_motion,game_button,refresh_input)','''pad=HeroPointer(game_motion,game_button,refresh_input)
                xi=XITouch(x,parent,w)
                print(f"HEROES_XI2_TOUCH enabled={bool(xi.opcode)} capacity={xi.capacity}",flush=True)''',1)
a=s.index('                    while pending(parent):',s.index('pad=HeroPointer'))
b=s.index('                        elif typ==12:',a)
chunk=s[a:b]
k=chunk.index('                        elif typ in (4,5,6):')
chunk=chunk[:k]+'''                        elif typ == 35:
                            src=xi.unpack(ev)
                            if src is None: continue
                            kind,detail,sx,sy,stamp,device=src
                            now=time.monotonic()
                            point=in_game(*decode_point(sx,sy))
                            if kind in (18,19,20):
                                pad.contact(kind,(device,detail),point,now,stamp,single_pointer)
                            else:
                                ix,iy=decode_point(sx,sy)
                                if exit_bar(kind,detail,ix,iy):
                                    end=True; break
                                single_pointer(kind,detail,point,now,stamp)
                        elif typ in (4,5,6) and not xi.opcode:
                            px,py=decode_point(e.x,e.y)
                            if exit_bar(typ,e.detail,px,py):
                                end=True; break
                            single_pointer(typ,e.detail,in_game(px,py),time.monotonic(),e.time)
'''
s=s[:a]+chunk+s[b:]
a=s.index('                last=None; ev=Event(); dirty=True; end=False')
s=s[:a]+'''                def decode_point(event_x,event_y):
                    rx,ry=round(event_x)-ox,round(event_y)-oy
                    if bigger:
                        rx,ry=unscale_axis(rx,panel_h,draw_w),unscale_axis(ry,W,draw_h)
                    return unrotate_pointer(rx,ry,turn,panel_h)

                def in_game(px,py):
                    return (px,py) if 0<=px<W and 0<=py<H else None

                def exit_bar(kind,detail,px,py):
                    return not fullscreen and kind==5 and detail==1 and 260<=px<=540 and H+7<=py<panel_h-7

                def single_pointer(kind,detail,point,now,stamp):
                    if pad.feed(kind,detail,point,now): return True
                    if kind==6:
                        touch.move_finger(point,now)
                    elif detail==1 and kind==4:
                        touch.start(point,now,stamp)
                    elif detail==1 and kind==5:
                        touch.finish(point,now,stamp)
                    elif 2<=detail<=7 and (point is not None or kind==5):
                        if point is not None:
                            pad.move_game(*point)
                        if batching: batch.input(now)
                        game_button(detail,kind==4)
                    return True

'''+s[a:]
# XI2 touch can still hit the rescue strip when the power shortcut is unavailable.
s=s.replace('''                            point=in_game(*decode_point(sx,sy))
                            if kind in (18,19,20):
                                pad.contact(kind,(device,detail),point,now,stamp,single_pointer)
                            else:
                                ix,iy=decode_point(sx,sy)''','''                            ix,iy=decode_point(sx,sy)
                            point=in_game(ix,iy)
                            if kind in (18,19,20):
                                if kind==20 and len(pad.contacts)==1 and exit_bar(5,1,ix,iy):
                                    end=True; break
                                pad.contact(kind,(device,detail),point,now,stamp,single_pointer)
                            else:''')
compile(s,str(ns.launcher),'exec')
ns.launcher.write_bytes(s.replace('\n',sep).encode('utf-8'))
