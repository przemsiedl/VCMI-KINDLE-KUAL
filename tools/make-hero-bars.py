#!/usr/bin/env python3
"""Generate original high-contrast HUD artwork for VCMI 1.7.5."""
import argparse
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('grayscale', Path(__file__).with_name('make-town-contrast.py'))
grayscale = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grayscale)


def bar(frame, x, y):
    if x in (0, 5) or y in (0, 29):
        return 12
    filled = (min(frame, 21)*28 + 10)//21
    if y < 29-filled:
        return 64
    # The original has overflow ticks after reaching full.
    ticks = (22, 18, 12)[:max(0, frame-22)]
    if y in ticks and 1 <= x <= 4:
        return 38
    if frame == 22 and y == 1:
        return 133
    return 251


def generate(mod):
    sprites = mod / 'Content/Sprites'
    art = mod / 'Content/Data/EinkHeroBars'
    sprites.mkdir(parents=True, exist_ok=True)
    art.mkdir(parents=True, exist_ok=True)

    def json_write(path, data):
        path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')

    json_write(mod / 'mod.json', {
        'name': 'E Ink: Bright Hero Bars', 'author': 'Kindle E Ink',
        'description': 'Bright mana and movement fill with a dark outline and unfilled area.',
        'version': '1.0.0', 'modType': 'Graphical',
        'compatibility': {'min': '1.7.5', 'max': '1.7.5'},
    })
    for name in ('IMANA', 'IMOBIL'):
        frames = []
        for i in range(26):
            fn = f'hero-bar-{i:02}.png'
            if name == 'IMANA':
                grayscale.save_png(art / fn, 6, 30, lambda x, y: bar(i, x, y))
            frames.append({'frame':i, 'file':fn})
        json_write(sprites / f'{name}.json', {'basepath':'EinkHeroBars/', 'images':frames})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mod', nargs='?', type=Path,
                   default=Path(__file__).resolve().parents[1] / 'extension/engine/Mods/eink-hero-bars')
    generate(p.parse_args().mod)
