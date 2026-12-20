#!/usr/bin/python3
import ctypes as C, fcntl, filecmp, json, mmap, os, re, secrets, shutil, shlex, signal, stat, struct, subprocess, tempfile, time, zipfile
from pathlib import Path
from hero_input import HeroPointer, XITouch
from hero_input_trace import InputTrace
from PIL import Image, ImageDraw, ImageFont, ImageChops

BASE = Path(__file__).resolve().parents[1]
CONFIG = Path(os.environ["XDG_CONFIG_HOME"])/"vcmi"
CACHE = Path(os.environ["XDG_CACHE_HOME"])/"vcmi"
DATA = Path(os.environ["XDG_DATA_HOME"])/"vcmi"
W, H = 800, 600
BAR=66
VIEW_H=H+BAR
NATIVE_TITLE=b"L:A_N:application_ID:local.debian.heroes_WS:true_O:U"
I, U, L, P = C.c_int, C.c_uint, C.c_ulong, C.c_void_p
x, xt, libc = C.CDLL("libX11.so.6"), C.CDLL("libXtst.so.6"), C.CDLL(None)
def bind(lib, name, ret, *args):
    f = getattr(lib, name); f.restype = ret; f.argtypes = args
    return f
class ImageHead(C.Structure):
    _fields_ = [(k,I) for k in ("w","h","xoff","format")] + [("data",P)] + [(k,I) for k in ("order","unit","bit_order","pad","depth","stride","bpp")]
class Input(C.Structure):
    _fields_ = [("type",I),("serial",L),("send",I),("d",P)] + [(k,L) for k in ("window","root","sub","time")] + [(k,I) for k in ("x","y","root_x","root_y")] + [("state",U),("detail",U)]
class Client(C.Structure):
    _fields_=[("type",I),("serial",L),("send",I),("d",P),("window",L),("atom",L),("fmt",I),("data",C.c_long*5)]
class Event(C.Union):
    _fields_ = [("type",I),("input",Input),("client",Client),("pad",C.c_long*24)]
bp = lambda n,r,*args: bind(x,n,r,*args)
open_d=bp("XOpenDisplay",P,C.c_char_p); close_d=bp("XCloseDisplay",I,P)
root=bp("XDefaultRootWindow",L,P); depth=bp("XDefaultDepth",I,P,I)
visual=bp("XDefaultVisual",P,P,I); screen=bp("XDefaultScreen",I,P)
make=bp("XCreateSimpleWindow",L,P,L,I,I,U,U,U,L,L)
get=bp("XGetImage",P,P,L,I,I,U,U,L,I)
make_image=bp("XCreateImage",P,P,P,U,I,I,P,U,U,I,I)
destroy_image=bp("XDestroyImage",I,P)
put=bp("XPutImage",I,P,L,P,P,I,I,I,I,U,U)
geom=bp("XGetGeometry",I,P,L,C.POINTER(L),C.POINTER(I),C.POINTER(I),C.POINTER(U),C.POINTER(U),C.POINTER(U),C.POINTER(U))
clear=bp("XClearWindow",I,P,L)
white=bp("XWhitePixel",L,P,I)
gc_create=bp("XCreateGC",P,P,L,L,P); gc_free=bp("XFreeGC",I,P,P)
query_pointer=bp("XQueryPointer",I,P,L,C.POINTER(L),C.POINTER(L),C.POINTER(I),C.POINTER(I),C.POINTER(I),C.POINTER(I),C.POINTER(U))
flush=bp("XFlush",I,P); pending=bp("XPending",I,P); next_ev=bp("XNextEvent",I,P,C.POINTER(Event))
select=bp("XSelectInput",I,P,L,C.c_long); mapwin=bp("XMapRaised",I,P,L)
title=bp("XStoreName",I,P,L,C.c_char_p); atom=bp("XInternAtom",L,P,C.c_char_p,I)
proto=bp("XSetWMProtocols",I,P,L,C.POINTER(L),I)
key_sym=bp("XLookupKeysym",L,C.POINTER(Input),I)
key_code=bp("XKeysymToKeycode",C.c_ubyte,P,L)
motion=bind(xt,"XTestFakeMotionEvent",I,P,I,I,I,L)
button=bind(xt,"XTestFakeButtonEvent",I,P,U,I,L)
key=bind(xt,"XTestFakeKeyEvent",I,P,U,I,L)
alloc=bind(libc,"malloc",P,C.c_size_t)
free=bind(libc,"free",None,P)

def stop(p):
    if p is not None and p.poll() is None:
        p.terminate()
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired: p.kill(); p.wait()

def keep_game_windowed():
    path=CONFIG/"settings.json"
    if not path.is_file() or path.is_symlink(): return
    config=json.loads(path.read_text(encoding="utf-8"))
    video=config.setdefault("video",{})
    adventure=config.get("adventure")
    changed=video.get("fullscreen") is not False or video.get("cursor")!="software"
    video["cursor"]="software"
    print("HEROES_GAME_CURSOR software",flush=True)
    if isinstance(adventure,dict) and adventure.get("heroSpeed")==0:
        backup=path.with_name("settings.before-hero-speed.json")
        if backup.is_file() and not backup.is_symlink():
            try:
                prior=json.loads(backup.read_text(encoding="utf-8")).get("adventure",{})
                if "heroSpeed" in prior:
                    speed=prior["heroSpeed"]
                    if isinstance(speed,(int,float)) and not isinstance(speed,bool) and speed>0:
                        adventure["heroSpeed"]=speed
                        changed=True
                else:
                    adventure.pop("heroSpeed",None)
                    changed=True
            except (ValueError,OSError,AttributeError,TypeError):
                print("HEROES_HERO_SPEED_BACKUP_UNREADABLE",flush=True)
    if not changed: return
    video["fullscreen"]=False
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as out:
        stage=Path(out.name)
        try:
            json.dump(config,out,ensure_ascii=False,indent=2)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
            out.close()
            os.replace(stage,path)
        finally:
            stage.unlink(missing_ok=True)
    print("HEROES_WINDOWED_CONFIG",flush=True)


