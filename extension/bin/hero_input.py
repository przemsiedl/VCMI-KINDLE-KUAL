"""Pointer modes for the Kindle screen and optional XInput2 touch contacts."""
import ctypes as C
import os, re, stat, struct
from pathlib import Path

I, U, L, P = C.c_int, C.c_uint, C.c_ulong, C.c_void_p
W, H = 800, 600


class Cookie(C.Structure):
    _fields_ = [('type', I), ('serial', L), ('send_event', I), ('display', P),
                ('extension', I), ('evtype', I), ('cookie', U), ('data', P)]


class DeviceEvent(C.Structure):
    # Prefix of XIDeviceEvent, ending at flags.
    _fields_ = [('type', I), ('serial', L), ('send_event', I), ('display', P),
                ('extension', I), ('evtype', I), ('time', L), ('deviceid', I),
                ('sourceid', I), ('detail', I), ('root', L), ('event', L),
                ('child', L), ('root_x', C.c_double), ('root_y', C.c_double),
                ('event_x', C.c_double), ('event_y', C.c_double), ('flags', I)]


class DeviceInfo(C.Structure):
    _fields_ = [('deviceid', I), ('name', P), ('use', I), ('attachment', I),
                ('enabled', I), ('num_classes', I), ('classes', C.POINTER(P))]


class TouchClass(C.Structure):
    _fields_ = [('type', I), ('sourceid', I), ('mode', I), ('num_touches', I)]


class EventMask(C.Structure):
    _fields_ = [('deviceid', I), ('mask_len', I), ('mask', C.POINTER(C.c_ubyte))]


class XITouch:
    def __init__(self, xlib, display, window):
        self.display, self.window = display, window
        self.opcode = 0
        self.sources = set()
        self.capacity = 0
        try:
            xi = C.CDLL("libXi.so.6")
            def bind(lib, name, ret, *args):
                f = getattr(lib, name)
                f.restype, f.argtypes = ret, args
                return f
            query = bind(xlib, "XQueryExtension", I, P, C.c_char_p, C.POINTER(I), C.POINTER(I), C.POINTER(I))
            opcode, event, err = I(), I(), I()
            if not query(display, b"XInputExtension", C.byref(opcode), C.byref(event), C.byref(err)):
                return
            version = bind(xi, "XIQueryVersion", I, P, C.POINTER(I), C.POINTER(I))
            major, minor = I(2), I(2)
            if version(display, C.byref(major), C.byref(minor)) or (major.value, minor.value) < (2, 2):
                return
            devices = bind(xi, "XIQueryDevice", C.POINTER(DeviceInfo), P, I, C.POINTER(I))
            release = bind(xi, "XIFreeDeviceInfo", None, C.POINTER(DeviceInfo))
            count = I()
            info = devices(display, 0, C.byref(count))
            if not info:
                return
            try:
                for i in range(count.value):
                    dev = info[i]
                    if not dev.enabled:
                        continue
                    for j in range(dev.num_classes):
                        ptr = dev.classes[j]
                        if ptr and C.cast(ptr, C.POINTER(I))[0] == 8:  # XITouchClass
                            c = C.cast(ptr, C.POINTER(TouchClass)).contents
                            if c.mode == 1:  # direct touchscreen, not a separate trackpad
                                self.sources.add(c.sourceid)
                                self.capacity = max(self.capacity, c.num_touches)
            finally:
                release(info)
            if not self.sources:
                return
            self.get = bind(xlib, "XGetEventData", I, P, C.POINTER(Cookie))
            self.free = bind(xlib, "XFreeEventData", None, P, C.POINTER(Cookie))
            select = bind(xi, "XISelectEvents", I, P, L, C.POINTER(EventMask), I)
            mask = (C.c_ubyte * 3)()
            for typ in (4, 5, 6, 18, 19, 20):  # button, motion, touch begin/update/end
                mask[typ >> 3] |= 1 << (typ & 7)
            request = EventMask(1, len(mask), mask)  # XIAllMasterDevices
            if select(display, window, C.byref(request), 1) == 0:
                self.opcode = opcode.value
        except (OSError, AttributeError):
            return

    def unpack(self, event):
        cookie = C.cast(C.byref(event), C.POINTER(Cookie))
        c = cookie.contents
        if not self.opcode or c.extension != self.opcode or c.evtype not in (4, 5, 6, 18, 19, 20):
            return None
        if not self.get(self.display, cookie):
            return None
        try:
            e = C.cast(c.data, C.POINTER(DeviceEvent)).contents
            if e.event != self.window:
                return None
            if e.evtype in (18, 19, 20) and e.sourceid not in self.sources:
                return None
            if e.evtype in (4, 5, 6) and e.sourceid in self.sources and e.flags & (1 << 16):
                return None  # suppress XI2 pointer event synthesized from a touch
            return e.evtype, e.detail, e.event_x, e.event_y, e.time, e.sourceid
        finally:
            self.free(self.display, cookie)


