#!/usr/bin/env python3
"""Install local game files and regenerate e-ink mods without redistributing art."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

ROOT = Path(__file__).resolve().parent
REQUIRED = ('H3bitmap.lod', 'H3sprite.lod')


def case_path(parent, name, optional=False):
    found = [p for p in parent.iterdir() if p.name.casefold() == name.casefold()]
    if not found and optional:
        return None
    if len(found) != 1:
        raise ValueError(f'Expected exactly one {name} in {parent}')
    return found[0]


def directory_at(data, name):
    path = data / name
    # Guard the two directories that intentionally contain user-supplied data.
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f'Not a regular directory: {path}')
    path.mkdir(exist_ok=True, parents=True)
    return path


def archives(source, extension, stage, no_assets):
    dest = directory_at(extension, 'profile/data/vcmi')
    data = case_path(source, 'Data')
    originals = {name: case_path(data, name) for name in REQUIRED}
    if no_assets and any(p.parent.resolve() != (dest / 'Data').resolve() for p in originals.values()):
        raise ValueError('--mods-only requires the existing VCMI data directory as source')
    recipes = json.loads((ROOT / 'animation-frames.json').read_text(encoding='utf-8'))
    with originals['H3sprite.lod'].open('rb') as lod:
        header = lod.read(92)
        if len(header) < 92 or header[:4] != b'LOD\0':
            raise ValueError('H3sprite.lod is not a supported Heroes III LOD file')
        count = struct.unpack_from('<I', header, 8)[0]
        if not 0 < count <= 100000:
            raise ValueError('Invalid LOD entry count')
        index = {name.split(b'\0')[0].decode('ascii','ignore').upper(): (pos, size, compressed)
                 for name, pos, size, _, compressed in struct.iter_unpack('<16sIIII', lod.read(count * 32))}
        missing = {name for recipe in recipes.values() for name in recipe if name not in index}
        if missing:
            raise ValueError(f'{len(missing)} required sprites missing; use the original Complete/Shadow of Death game data (not HD Edition)')
        for archive, recipe in recipes.items():
            with zipfile.ZipFile(stage / archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=2) as out:
                for name, groups in recipe.items():
                    pos, size, compressed = index[name]
                    lod.seek(pos)
                    block = lod.read(compressed or size)
                    sprite = zlib.decompress(block) if compressed else block
                    out.writestr('Sprites/' + name, render(sprite, groups))
    # Generate the cursor replacement in a temporary directory, too.
    conf = stage / 'engine/config'
    conf.mkdir(parents=True)
    shutil.copyfile(extension / 'engine/config/cursors.json', conf / 'cursors.json')
    subprocess.run([sys.executable, str(ROOT / 'make-white-cursors.py'), str(stage),
                    str(originals['H3sprite.lod'])], check=True)
    subprocess.run([sys.executable, str(ROOT / 'make-map-flags.py'), str(stage),
                    str(originals['H3sprite.lod'])], check=True)

    if not no_assets:
        selected = [(directory, case_path(source, directory, optional=directory != 'Data'))
                    for directory in ('Data', 'Maps', 'Mp3')]
        for directory, src in selected:
            if src is None:
                continue
            dst = directory_at(dest, directory)
            if src.resolve() != dst.resolve():
                for p in src.iterdir():
                    if p.is_file() and not p.is_symlink():
                        name = next((x for x in REQUIRED if x.casefold() == p.name.casefold()), p.name)
                        target = dst / name
                        if target.is_symlink():
                            raise ValueError(f'Refusing to overwrite symlink: {target}')
                        shutil.copyfile(p, target)
    setup = directory_at(extension, 'setup/eink')
    for archive in recipes:
        shutil.copyfile(stage / archive, setup / archive)
    for rel in ('engine/Mods/eink-white-cursors', 'engine/Mods/eink-map-flags'):
        shutil.copytree(stage / rel, directory_at(extension, rel), dirs_exist_ok=True)
    print(f'E Ink mods ready in {extension}')


def render(sprite, groups):
    # Preserve the palette/dimensions; change only group membership and frame offsets.
    parsed = {}
    pos = 784
    for _ in range(struct.unpack_from('<I', sprite, 12)[0]):
        kind, count = struct.unpack_from('<II', sprite, pos)
        reserved = sprite[pos + 8:pos + 16]
        pos += 16 + 13*count
        offsets = struct.unpack_from(f'<{count}I', sprite, pos)
        pos += count * 4
        parsed[kind] = (reserved, offsets)
    source_offsets = sorted({o for _, offsets in parsed.values() for o in offsets} | {len(sprite)})
    frames = {a: sprite[a:b] for a, b in zip(source_offsets, source_offsets[1:])}
    if not frames or min(frames) < pos or max(source_offsets) != len(sprite):
        raise ValueError('Invalid DEF frame offsets')
    out = bytearray(sprite[:784])
    struct.pack_into('<I', out, 12, len(groups))
    pending = []
    for kind, sequence in groups:
        out.extend(struct.pack('<II', kind, len(sequence)) + parsed[kind][0])
        for number in range(len(sequence)):
            out.extend(f'{number:08x}.pcx'.encode() + b'\0')
        for src_group, src_frame in sequence:
            pending.append((len(out), parsed[src_group][1][src_frame]))
            out.extend(b'\0' * 4)
    placed = {}
    for location, source in pending:
        if source not in placed:
            placed[source] = len(out)
            out.extend(frames[source])
        struct.pack_into('<I', out, location, placed[source])
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path, help='Directory containing Data, Maps and Mp3')
    p.add_argument('--extension', type=Path, default=ROOT.parent / 'extension')
    p.add_argument('--mods-only', action='store_true', help='Regenerate mods from an already installed game')
    args = p.parse_args()
    try:
        if not (args.extension / 'bin/launch-vcmi.sh').is_file():
            raise ValueError(f'Not a Kindle VCMI extension: {args.extension}')
        with tempfile.TemporaryDirectory(prefix='vcmi-eink-') as tmp:
            archives(args.source.resolve(), args.extension.resolve(), Path(tmp), args.mods_only)
    except (OSError, ValueError, KeyError, IndexError, struct.error, zlib.error, subprocess.CalledProcessError) as err:
        p.exit(1, f'Could not prepare game data: {err}\n')