def unrotate_pointer(x,y,turn,panel_h):
    return (y,panel_h-1-x) if turn else (x,y)


def unscale_axis(value,source,dest):
    return ((2*value+1)*source)//(2*dest) if 0<=value<dest else -1


class ExitClicks:
    def __init__(self):
        self.clicks=[]
        self.down=None
        self.dropped=False

    def feed(self, timestamp, typ, code, value):
        if typ == 0 and code == 3:
            self.clicks.clear()
            self.down=None
            self.dropped=True
            return False
        if self.dropped:
            if typ == 0 and code == 0: self.dropped=False
            return False
        if (typ,code)!=(1,116):
            return False
        if value==1:
            if self.down is None: self.down=timestamp
        elif value==0 and self.down is not None:
            duration=timestamp-self.down
            self.down=None
            if not 0<=duration<=650000:
                self.clicks.clear()
                return False
            self.clicks=[t for t in self.clicks if 0<=timestamp-t<=2000000]
            self.clicks.append(timestamp)
            return len(self.clicks)>=4
        return False


def power_key_supported(bitmap):
    words=bitmap.split()
    if not words or any(re.fullmatch(r"[0-9a-fA-F]+",word) is None for word in words):
        return False
    # Kindle Paperwhite 11 uses 32-bit ARM input capability words.
    word,bit=divmod(116,32)
    return len(words)>word and bool(int(words[-word-1],16)&(1<<bit))


def open_power_event():
    for event in sorted(Path("/sys/class/input").glob("event*"),key=lambda p:(p.name!="event0",p.name)):
        if not re.fullmatch(r"event[0-9]+",event.name):
            continue
        fd=None
        try:
            if not power_key_supported((event/"device/capabilities/key").read_text(encoding="ascii")):
                continue
            fd=os.open("/dev/input/"+event.name,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW)
            info=os.fstat(fd)
            if stat.S_ISCHR(info.st_mode) and os.major(info.st_rdev)==13:
                return fd
        except (OSError,ValueError):
            pass
        if fd is not None:
            os.close(fd)
    return None


def check_power_fd(fd,state):
    try:
        data=os.read(fd,POWER_EVENT.size*64)
    except BlockingIOError:
        return fd,False
    except OSError:
        return None,False
    if not data or len(data)%POWER_EVENT.size:
        return None,False
    for sec,usec,typ,code,value in POWER_EVENT.iter_unpack(data):
        if state.feed(sec*1000000+usec,typ,code,value): return fd,True
    return fd,False


POWER_EVENT=struct.Struct("@llHHi")


def set_eink_animation(mod,disabled,profile,package):
    if mod.is_symlink() or disabled.is_symlink():
        raise RuntimeError("Unexpected symlink in the E Ink mod directory")
    if mod.exists() and disabled.exists():
        raise RuntimeError("Two E Ink mod copies found; neither was overwritten")
    if not profile:
        if mod.is_dir(): os.rename(mod,disabled)
        return
    if profile not in ("static","slow"):
        raise RuntimeError("Unknown animation profile")
    if not (package/"eink-Content.zip").is_file() or (
        profile == "slow" and not (package/"eink-Slow.zip").is_file()
    ) or not (BASE/"engine/Mods/eink-white-cursors/mod.json").is_file():
        raise RuntimeError("E Ink mods are not installed; run tools/prepare-game-data.py on your computer")
    manifest=json.loads((package/"eink-mod.json").read_text())
    if profile=="slow":
        manifest["filesystem"]={"":[{"type":"zip","path":"/Content.zip"},{"type":"zip","path":"/Slow.zip"}]}
    serialized=(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n").encode()
    mod.parent.mkdir(parents=True,exist_ok=True)
    if not mod.exists() and disabled.is_dir():
        os.rename(disabled,mod)
    mod.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".eink-incoming-",dir=mod.parent) as tmp:
        archives=[("eink-Content.zip","Content.zip")]
        if profile=="slow": archives.append(("eink-Slow.zip","Slow.zip"))
        for archive,local in archives:
            source,dst=package/archive,mod/local
            if not dst.is_file() or dst.is_symlink() or not filecmp.cmp(source,dst,shallow=False):
                with zipfile.ZipFile(source) as check:
                    if check.testzip() is not None: raise RuntimeError("Invalid E Ink animation archive")
                stage=Path(tmp)/local
                shutil.copyfile(source,stage)
                os.replace(stage,dst)
        target=mod/"mod.json"
        if target.is_symlink() or not target.is_file() or target.read_bytes()!=serialized:
            stage=Path(tmp)/"mod.json"
            stage.write_bytes(serialized)
            os.replace(stage,target)
    print("HEROES_EINK_PROFILE "+profile,flush=True)


