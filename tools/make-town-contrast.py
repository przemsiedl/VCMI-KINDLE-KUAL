#!/usr/bin/env python3
"""Generate original grayscale art for the VCMI 1.7.5 Town Hall.
No data from the original Heroes III game is used.
"""
import argparse
import json
from pathlib import Path
import struct
import zlib

MOD = 'eink-town-contrast'
WHITE = 244
BLACK = 19


def save_png(path, width, height, pixel):
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            p = pixel(x, y)
            raw.extend((0, 0, 0, 0) if p is None else (p, p, p, 255))

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag+data))

    path.write_bytes(b'\x89PNG\r\n\x1a\n' +
                     chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
                     chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def bar(frame, x, y):
    side = min(x, 151-x)
    edge = min(y, 17-y)
    # Keep the middle band uniformly dark: white localized text is drawn here
    # by the engine (and may extend nearly to the horizontal edges).
    if 4 <= y <= 13:
        return (34, 24, 40, 48)[frame]
    if frame == 0:  # already present: solid panel, continuous thin edge
        return 132 if edge == 0 else 34
    if frame == 1:  # available now: crisp double white rules
        return WHITE if edge in (0, 2) else 24
    if frame == 2:  # unavailable this turn / resources / requirements: diagonal hatching
        return 206 if (x+y) % 9 < 3 else 40
    # Permanently forbidden: distinct checker pattern, not a second shade.
    return WHITE if (x//5 + y//2) % 2 == 0 else (48 if side else BLACK)


def mark(frame, x, y):
    if (x in (0, 15) and y in (0, 15)):
        return None
    if min(x, 15-x, y, 15-y) == 0:
        return WHITE
    if frame == 0:
        ink = (3 <= x <= 6 and abs(y-x-4) <= 1) or (6 <= x <= 12 and abs(y+x-16) <= 1)
    elif frame == 1:
        ink = 3 <= x <= 12 and 7 <= y <= 9
    else:
        ink = (7 <= x <= 8 and (3 <= y <= 8 or 11 <= y <= 12))
    return WHITE if ink else BLACK


def generate(mod):
    sprites = mod / 'Content/Sprites'
    art = mod / 'Content/Data/EinkTownContrast'
    sprites.mkdir(parents=True, exist_ok=True)
    art.mkdir(parents=True, exist_ok=True)

    def json_write(path, data):
        path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')

    json_write(mod / 'mod.json', {
        'name': 'E Ink: Town Hall Contrast', 'author': 'Kindle E Ink',
        'description': 'High-contrast patterned status bars in Town Hall; no reliance on red or green.',
        'version': '1.0.0', 'modType': 'Graphical',
        'compatibility': {'min': '1.7.5', 'max': '1.7.5'},
    })
    for name, count, dims, draw in (
        ('TPTHBAR', 4, (152, 18), bar),
        ('TPTHCHK', 3, (16, 16), mark),
    ):
        frames = []
        for i in range(count):
            file = f'{name.lower()}-{i}.png'
            save_png(art / file, *dims, lambda x, y: draw(i, x, y))
            frames.append({'frame': i, 'file': file})
        json_write(sprites / f'{name}.json', {'basepath': 'EinkTownContrast/', 'images': frames})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mod', nargs='?', type=Path,
                   default=Path(__file__).resolve().parents[1] / 'extension/engine/Mods' / MOD)
    generate(p.parse_args().mod)
