"""Opt-in pointer-only diagnostics for a single Heroes session."""
import json
import os
import time


class InputTrace:
    MAX_SECONDS = 900
    MAX_RECORDS = 12000
    MAX_BYTES = 4 * 1024 * 1024

    def __init__(self, path):
        self.file = None
        self.start = time.monotonic()
        self.count = self.size = self.gesture = 0
        self.active = None
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            self.file = os.fdopen(fd, "wb")
            self.write("start", version=1, game_size=(800, 600), max_seconds=self.MAX_SECONDS)
        except OSError as exc:
            print(f"HEROES_INPUT_TRACE_UNAVAILABLE {exc}", flush=True)

    def write(self, event, flush=False, **fields):
        if self.file is None:
            return
        elapsed = time.monotonic() - self.start
        row = (json.dumps(dict(event=event, ms=round(elapsed*1000), gesture=self.active, **fields),
                          separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")
        if elapsed >= self.MAX_SECONDS or self.count >= self.MAX_RECORDS or self.size + len(row) > self.MAX_BYTES:
            self.close()
            return
        try:
            self.file.write(row)
            self.count += 1
            self.size += len(row)
            if flush:
                self.file.flush()
        except OSError:
            self.close()

    def before(self, kind, detail):
        if kind == 4 and detail == 1:
            self.gesture += 1
            self.active = self.gesture

    @staticmethod
    def state(pad):
        return dict(path=pad.path, position=pad.pos, pointer=pad.pointer, origin=pad.origin,
                    anchor=pad.aim_anchor, last=pad.aim_last, moved=pad.moved,
                    adjusted=pad.adjusted, right=pad.right, started=pad.started)

    def pointer(self, kind, detail, point, now, stamp, raw, phase, before, after, actual):
        released = kind == 5 and detail == 1
        gesture_type = None
        if released and before["path"]:
            if before["path"] == "right":
                gesture_type = "right_hold"
            elif before["moved"]:
                gesture_type = "drag"
            elif now-before["started"] <= .48 and point is not None and before["origin"] is not None:
                dx = point[0]-before["origin"][0]
                dy = point[1]-before["origin"][1]
                gesture_type = "tap" if dx*dx+dy*dy <= 64 else "release_without_tap"
            else:
                gesture_type = "release_without_tap"
        self.write("pointer", flush=kind in (4,5), phase=phase, type={4:"down",5:"up",6:"move"}[kind],
                   detail=detail if kind != 6 else None, stamp=stamp, raw=raw, point=point,
                   before=before, after=after, actual=actual, recognition=gesture_type)
        if released:
            self.active = None

    def close(self):
        f, self.file = self.file, None
        if f is not None:
            try:
                f.close()
            except OSError:
                pass