class BattleLog:
    line_pattern=re.compile(rb"\]\s+(INFO|TRACE)\s+\[([^\]]+)\]\s+(global|network)\s+-\s+(.*)")
    start=re.compile(rb"Made second apply on cl:\s+\d*BattleStart\s*$")
    end=re.compile(rb"Made second apply on cl:\s+\d*BattleEnded\s*$")

    def __init__(self,path):
        self.path=path
        self.offset=0
        self.key=None
        self.tail=b""
        self.battle=False
        self.phase="startup"
        try:
            s=path.stat()
            self.key=(s.st_dev,s.st_ino)
            self.offset=s.st_size
        except OSError:
            pass

    def feed(self,data):
        lines=(self.tail+data).split(b"\n")
        self.tail=lines.pop()[-2048:]
        for line in lines:
            marker=self.line_pattern.search(line)
            if marker is None:
                continue
            severity,thread,component,message=marker.groups()
            phase=None
            if component==b"global" and severity==b"INFO":
                if b"Initialization of VCMI (together)" in message and self.phase=="startup":
                    phase="menu"
                elif message.startswith(b"Open map file:") and thread==b"runServer":
                    phase="map_load"
            elif component==b"network":
                if message.startswith(b"Initialized player interfaces"):
                    phase="map"
                elif message.startswith(b"Client stopped."):
                    phase="menu"
                elif thread==b"runNetwork" and self.start.search(message):
                    phase="battle"
                elif thread==b"runNetwork" and self.end.search(message):
                    phase="map"
            if phase and self.phase!=phase:
                self.phase=phase
                self.battle=phase=="battle"
                print("HEROES_FRAME_SCENE "+phase,flush=True)
        return self.battle

    def poll(self):
        try:
            with self.path.open("rb") as stream:
                s=os.fstat(stream.fileno())
                key=(s.st_dev,s.st_ino)
                if self.key!=key or s.st_size<self.offset:
                    self.key=key
                    self.offset=0
                    self.tail=b""
                    self.battle=False
                    self.phase="startup"
                if s.st_size>self.offset:
                    stream.seek(self.offset)
                    data=stream.read(32768)
                    self.offset+=len(data)
                    self.feed(data)
        except OSError:
            pass
        return self.battle


class HeroesMemory:
    def __init__(self,game,xvfb,launcher,proc=Path("/proc")):
        self.procs={"vcmi":game,"xvfb":xvfb,"launcher":launcher}
        self.proc=proc
        self.start=time.monotonic()
        self.next_rss=self.next_pss=0.
        self.phase=None
        self.peak={}
        self.min_available=None

    @staticmethod
    def read_metrics(file,keys,use_sum=False):
        data={}
        try:
            with file.open("r",encoding="ascii",errors="ignore") as stream:
                for line in stream:
                    key,sep,value=line.partition(":")
                    if not sep or key not in keys: continue
                    fields=value.split()
                    if not fields or not fields[0].isdigit(): continue
                    amount=int(fields[0])
                    data[key]=data.get(key,0)+amount if use_sum else amount
        except OSError:
            return {}
        return data

    def descendants(self,pid):
        visited={pid}
        pending=[pid]
        while pending and len(visited)<17:
            parent=pending.pop(0)
            for f in (self.proc/str(parent)/"task").glob("*/children"):
                try:
                    children=f.read_text().split()
                except OSError:
                    continue
                for item in children:
                    if not item.isdigit() or len(visited)>=17: continue
                    child=int(item)
                    if child in visited: continue
                    visited.add(child)
                    pending.append(child)
        return sorted(visited-{pid})

    def sample(self,phase,now):
        phase_change=self.phase!=phase
        if not phase_change and now<self.next_rss: return
        self.phase=phase
        self.next_rss=now+2.
        with_pss=phase_change or now>=self.next_pss
        if with_pss: self.next_pss=now+8.
        system=self.read_metrics(self.proc/"meminfo",{"MemTotal","MemAvailable","MemFree","SwapTotal","SwapFree","Shmem"})
        available=system.get("MemAvailable")
        if available is not None:
            self.min_available=available if self.min_available is None else min(available,self.min_available)
        pids=dict(self.procs)
        for pid in self.descendants(self.procs["vcmi"]):
            if pid in self.procs.values(): continue
            try:
                comm=(self.proc/str(pid)/"comm").read_text().strip()[:40]
            except OSError:
                continue
            pids[f"{comm}:{pid}"]=pid
        records={}
        for role,pid in pids.items():
            proc=self.proc/str(pid)
            row=self.read_metrics(proc/"status",{"VmRSS","VmHWM","VmSwap"})
            if not row: continue
            if with_pss:
                m=self.read_metrics(proc/"smaps_rollup",{"Pss","SwapPss"})
                if "Pss" not in m:
                    m=self.read_metrics(proc/"smaps",{"Pss","SwapPss"},True)
                row.update(m)
            records[role]=row
            peaks=self.peak.setdefault(phase,{}).setdefault(role,{})
            for key,amount in row.items():
                if key=="VmHWM": continue  # lifetime high-water mark, not a phase peak
                peaks[key]=max(peaks.get(key,0),amount)
        print("HEROES_MEM "+json.dumps(dict(t_s=round(now-self.start,1),phase=phase,system_kib=system,processes_kib=records),separators=(",",":")),flush=True)

    def report(self):
        print("HEROES_MEM_SUMMARY "+json.dumps(dict(peak_kib=self.peak,min_mem_available_kib=self.min_available),separators=(",",":")),flush=True)


