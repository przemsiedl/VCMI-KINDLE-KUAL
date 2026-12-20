#!/usr/bin/env python3
"""Generate static, high-contrast map flags from a local Heroes III archive."""
import json
from pathlib import Path
import struct
import sys
import zipfile
import zlib

HERO_FLAGS={f"AF0{i}.DEF":i for i in range(8)}
BOAT_FLAGS={f"ABF{kind:02d}{suffix}.DEF":i for kind in (1,2,3)
            for i,suffix in enumerate("LGRDBPWK")}
FLAGS=HERO_FLAGS|BOAT_FLAGS
SYMBOLS=("white","vertical","horizontal","dots","diagonal","checks","cross","black")
DARK,LIGHT=250,251


def pattern(owner,x,y,w,h):
    return (
        False,
        x%5 in (1,2),
        y%5 in (1,2),
        x%5 in (1,2) and y%4 in (1,2),
        (x-y)%6 in (1,2),
        bool((x//3+y//3)%2),
        abs(x*h-y*w)<w or abs((w-1-x)*h-y*w)<w,
        True,
    )[owner]


def frame_pixels(frame,fmt,w,h):
    packed=frame[32:]
    if fmt==0:
        if len(packed)<w*h:
            raise ValueError("short raw DEF frame")
        return [list(packed[y*w:(y+1)*w]) for y in range(h)]
    if fmt not in (1,2,3) or (fmt==3 and w%32):
        raise ValueError(f"unsupported DEF encoding {fmt} ({w}px)")
    rows=[]
    at=struct.unpack_from("<H",packed)[0] if fmt==2 else 0
    for y in range(h):
        if fmt==1:
            at=struct.unpack_from("<I",packed,y*4)[0]
        elif fmt==3:
            at=struct.unpack_from("<H",packed,y*2*(w//32))[0]
        row=[]
        while len(row)<w:
            segment=packed[at]
            at+=1
            if fmt==1:
                code,count=segment,packed[at]+1
                at+=1
                raw=code==255
            else:
                code,count=segment>>5,(segment&31)+1
                raw=code==7
            if raw:
                row.extend(packed[at:at+count])
                at+=count
            else:
                row.extend([code]*count)
        if len(row)!=w:
            raise ValueError("invalid DEF row length")
        rows.append(row)
    return rows


def groups(sprite):
    pos=784
    for _ in range(struct.unpack_from("<I",sprite,12)[0]):
        group,count=struct.unpack_from("<II",sprite,pos)
        reserved=sprite[pos+8:pos+16]
        index=pos+16+13*count
        if not count:
            raise ValueError("empty flag group")
        offset=struct.unpack_from("<I",sprite,index)[0]
        pos=index+4*count
        yield group,reserved,offset


def paint_flag(sprite,owner):
    result=bytearray(sprite[:784])
    result[16+3*DARK:19+3*DARK]=bytes((16,16,16))
    result[16+3*LIGHT:19+3*LIGHT]=bytes((245,245,245))
    frames=[]
    for group,reserved,offset in groups(sprite):
        _,fmt,fw,fh,w,h,left,top=struct.unpack_from("<6I2i",sprite,offset)
        if not (0<w<=fw<=256 and 0<h<=fh<=256 and 0<=left<=fw-w and 0<=top<=fh-h):
            raise ValueError("invalid flag dimensions")
        rows=frame_pixels(sprite[offset:],fmt,w,h)
        # Preserve the source mask, margins, and directional groups. Indices
        # 0..7 carry transparency/shadow in the original DEF.
        mask={(x,y) for y,row in enumerate(rows) for x,tone in enumerate(row) if tone>=8}
        if not mask:
            raise ValueError("flag without visible pixels")
        xmin=min(x for x,y in mask); ymin=min(y for x,y in mask)
        ow=max(x for x,y in mask)-xmin+1; oh=max(y for x,y in mask)-ymin+1
        for x,y in mask:
            outline=not all((x+dx,y+dy) in mask for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)))
            ink=(owner!=7) if outline else pattern(owner,x-xmin,y-ymin,ow,oh)
            rows[y][x]=DARK if ink else LIGHT
        result.extend(struct.pack("<II",group,1)+reserved+b"flag0000.pcx\0")
        frames.append((len(result),struct.pack("<6I2i",w*h+32,0,fw,fh,w,h,left,top)+
                       b"".join(bytes(row) for row in rows)))
        result.extend(b"\0"*4)
    for offset,frame in frames:
        struct.pack_into("<I",result,offset,len(result))
        result.extend(frame)
    return bytes(result)


def build(root,archive):
    with archive.open("rb") as source:
        header=source.read(92)
        if header[:4]!=b"LOD\0":
            raise ValueError("expected Heroes III LOD")
        count=struct.unpack_from("<I",header,8)[0]
        if not 0<count<100000:
            raise ValueError("invalid LOD catalogue size")
        entries={raw.split(b"\0")[0].decode("ascii","ignore").upper():(offset,size,compressed)
                 for raw,offset,size,_,compressed in struct.iter_unpack("<16sIIII",source.read(count*32))}
        missing=set(FLAGS)-entries.keys()
        if missing:
            raise ValueError("missing flag sprites: "+", ".join(sorted(missing)))
        out=root/"engine/Mods/eink-map-flags"
        out.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(out/"Content.zip","w",zipfile.ZIP_DEFLATED) as content:
            for name,owner in sorted(FLAGS.items()):
                offset,size,compressed=entries[name]
                source.seek(offset)
                payload=source.read(compressed or size)
                original=zlib.decompress(payload) if compressed else payload
                if len(original)!=size:
                    raise ValueError("wrong decompressed size: "+name)
                content.writestr("Sprites/"+name,paint_flag(original,owner))
        info={"name":"E Ink: Static Map Flags","author":"Kindle E Ink",
              "description":"Eight patterns on static adventure hero and ship flags.",
              "version":"1.0.0","modType":"Graphical",
              "compatibility":{"min":"1.7.5","max":"1.7.5"},
              "filesystem":{"":[{"type":"zip","path":"/Content.zip"}]}}
        (out/"mod.json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf-8")
    print(f"Generated {len(FLAGS)} static map flags")


if __name__=="__main__":
    build(Path(sys.argv[1]),Path(sys.argv[2]))