class RawTouchProbe:
    """Read-only diagnostic: count simultaneous contacts, never log positions.

    Does not grab the device, inject events or alter native input settings.
    """
    EVENT = struct.Struct('@llHHi')

    def __init__(self):
        self.devices = {}
        self.peak = 0
        flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
        for path in sorted(Path('/sys/class/input').glob('event*')):
            if not re.fullmatch(r'event[0-9]+',path.name):
                continue
            fd = None
            try:
                mask = (path/'device/capabilities/abs').read_text(encoding='ascii').split()
                if not all(self.has_bit(mask,axis) for axis in (53,54)):
                    continue
                fd = os.open('/dev/input/'+path.name,flags)
                st = os.fstat(fd)
                if not stat.S_ISCHR(st.st_mode) or os.major(st.st_rdev)!=13:
                    continue
                self.devices[fd] = [self.has_bit(mask,47),0,set(),False,0,False]
                fd = None
            except (OSError,ValueError):
                pass
            finally:
                if fd is not None: os.close(fd)

    @staticmethod
    def has_bit(words, flag):
        word,bit=divmod(flag,struct.calcsize('L')*8)
        return len(words)>word and bool(int(words[-word-1],16)&(1<<bit))

    def observe(self,state,events):
        for _,_,typ,code,value in events:
            if typ==0 and code==3:  # SYN_DROPPED: do not infer contacts from partial reports.
                state[2].clear()
                state[3:]=[False,0,True]
                continue
            if state[5]:
                if typ==0 and code==0: state[5]=False
                continue
            if typ==3:
                if state[0]:
                    if code==47: state[1]=value  # ABS_MT_SLOT
                    elif code==57 and value>=0: state[2].add(state[1])
                    elif code==57: state[2].discard(state[1])
                elif code in (53,54) or (code==57 and value>=0):
                    state[3]=True
            elif typ==0 and code==2 and not state[0] and state[3]:
                state[4]+=1
                state[3]=False
            elif typ==0 and code==0:
                current=len(state[2]) if state[0] else state[4]+int(state[3])
                state[3:5]=[False,0]
                if current>self.peak:
                    self.peak=current
                    print(f'HEROES_RAW_TOUCH peak_contacts={current}',flush=True)

    def poll(self):
        for fd,state in list(self.devices.items()):
            try:
                data=os.read(fd,self.EVENT.size*128)
            except BlockingIOError:
                continue
            except OSError:
                data=b''
            if not data or len(data)%self.EVENT.size:
                self.devices.pop(fd,None)
                os.close(fd)
                continue
            self.observe(state,self.EVENT.iter_unpack(data))

    def close(self):
        for fd in self.devices: os.close(fd)
        self.devices.clear()