class FrameBatch:
    quiet=.20
    cap=.50

    def scene(self,battle):
        self.quiet=.20
        self.cap=.50

    def wait(self,now,battle):
        limit=.04 if battle else .075
        if self.pending is None:
            return limit
        due=min(self.changed+self.quiet,self.pending+self.cap)
        return max(.007,min(limit,due-now))

    def __init__(self):
        self.shown=None
        self.latest=None
        self.pending=None
        self.changed=0.
        self.input_until=0.

    def input(self,now):
        self.input_until=now+.30

    def draw(self,signature,now,force=False):
        if force:
            self.latest=self.shown=signature
            self.pending=None
            return True
        if signature==self.shown:
            self.latest=signature
            self.pending=None
            return False
        if self.pending is None:
            self.pending=now
        if signature!=self.latest:
            self.latest=signature
            self.changed=now
        urgent=self.input_until>now
        if not (urgent or now-self.changed>=self.quiet or now-self.pending>=self.cap):
            return False
        if urgent:
            self.input_until=0.
        self.shown=signature
        self.pending=None
        return True


class KindleGL16Fast:
    # PW5: validated against FBInk's 32-bit MTK ABI (96-byte update).
    GET=0xc004463c
    SET=0x4004463b
    UPDATE=0x4060462e
    FLAG=0x80000000

    def get_fast(self):
        field=bytearray(struct.pack("<I",self.FLAG|0xff))
        fcntl.ioctl(self.fd,self.GET,field,True)
        value,=struct.unpack("<I",field)
        if value & ~(self.FLAG|0x3f):
            raise OSError("Unrecognized Fast Mode state")
        return value & 0x3f

    def set_fast(self,value):
        fcntl.ioctl(self.fd,self.SET,struct.pack("<I",self.FLAG|value))

    def __init__(self,fd,width,height):
        self.fd=fd
        self.fb=None
        self.saved=None
        self.handlers={}
        self.marker=(int(time.time()) ^ (os.getpid()<<16)) & 0xffffffff
        # fb_fix_screeninfo is 68 bytes on the 32-bit Kindle.
        fixed=bytearray(68)
        var=bytearray(160)
        fd_stat=os.fstat(fd)
        if not stat.S_ISCHR(fd_stat.st_mode) or os.major(fd_stat.st_rdev)!=29:
            raise OSError("No Kindle framebuffer descriptor")
        fcntl.ioctl(fd,0x4602,fixed,True)
        fcntl.ioctl(fd,0x4600,var,True)
        id_=fixed[:16].split(b"\0",1)[0]
        size,=struct.unpack_from("<I",fixed,20)
        stride,=struct.unpack_from("<I",fixed,44)
        x,y,vx,vy,ox,oy,bpp,gray=struct.unpack_from("<8I",var)
        if (id_,x,y,bpp,ox,oy)!=(b"hwtcon_v2",width,height,8,0,0) or not width<=stride<=4096 or not stride*height<=size<=32*1024*1024:
            raise OSError(f"Unexpected framebuffer: {id_!r} {x}x{y}, {bpp}bpp, stride {stride}")
        self.width,self.height,self.stride=width,height,stride
        self.inverted=(gray==2)
        original=self.get_fast()
        try:
            self.fb=mmap.mmap(fd,size,flags=mmap.MAP_SHARED,prot=mmap.PROT_READ|mmap.PROT_WRITE)
            for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):
                self.handlers[sig]=signal.signal(sig,self.interrupted)
            if not original&1:
                self.saved=original
                self.set_fast(original|1)
                if self.get_fast()!=(original|1):
                    raise OSError("Driver did not confirm Fast Mode")
        except BaseException:
            self.close()
            raise
        print("HEROES_DISPLAY_GL16_FAST ready",flush=True)

    @staticmethod
    def interrupted(signum,frame):
        raise SystemExit(128+signum)

    @staticmethod
    def packet(width,height,marker):
        return struct.pack("<24I",0,0,width,height,3,0,marker,4096,0,0,0,*([0]*9),1,2,0,0)

    def present(self,gray):
        if len(gray)!=self.width*self.height:
            raise ValueError("Invalid framebuffer image size")
        if self.inverted:
            gray=gray.translate(bytes(range(255,-1,-1)))
        if self.width==self.stride:
            self.fb[:len(gray)]=gray
        else:
            for y in range(self.height):
                a=y*self.width; b=y*self.stride
                self.fb[b:b+self.width]=gray[a:a+self.width]
        self.marker=(self.marker+1)&0xffffffff or 1
        fcntl.ioctl(self.fd,self.UPDATE,self.packet(self.width,self.height,self.marker))

    def close(self):
        try:
            if self.saved is not None:
                saved=self.saved
                self.set_fast(saved)
                if self.get_fast()!=saved:
                    raise OSError("Fast Mode restore not verified; restart Kindle")
                self.saved=None
                print("HEROES_DISPLAY_FAST_RESTORED",flush=True)
        finally:
            if self.fb is not None:
                self.fb.close()
                self.fb=None
            for sig,value in self.handlers.items():
                signal.signal(sig,value)
            self.handlers.clear()


