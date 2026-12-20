#!/usr/bin/env python3
"""Enable the validated GL16 partial refresh path on real E Ink presets."""
import argparse
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('launcher',type=Path)
p.add_argument('shell',type=Path)
args=p.parse_args()
def read(path):
    s=path.read_bytes().decode('utf-8')
    return s.replace('\r\n','\n'), '\r\n' if '\r\n' in s else '\n'
def repl(s,old,new):
    if s.count(old)!=1:
        raise ValueError(f'Unsupported launcher: {old[:80]}')
    return s.replace(old,new,1)
s,sp=read(args.launcher)
sh,shp=read(args.shell)
sh=repl(sh,'        export KINDLE_HEROES_EINK="$profile" XDG_CONFIG_HOME="$base/profile/config-$profile"\n',
'''        export KINDLE_HEROES_EINK="$profile" XDG_CONFIG_HOME="$base/profile/config-$profile"
        if [ "$1" = play ]; then
            export KINDLE_HEROES_GL16_FAST=1
        fi
''')
s=repl(s,'child=pic=gc=None; server=game=None; panel_output=None',
       'child=pic=gc=None; server=game=None; panel_output=None; panel_fd=None')
s=repl(s,'''                    if not fullscreen:
                        raise RuntimeError("GL16 Fast Mode requires the fullscreen Kindle profile")
                    panel_output=KindleGL16Fast(4,draw_w,draw_h)''',
'''                    if fullscreen:
                        try:
                            panel_fd=os.open("/dev/fb0",os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW)
                            panel_output=KindleGL16Fast(panel_fd,draw_w,draw_h)
                        except (OSError,ValueError) as err:
                            if panel_fd is not None:
                                os.close(panel_fd)
                                panel_fd=None
                            print(f"HEROES_DISPLAY_GL16_FALLBACK {err}",flush=True)
                    else:
                        print("HEROES_DISPLAY_GL16_FALLBACK requires fullscreen",flush=True)''')
s=repl(s,'''                                if panel_output is not None:
                                    panel_output.present(gray)
                                else:
                                    C.memmove(buf,gray,len(gray))''',
'''                                if panel_output is not None:
                                    try:
                                        panel_output.present(gray)
                                    except OSError as err:
                                        try:
                                            panel_output.close()
                                        except OSError as restore_err:
                                            print(f"HEROES_DISPLAY_GL16_RESTORE {restore_err}",flush=True)
                                        os.close(panel_fd)
                                        panel_fd=None
                                        panel_output=None
                                        boxes=[(0,0,draw_w,draw_h)]
                                        print(f"HEROES_DISPLAY_GL16_FALLBACK {err}",flush=True)
                                if panel_output is None:
                                    C.memmove(buf,gray,len(gray))''')
s=repl(s,'''            finally:
                if power_fd is not None:''','''            finally:
                if panel_fd is not None:
                    os.close(panel_fd)
                if power_fd is not None:''')
compile(s,str(args.launcher),'exec')
args.shell.write_bytes(sh.replace('\n',shp).encode('utf-8'))
args.launcher.write_bytes(s.replace('\n',sp).encode('utf-8'))