class HeroPointer:
    RIGHT = (744, 10, 791, 40)
    SLOP = 8
    CONFIRM_RING = 48
    CONFIRM_HIT = 60
    CONFIRM_SLOP = 12
    TAP_TIME = .48
    PAN_HOLD = .24
    PAN_STEP = 16
    PAN_GAIN = 1.5
    PAN_INTERVAL = .10
    CONTROLS = (681,10,735,40)
    MAP_CONTROLS = (
        ("zoom_out", (585,46,632,80), "-"),
        ("zoom_reset", (638,46,735,80), "Reset"),
        ("zoom_in", (741,46,791,80), "+"),
        ("track_hero", (638,86,791,120), "Fixed camera"),
    )

    def __init__(self, move, button, changed, sample_pointer=None, map_action=None):
        self.move, self.button, self.changed = move, button, changed
        self.sample_pointer = sample_pointer
        self.map_action=map_action
        self.on_map=self.controls=self.panning=self.map_zoom_ready=False
        self.zoom_level=0
        self.start_stamp=None
        self.pan_finger=None
        self.battle, self.right = False, False
        self.pos = (W/2, H/2)
        self.pointer = None
        self.path = None
        self.aim_last = self.aim_anchor = self.origin = None
        self.moved = False
        self.started = 0.
        self.aim_feedback = 0.
        self.adjusted = False
        self.confirm_at = None
        self.confirm_target = None
        self.confirm_left = 0
        self.suppressed_buttons = set()
        self.forwarded_buttons = set()
        self.contacts = set()
        self.primary = None
        self.multi = False

    def move_game(self, x, y):
        self.pos = max(0., min(W-1., x)), max(0., min(H-1., y))
        self.emit()

    def emit(self):
        point = tuple(round(v) for v in self.pos)
        if point != self.pointer:
            self.pointer = point
            self.move(*point)

    def start_aim(self):
        self.clear_aim()
        actual = self.sample_pointer() if self.sample_pointer is not None else None
        if actual and 0 <= actual[0] < W and 0 <= actual[1] < H:
            # Some single-touch drivers briefly report the screen origin.
            # Do not let that replace a known aiming point.
            if actual != (0,0) or self.pointer == (0,0):
                self.pointer = actual
                self.pos = actual
        self.emit()
        self.aim_anchor = self.pos
        self.aim_last = self.origin
        self.aim_feedback = 0.

    def adjust(self, point, now):
        if self.aim_anchor is None or self.origin is None or point is None:
            return
        self.aim_last = point
        # Absolute offset from the same start for the full single gesture.
        dx = point[0]-self.origin[0]
        dy = point[1]-self.origin[1]
        previous = self.pointer
        self.move_game(self.aim_anchor[0]+dx,self.aim_anchor[1]+dy)
        self.adjusted = True
        if self.pointer != previous and now >= self.aim_feedback:
            self.aim_feedback = now+.16
            self.changed(now)

    def clear_aim(self):
        self.adjusted=False
        self.confirm_at=None
        self.confirm_target=None
        self.confirm_left=0

    def close_popup(self, now):
        if self.right:
            self.button(3, False)
            self.right = False
            self.changed(now)

    def scene(self, battle, now, phase=None):
        on_map=phase=="map" and not battle
        if self.battle!=battle or self.on_map!=on_map:
            self.close_popup(now)
            self.cancel()
            self.clear_aim()
            self.controls=False
        self.battle,self.on_map=battle,on_map
        if phase=="menu":
            self.map_zoom_ready=False
        if on_map and not self.map_zoom_ready:
            self.map_zoom_ready=True
            self.set_zoom("zoom_reset",now)

    def cancel(self):
        if self.panning:
            self.button(2,False)
            self.panning=False
        self.path = None
        self.aim_last = self.aim_anchor = self.origin = None
        self.pan_finger=None
        self.moved = False

    @staticmethod
    def near(p, q, radius):
        return p is not None and q is not None and (p[0]-q[0])**2+(p[1]-q[1])**2 <= radius**2

    def in_confirmation(self, point):
        return self.confirm_left>0 and self.near(point,self.confirm_at,self.CONFIRM_HIT)

    def gesture_slop(self):
        return self.CONFIRM_SLOP if self.path=="game" and self.in_confirmation(self.origin) else self.SLOP

    def widget(self, point):
        if point is None:
            return None
        def inside(rect):
            return rect[0]<=point[0]<=rect[2] and rect[1]<=point[1]<=rect[3]
        if inside(self.RIGHT):
            return "right"
        if self.on_map and inside(self.CONTROLS):
            return "controls"
        if self.on_map and self.controls:
            for name,rect,_ in self.MAP_CONTROLS:
                if inside(rect):
                    return name
        return None

    def label(self):
        # No press animations; redraw the overlay only for panel visibility.
        return (self.on_map, self.on_map and self.controls, self.confirm_at, None)

    def click_left(self, now, point=None):
        if self.right:
            self.close_popup(now)
            return
        if point is None:
            self.emit()
        else:
            self.move_game(*point)
        self.changed(now)
        self.button(1, True)
        self.button(1, False)

    def classify_motion(self, point, now, elapsed, final=False):
        if self.path is None or point is None:
            return
        if not self.moved and not self.near(point,self.origin,self.gesture_slop()):
            self.moved=True
            if self.path=="game":
                if self.battle or (self.on_map and elapsed<self.PAN_HOLD):
                    self.path="aim"
                    self.start_aim()
                elif self.on_map:
                    self.path="pan"
                    self.pan_finger=self.origin
                    self.clear_aim()
        if self.moved and self.path=="aim":
            self.adjust(point,now)
        elif self.path=="pan":
            # Consume complete finger steps, keeping sub-step movement as
            # residual. Quantization is symmetric and resists boundary jitter.
            if not final and now<self.aim_feedback:
                return
            x,y=self.pan_finger
            sx=int((point[0]-x)/self.PAN_STEP)*self.PAN_STEP
            sy=int((point[1]-y)/self.PAN_STEP)*self.PAN_STEP
            if not (sx or sy):
                return
            self.pan_finger=(x+sx,y+sy)
            if not self.panning:
                self.move_game(*self.origin)
                self.button(2,True)
                self.panning=True
            previous=self.pointer
            self.move_game(self.pos[0]+sx*self.PAN_GAIN,self.pos[1]+sy*self.PAN_GAIN)
            if self.pointer!=previous:
                self.aim_feedback=now+self.PAN_INTERVAL
                self.changed(now)

    def set_zoom(self, action, now):
        if not self.on_map or self.map_action is None:
            return
        if action=="zoom_reset":
            self.map_action("reset")
            self.zoom_level=0
        else:
            amount=1 if action=="zoom_in" else -1
            if not -2<=self.zoom_level+amount<=3:
                return
            self.map_action("in" if amount>0 else "out")
            self.zoom_level+=amount
        self.clear_aim()
        self.changed(now)

    def feed(self, typ, detail, point, now, stamp=None):
        elapsed=now-self.started
        if stamp is not None and self.start_stamp is not None:
            delta=(stamp-self.start_stamp)&0xFFFFFFFF
            if delta<60000:
                elapsed=delta/1000.
        if typ == 6:
            self.classify_motion(point,now,elapsed)
            return True
        if detail != 1:
            block=self.path is not None or (self.on_map and detail in (4,5,6,7))
            if typ==4 and block:
                self.suppressed_buttons.add(detail)
                return True
            if typ==5:
                forwarded=detail in self.forwarded_buttons
                self.forwarded_buttons.discard(detail)
                suppressed=detail in self.suppressed_buttons
                self.suppressed_buttons.discard(detail)
                if block or suppressed:
                    # Release a button sent before the gesture without warping.
                    if forwarded:
                        self.button(detail,False)
                    return True
            elif typ==4 and point is not None:
                self.suppressed_buttons.discard(detail)
                self.forwarded_buttons.add(detail)
            return False
        if typ == 4:
            if point is None:
                self.close_popup(now)
                self.cancel()
                return True
            control=None if self.in_confirmation(point) else self.widget(point)
            self.path=control or "game"
            self.origin=point
            self.started,self.start_stamp,self.moved=now,stamp,False
            self.aim_feedback=0.
            if self.path=="right":
                self.emit()
                self.changed(now)
                self.button(3,True)
                self.right=True
            return True
        if typ!=5 or self.path is None:
            return True
        # Apply the final sample as well; the motion event can be coalesced.
        self.classify_motion(point,now,elapsed,final=True)
        path,origin,moved=self.path,self.origin,self.moved
        tap_slop=self.gesture_slop()
        aim_end=point if point is not None else self.aim_last
        was_panning=self.panning
        self.cancel()
        tapped=not moved and elapsed<=self.TAP_TIME and self.near(point,origin,tap_slop)
        if path=="right":
            self.close_popup(now)
        elif path=="pan":
            if was_panning:
                self.changed(now)
        elif path=="aim":
            if moved:
                self.confirm_at=aim_end
                self.confirm_target=self.pointer
                self.confirm_left=2 if self.on_map else 1
                self.changed(now)
        elif path=="controls":
            if tapped and self.widget(point)==path:
                self.controls=not self.controls
                self.changed(now)
        elif path.startswith("zoom_"):
            if tapped and self.widget(point)==path:
                self.set_zoom(path,now)
        elif path=="track_hero":
            if tapped and self.widget(point)==path and self.on_map and self.map_action is not None:
                self.map_action("track_hero")
                self.changed(now)
        elif tapped:
            if self.in_confirmation(origin) or self.in_confirmation(point):
                self.click_left(now,self.confirm_target)
                self.confirm_left-=1
                if self.confirm_left==0:
                    self.clear_aim()
            elif self.widget(point) is None:
                self.click_left(now,point)
                self.clear_aim()
        return True

    def contact(self, typ, ident, point, now, stamp, single):
        if typ == 18:
            if not self.contacts:
                self.primary = ident
                self.multi = False
            self.contacts.add(ident)
            if len(self.contacts) > 1:
                self.multi = True
                self.close_popup(now)
                self.cancel()
            elif not self.multi:
                single(4,1,point,now,stamp)
        elif ident in self.contacts:
            primary = ident == self.primary and not self.multi
            if typ == 19 and primary:
                single(6,1,point,now,stamp)
            if typ == 20:
                if primary:
                    single(5,1,point,now,stamp)
                self.contacts.discard(ident)
                if not self.contacts:
                    self.primary = None
                    self.multi = False
        return True

    def paint(self, frame, font):
        from PIL import ImageDraw
        draw = ImageDraw.Draw(frame)
        l,t,r,b=self.RIGHT
        draw.rectangle(self.RIGHT,fill=255,outline=0,width=2)
        draw.text(((l+r)//2,(t+b)//2),"RMB",font=font,fill=0,anchor="mm")
        if self.on_map:
            buttons=[(self.CONTROLS,"...")]
            if self.controls:
                buttons.extend((rect,label) for _,rect,label in self.MAP_CONTROLS)
            for rect,label in buttons:
                l,t,r,b=rect
                draw.rectangle(rect,fill=255,outline=0,width=2)
                draw.text(((l+r)//2,(t+b)//2),label,font=font,fill=0,anchor="mm")
        if self.confirm_at is not None:
            x,y=self.confirm_at
            r=self.CONFIRM_RING
            draw.ellipse((x-r,y-r,x+r,y+r),outline=0,width=5)
            draw.ellipse((x-r+1,y-r+1,x+r-1,y+r-1),outline=255,width=3)