class TouchButtons:
    HOLD_SECONDS = .55
    DRAG_RADIUS = 12

    def __init__(self, move, button, changed):
        self.move, self.button, self.changed = move, button, changed
        self.origin = None
        self.down = None

    def start(self, point, now, stamp):
        if point is None or self.origin is not None:
            return
        self.origin, self.started, self.stamp = point, now, stamp
        self.move(*point)

    def send(self, number, pressed, now):
        self.changed(now)
        self.button(number, pressed)

    def move_finger(self, point, now):
        if point is None:
            if self.down is None:
                self.origin = None
            return
        if self.origin is not None and self.down is None:
            dx, dy = point[0] - self.origin[0], point[1] - self.origin[1]
            if dx*dx + dy*dy < self.DRAG_RADIUS**2:
                return
            self.move(*self.origin)
            self.send(1, True, now)
            self.down = 1
        self.move(*point)

    def tick(self, now):
        if self.origin is not None and self.down is None and now - self.started >= self.HOLD_SECONDS:
            self.move(*self.origin)
            self.send(3, True, now)
            self.down = 3

    def finish(self, point, now, stamp):
        if self.origin is None:
            return
        if self.down is None and point is not None:
            dx, dy = point[0] - self.origin[0], point[1] - self.origin[1]
            hold_ms = ((stamp - self.stamp) & 0xFFFFFFFF) if stamp and self.stamp else (now-self.started)*1000
            held = self.HOLD_SECONDS*1000 <= hold_ms < 60000 and dx*dx + dy*dy < self.DRAG_RADIUS**2
            self.down = 3 if held else 1
            self.move(*self.origin)
            self.send(self.down, True, now)
        if self.down is not None:
            if point is not None and self.down == 1:
                self.move(*point)
            self.send(self.down, False, now)
        self.origin = self.down = None


def box_area(box):
    return (box[2]-box[0])*(box[3]-box[1])


class RegionalFrames:
    LARGE_INTERVAL=.30

    def __init__(self):
        self.previous=None
        self.large_at=-10.
        self.due=0.
        self.frames=self.regions=self.pixels=self.full=self.skipped=0

    @staticmethod
    def changed_regions(diff,bounds):
        x1,y1,x2,y2=bounds
        if box_area(bounds)<=diff.width*diff.height*.16:
            return [bounds]
        parts=[]
        mx,my=(x1+x2)//2,(y1+y2)//2
        for a,b,c,d in ((x1,y1,mx,my),(mx,y1,x2,my),(x1,my,mx,y2),(mx,my,x2,y2)):
            if a>=c or b>=d: continue
            t=diff.crop((a,b,c,d)).getbbox()
            if t: parts.append((a+t[0],b+t[1],a+t[2],b+t[3]))
        while True:
            merged=False
            for i,k in enumerate(parts):
                for j,q in enumerate(parts[i+1:],i+1):
                    join=(min(k[0],q[0]),min(k[1],q[1]),max(k[2],q[2]),max(k[3],q[3]))
                    if box_area(join)<=1.12*(box_area(k)+box_area(q)):
                        parts[i]=join
                        del parts[j]
                        merged=True
                        break
                if merged: break
            if not merged: break
        return parts or [bounds]

    def plan(self,frame,now,force=False,whole_only=False):
        whole=(0,0,*frame.size)
        if force or self.previous is None or self.previous.size!=frame.size:
            boxes=[whole]
            large=True
        else:
            diff=ImageChops.difference(self.previous,frame)
            bounds=diff.getbbox()
            if bounds is None:
                self.skipped+=1
                self.due=0.
                return []
            boxes=[whole] if whole_only else self.changed_regions(diff,bounds)
            coverage=sum(map(box_area,boxes))/box_area(whole)
            if coverage>=.65 and not whole_only: boxes=[bounds]
            large=coverage>=.35
            if large and now < self.large_at+self.LARGE_INTERVAL:
                self.due=self.large_at+self.LARGE_INTERVAL
                return []
        self.due=0.
        if large: self.large_at=now
        self.previous=frame
        self.frames+=1
        self.regions+=len(boxes)
        self.pixels+=sum(map(box_area,boxes))
        self.full+=int(boxes==[whole])
        return boxes


