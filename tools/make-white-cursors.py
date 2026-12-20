from pathlib import Path
import re, json, struct, zlib
import sys
def build(root, data):
    conf=root/'engine/config/cursors.json'
    with data.open('rb') as f:
        head=f.read(92)
        count=struct.unpack_from('<I',head,8)[0]
        table=list(struct.iter_unpack('<16sIIII',f.read(count*32)))
        defs={}
        for name,offset,size,kind,compressed in table:
            n=name.rstrip(b'\0').upper().decode('ascii','ignore')
            if n not in ('CRADVNTR.DEF','CRCOMBAT.DEF'): continue
            f.seek(offset)
            b=f.read(compressed or size)
            defs[n[:-4]]=zlib.decompress(b) if compressed else b
    assert len(defs)==2
    cur=json.loads(re.sub(r'(?m)^\s*//.*$','',conf.read_text()))
    wanted=[k for k in cur if k in ('mapPointer','combatPointer','combatShoot','combatShootPenalty','combatShootCatapult') or k.startswith('combatHit') or re.fullmatch(r'mapTurn[1-4]Attack',k)]
    assert len(wanted)==17
    out=root/'engine/Mods/eink-white-cursors'
    assets=out/'Content/Data/EinkWhite'
    assets.mkdir(parents=True,exist_ok=True)
    (out/'Content/config').mkdir(parents=True,exist_ok=True)
    overrides={}
    def get_frame(b,i):
        group,n=struct.unpack_from('<II',b,784)
        assert group==0 and i<n
        off=struct.unpack_from('<I',b,800+n*13+4*i)[0]
        _,fmt,fw,fh,w,h,left,top=struct.unpack_from('<6I2i',b,off)
        assert fmt==1 and 0<=left<=fw-w and 0<=top<=fh-h and 1<=fw<=64 and 1<=fh<=64
        pixels=[[0]*fw for _ in range(fh)]
        for y in range(h):
            row=[]
            at=off+32+struct.unpack_from('<I',b,off+32+4*y)[0]
            while len(row)<w:
                segment,length=b[at],b[at+1]+1
                at+=2
                if segment==255:
                    row+=b[at:at+length];at+=length
                else:
                    row+=[segment]*length
            assert len(row)==w
            pixels[top+y][left:left+w]=row
        palette=[tuple(b[16+3*j:19+3*j]) for j in range(256)]
        return fw,fh,pixels,palette
    def png(w,h,rows):
        def chunk(t,v):
            return struct.pack('>I',len(v))+t+v+struct.pack('>I',zlib.crc32(t+v))
        return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(b'\0'+bytes(r) for r in rows)))+chunk(b'IEND',b'')
    for k in wanted:
        c=cur[k]
        fw,fh,pixels,pal=get_frame(defs[c['animation']],c['frame'])
        # Keep the original shaft, direction, canvas and hotspot; a one-pixel
        # outline marks the silhouette, while genuinely dark source features remain.
        solid={(x,y) for y,row in enumerate(pixels) for x,v in enumerate(row) if v>=8}
        assert len(solid)>3
        shadow={(x+dx,y+dy) for x,y in solid for dx,dy in ((-1,0),(1,0),(0,-1),(0,1))}-solid
        rows=[]
        whites=0
        for y,row in enumerate(pixels):
            rgba=[]
            for x,i in enumerate(row):
                if (x,y) in solid:
                    rgb=pal[i]
                    tone=0 if max(rgb)<45 else 255
                    whites+=(tone==255)
                    rgba += [tone,tone,tone,255]
                elif (x,y) in shadow:
                    rgba += [0,0,0,255]
                else:
                    rgba += [0,0,0,0]
            rows.append(rgba)
        assert whites>4,(k,whites)
        assert 0<=c['pivotX']<fw and 0<=c['pivotY']<fh
        (assets/(k+'.png')).write_bytes(png(fw,fh,rows))
        overrides[k]={'image':'EinkWhite/'+k+'.png','pivotX':c['pivotX'],'pivotY':c['pivotY']}
    (out/'Content/config/cursors.json').write_text(json.dumps(overrides,indent=2)+'\n')
    (out/'mod.json').write_text(json.dumps({'name':'E Ink: White Cursors','author':'Kindle E Ink','description':'Original cursor silhouettes with white fill and black contour for grayscale displays.','version':'1.0.0','modType':'Graphical','compatibility':{'min':'1.7.5','max':'1.7.5'}},indent=2)+'\n')
    print('VCMI_WHITE_CURSORS_OK',len(overrides),'original hotspots')


if __name__ == '__main__':
    build(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