def main():
    turn=os.environ.get("KINDLE_HEROES_ROTATE")=="1"
    bigger=turn and os.environ.get("KINDLE_HEROES_SCALE")=="1"
    if os.environ.get("DISPLAY") != ":0" and not os.environ.get("KINDLE_TEST_EMULATOR"):
        raise RuntimeError("Expected the existing Kindle display")
    mod=DATA/"Mods/eink-static"
    disabled=DATA/"eink-static.disabled"
    cache=CACHE
    cache.mkdir(parents=True,exist_ok=True)
    data=DATA/"Data"
    if not (data/"H3bitmap.lod").is_file() or not (data/"H3sprite.lod").is_file():
        raise RuntimeError("Heroes III data not found: see the README for the required Data directory")
    if Path("/tmp/.X11-unix/X77").exists():
        raise RuntimeError("Close the Debian desktop before starting VCMI")
    with (cache/"kindle-window.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        eink=os.environ.get("KINDLE_HEROES_EINK","")
        set_eink_animation(mod,disabled,eink,BASE/"setup/eink")
        modsettings=CONFIG/"modSettings.json"
        bundled=("eink-town-contrast","eink-hero-bars","eink-map-flags")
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
        keep_game_windowed()
        parent=open_d(None)
        if not parent: raise RuntimeError("Cannot connect to Kindle display")
        child=pic=gc=None; server=game=None; panel_output=None; panel_fd=None; trace=None
        srv_path=Path("/tmp/h3sv")
        owns_srv=False
        power_fd=None
        try:
            power_state=ExitClicks()
            if os.environ.get("KINDLE_HEROES_POWER")=="1":
                power_fd=open_power_event()
            print("HEROES_POWER_SHORTCUT " + ("ready" if power_fd is not None else "unavailable"),flush=True)
            fullscreen=bigger and power_fd is not None
            print("HEROES_DISPLAY_MODE "+("fullscreen-landscape" if fullscreen else "landscape-with-exit"),flush=True)
            panel_h=H if fullscreen else VIEW_H
            draw_w,draw_h=((1236,1236*W//panel_h) if bigger else (panel_h,W)) if turn else (W,panel_h)
            if depth(parent,screen(parent)) != 8: raise RuntimeError("Expected Kindle 8-bit display")
            panel=Image.new("L",(W,panel_h),255)
            if not fullscreen:
                font=ImageFont.truetype(str(BASE/"share/DejaVuSans.ttf"),29)
                draw=ImageDraw.Draw(panel)
                draw.rectangle((0,H,W-1,VIEW_H-1),fill=240)
                draw.rectangle((260,H+7,540,VIEW_H-8),fill=230,outline=35,width=2)
                draw.text((W//2,H+BAR//2),"Return to Kindle",anchor="mm",font=font,fill=0)
            with tempfile.TemporaryDirectory(prefix="heroes3-x11-") as tmp:
                auth=Path(tmp)/"auth"; auth.touch(mode=0o600)
                display=next((f":{n}" for n in range(78,83) if not Path(f"/tmp/.X{n}-lock").exists() and not Path(f"/tmp/.X11-unix/X{n}").exists()),None)
                if display is None: raise RuntimeError("No free local X11 display")
                env=dict(os.environ,DISPLAY=display,XAUTHORITY=str(auth),SDL_VIDEODRIVER="x11",SDL_RENDER_DRIVER="software")
                if not Path("/dev/snd").is_dir() and not env.get("PULSE_SERVER"): env["SDL_AUDIODRIVER"]="dummy"
                subprocess.run([str(BASE/"bin/xauth-host"),"-f",str(auth),"add",display,"MIT-MAGIC-COOKIE-1",secrets.token_hex(16)],check=True)
                server=subprocess.Popen([str(BASE/"bin/xvfb-host"),display,"-xkbdir",str(BASE/"share/xkb"),"-screen","0",f"{W}x{H}x24","-nolisten","tcp","-auth",str(auth)],cwd=BASE,env=env)
                old=os.environ.get("XAUTHORITY")
                try:
                    os.environ["XAUTHORITY"]=str(auth)
                    for _ in range(60):
                        child=open_d(display.encode())
                        if child or server.poll() is not None: break
                        time.sleep(.1)
                finally:
                    if old is not None: os.environ["XAUTHORITY"]=old
                    else: os.environ.pop("XAUTHORITY",None)
                if not child or depth(child,screen(child))!=24: raise RuntimeError("The local 24-bit screen did not start")
                w=make(parent,root(parent),0,0,1236,1648,0,0,white(parent,screen(parent)))
                title(parent,w,NATIVE_TITLE)
                wr,wx,wy,ww,wh,wb,wd=L(),I(),I(),U(),U(),U(),U()
                def position():
                    if not geom(parent,w,C.byref(wr),C.byref(wx),C.byref(wy),C.byref(ww),C.byref(wh),C.byref(wb),C.byref(wd)):
                        return 0,0
                    return max(0,(ww.value-draw_w)//2),max(0,(wh.value-draw_h)//2)
                ox,oy=position()
                delete=atom(parent,b"WM_DELETE_WINDOW",0)
                proto(parent,w,C.byref(L(delete)),1)
                select(parent,w,(1<<0)|(1<<1)|(1<<2)|(1<<3)|(1<<6)|(1<<15)|(1<<17))
                gc=gc_create(parent,w,0,None)
                buf=alloc(draw_w*draw_h)
                if not buf: raise MemoryError
                pic=make_image(parent,visual(parent,screen(parent)),8,2,0,buf,draw_w,draw_h,8,draw_w)
                if not pic: free(buf); raise RuntimeError("Cannot create grayscale buffer")
                mapwin(parent,w); flush(parent)
                if os.environ.get("KINDLE_HEROES_GL16_FAST")=="1":
                    if fullscreen:
                        try:
                            panel_fd=os.open("/dev/fb0",os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW)
                            panel_output=KindleGL16Fast(panel_fd,draw_w,draw_h)
                        except (OSError,ValueError) as err:
                            if panel_fd is not None:
                                os.close(panel_fd)
                                panel_fd=None
                            print(f"HEROES_DISPLAY_GL16_FALLBACK {err}",flush=True)
                    else:
                        print("HEROES_DISPLAY_GL16_FALLBACK requires fullscreen",flush=True)
                env.update(MALLOC_ARENA_MAX="2",OMP_NUM_THREADS="1")
                scene=BattleLog(cache/"VCMI_Client_log.txt")
                play=os.environ.get("KINDLE_HOST_PLAY")=="1"
                duration=int(os.environ.get("KINDLE_TEST_DURATION","55"))
                argv=[str(BASE/"bin/vcmi-host"),"--disable-video","--oneGoodAI","--nointro"]
                if not play:
                    argv.append("--donotstartserver")
                if os.environ.get("KINDLE_TEST_EMULATOR") and os.environ.get("KINDLE_TEST_MAP"):
                    argv.extend(("--testmap",os.environ["KINDLE_TEST_MAP"]))
                game=subprocess.Popen(argv,cwd=BASE/"engine",env=env,stdin=subprocess.DEVNULL,start_new_session=True)
                print("HEROES_HOST_PLAY" if play else "HEROES_HOST_SCREEN_ONLY",flush=True)
                print("HEROES_WINDOW_READY",flush=True)
                mem=HeroesMemory(game.pid,server.pid,os.getpid()) if os.environ.get("KINDLE_HEROES_MEMTEST")=="1" else None
                batching=True
                batch=FrameBatch()
                regional=RegionalFrames()
                if os.environ.get("KINDLE_HEROES_INPUT_TRACE")=="1":
                    trace=InputTrace(BASE/"input-trace.jsonl")
                def game_motion(px,py):
                    motion(child,-1,px,py,0)
                    if trace is not None:
                        trace.write("game_motion", point=(px,py))
                def game_button(detail,pressed):
                    button(child,detail,int(pressed),0)
                    if trace is not None:
                        trace.write("game_button", button=detail, down=bool(pressed))

                def sample_game_pointer():
                    root_id, child_id = L(), L()
                    rx, ry, wx, wy, mask = I(), I(), I(), I(), U()
                    if query_pointer(child,root(child),C.byref(root_id),C.byref(child_id),
                                     C.byref(rx),C.byref(ry),C.byref(wx),C.byref(wy),C.byref(mask)):
                        return rx.value, ry.value
                    return None

                refresh_input=batch.input if batching else lambda now: None
                def game_map_action(action):
                    # VCMI 1.7.5: keypad zoom, BackSpace and F5.
                    sym={"in":0xFFAB,"out":0xFFAD,"reset":0xFF08,"track_hero":0xFFC2}[action]
                    code=key_code(child,sym)
                    if code:
                        key(child,code,1,0)
                        key(child,code,0,0)
                pad=HeroPointer(game_motion,game_button,refresh_input,sample_game_pointer,game_map_action)
                xi=XITouch(x,parent,w)
                print("HEROES_HYBRID_CORNER",flush=True)
                print(f"HEROES_XI2_TOUCH enabled={bool(xi.opcode)} capacity={xi.capacity}",flush=True)
                touch=TouchButtons(pad.move_game,game_button,refresh_input)
                print("HEROES_TOUCH_RIGHT_HOLD 550ms",flush=True)
                pad_font=ImageFont.truetype(str(BASE/"share/DejaVuSans.ttf"),16)
                pad_drawn=None; pad_draw_at=0
                print("HEROES_TOUCHPAD_READY all_scenes",flush=True)

                def decode_point(event_x,event_y):
                    rx,ry=round(event_x)-ox,round(event_y)-oy
                    if bigger:
                        rx,ry=unscale_axis(rx,panel_h,draw_w),unscale_axis(ry,W,draw_h)
                    return unrotate_pointer(rx,ry,turn,panel_h)

                def in_game(px,py):
                    return (px,py) if 0<=px<W and 0<=py<H else None

                def exit_bar(kind,detail,px,py):
                    return not fullscreen and kind==5 and detail==1 and 260<=px<=540 and H+7<=py<panel_h-7

                def dispatch_pointer(kind,detail,point,now,stamp):
                    if pad.feed(kind,detail,point,now,stamp): return True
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

                raw_point=None
                def traced_pointer(kind,detail,point,now,stamp):
                    if trace.file is None or (kind==6 and pad.path is None):
                        return dispatch_pointer(kind,detail,point,now,stamp)
                    trace.before(kind,detail)
                    before=trace.state(pad)
                    handled=dispatch_pointer(kind,detail,point,now,stamp)
                    actual=sample_game_pointer() if kind in (4,5) else None
                    trace.pointer(kind,detail,point,now,stamp,raw_point,scene.phase,
                                  before,trace.state(pad),actual)
                    return handled
                single_pointer=traced_pointer if trace is not None else dispatch_pointer

                last=None; ev=Event(); dirty=True; end=False
                print("HEROES_FRAME_BATCH "+("map=500ms battle=500ms regional=on" if batching else "regional=on"),flush=True)
                battle=False
                first_graphics=False; started=time.monotonic(); probe_at=started+12
                while game.poll() is None and not end:
                    battle=scene.poll()
                    if mem: mem.sample(scene.phase,time.monotonic())
                    pad.scene(battle,time.monotonic(),scene.phase)
                    if batching: batch.scene(battle)
                    if power_fd is not None:
                        current_fd=power_fd
                        power_fd,exit_requested=check_power_fd(current_fd,power_state)
                        if power_fd is None:
                            os.close(current_fd)
                            if fullscreen:
                                print("HEROES_EXIT_POWER_INPUT_LOST",flush=True)
                                end=True
                                break
                        if exit_requested:
                            print("HEROES_EXIT_POWER_4",flush=True)
                            end=True
                            break
                    while pending(parent):
                        next_ev(parent,C.byref(ev)); e=ev.input; typ=ev.type
                        if typ in (2,3):
                            sym=key_sym(C.byref(e),0)
                            code=key_code(child,sym) if sym else 0
                            if code:
                                if batching and typ==2: batch.input(time.monotonic())
                                key(child,code,int(typ==2),0)
                        elif typ == 35:
                            src=xi.unpack(ev)
                            if src is None: continue
                            kind,detail,sx,sy,stamp,device=src
                            now=time.monotonic()
                            raw_point=(round(sx),round(sy)) if trace is not None else None
                            ix,iy=decode_point(sx,sy)
                            point=in_game(ix,iy)
                            if kind in (18,19,20):
                                if kind==20 and len(pad.contacts)==1 and exit_bar(5,1,ix,iy):
                                    end=True; break
                                pad.contact(kind,(device,detail),point,now,stamp,single_pointer)
                            else:
                                if exit_bar(kind,detail,ix,iy):
                                    end=True; break
                                single_pointer(kind,detail,point,now,stamp)
                        elif typ in (4,5,6) and not xi.opcode:
                            raw_point=(e.x,e.y) if trace is not None else None
                            px,py=decode_point(e.x,e.y)
                            if exit_bar(typ,e.detail,px,py):
                                end=True; break
                            single_pointer(typ,e.detail,in_game(px,py),time.monotonic(),e.time)
                        elif typ==12: dirty=True
                        elif typ==22:
                            ox,oy=position(); clear(parent,w); dirty=True
                        elif typ==17 or (typ==33 and ev.client.data[0]==delete): end=True; break
                    if end: break
                    touch.tick(time.monotonic())
                    flush(child)
                    raw=get(child,root(child),0,0,W,H,L(-1).value,2)
                    if raw:
                        try:
                            info=C.cast(raw,C.POINTER(ImageHead)).contents
                            if info.bpp!=32 or info.order!=0: raise RuntimeError("Unexpected VCMI pixel layout")
                            stride=info.stride
                            pixels=C.string_at(info.data,stride*H)
                        finally: destroy_image(raw)
                        now=time.monotonic()
                        pad_label=pad.label()
                        pad_changed=pad_drawn!=pad_label
                        pad_immediate=pad_changed and (pad_drawn is None or pad_drawn[:3]!=pad_label[:3])
                        pad_refresh=pad_changed and (pad_immediate or now>=pad_draw_at)
                        retry=regional.due>0 and now>=regional.due
                        if batching:
                            draw_now=batch.draw(hash(pixels),now,dirty or pad_refresh or retry)
                        else:
                            draw_now=dirty or pad_refresh or retry or pixels!=last
                            last=pixels
                        if draw_now:
                            full_redraw=dirty
                            dirty=False
                            frame=Image.frombytes("RGB",(W,H),pixels,"raw","BGRX",stride,1).convert("L")
                            low,high=frame.getextrema()
                            if not first_graphics and low!=high:
                                first_graphics=True
                                print(f"HEROES_XVFB_FIRST_GRAPHICS t={time.monotonic()-started:.1f}s pixels={low}..{high}",flush=True)
                            pad.paint(frame,pad_font)
                            panel.paste(frame,(0,0))
                            frame_out=panel.transpose(Image.Transpose.ROTATE_270) if turn else panel
                            if bigger:
                                frame_out=frame_out.resize((draw_w,draw_h),Image.Resampling.NEAREST)
                            boxes=regional.plan(frame_out,now,full_redraw,panel_output is not None)
                            if regional.due==0.:
                                pad_drawn=pad_label; pad_draw_at=now+.10
                            if boxes:
                                gray=frame_out.tobytes()
                                if panel_output is not None:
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
                                    C.memmove(buf,gray,len(gray))
                                    for x1,y1,x2,y2 in boxes:
                                        put(parent,w,gc,pic,x1,y1,ox+x1,oy+y1,x2-x1,y2-y1)
                                    flush(parent)
                    if not first_graphics and probe_at is not None and time.monotonic()>=probe_at:
                        print(f"HEROES_XVFB_NO_GRAPHICS t={time.monotonic()-started:.1f}s game_status={game.poll()}",flush=True)
                        probe_at=None
                    if duration and time.monotonic()-started >= duration:
                        end=True
                    time.sleep(batch.wait(time.monotonic(),battle) if batching else .20)
                if mem: mem.report()
                print(f"HEROES_PRESENT frames={regional.frames} regions={regional.regions} pixels={regional.pixels} full={regional.full} identical_skipped={regional.skipped}",flush=True)
                pad.close_popup(time.monotonic()); pad.cancel(); flush(child)
                if not end and game.returncode: raise RuntimeError(f"VCMI exited with code {game.returncode}")
        finally:
            try:
                if trace is not None: trace.close()
                if panel_output is not None: panel_output.close()
            finally:
                if panel_fd is not None:
                    os.close(panel_fd)
                if power_fd is not None:
                    os.close(power_fd)
                if game is not None:
                    try:
                        os.killpg(game.pid,signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                stop(game)
                if game is not None:
                    try:
                        os.killpg(game.pid,signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                if owns_srv:
                    (srv_path/"vcmiserver").unlink(missing_ok=True)
                    (srv_path/"lib").unlink(missing_ok=True)
                    srv_path.rmdir()
                if child: close_d(child)
                stop(server)
                if pic: destroy_image(pic)
                if gc: gc_free(parent,gc)
                close_d(parent)

if __name__=="__main__":
    main()
