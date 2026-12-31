#!/usr/bin/env python3
"""VM tests of the 21-bit glyphs. Usage: glyphs.py [group...]
Kernels: g21off, g21on, g21debug (glyphs alone), or with KSET=c32 those of the combined patch. That one is compared
with the kernel that has only the colours, so the output has 24-bit colours too.
The unpatched kernel with a 256-glyph font is the reference: the same output, with every letter moved to
a glyph number above 4096, must give the same picture. The space stays glyph 32: the kernel clears cells with it."""
import random, struct, sys, time, traceback
from concurrent.futures import ProcessPoolExecutor
import run
from run import CLR, HIDE, check, same, fails
from vm import VM, WORK, KSET, psf512, psfmap, initrd
from model import Term
W,H,OFF,COUNT=16,32,4096,5000
REF,ON,DEBUG=("=fast","fast","debug") if KSET else ("base","g21on","g21debug")

def ascii256():
    """ter-v32b's ASCII, each letter at its own code."""
    _,_,_,d=psf512(); m={}
    for i in range(0,len(psfmap()),4): u,g=struct.unpack_from("<2H",psfmap(),i); m.setdefault(u,g)
    return b"".join(d[m[c]*64:m[c]*64+64] if 32<c<127 else bytes(64) for c in range(256))
CH=range(32,127)
def small(vm,tty,cmd="unimap"):
    vm.cmd("font",tty,W,H,256,data=ascii256()); vm.cmd("unimap",tty,data=b"".join(struct.pack("<2H",c,c) for c in CH))
def big(vm,tty,count=COUNT,off=OFF,extra=()):
    vm.cmd("bigfont",tty,W,H,count,off,data=ascii256()); vm.cmd("unimap21",tty,data=b"".join(struct.pack("<2I",*p) for p in [*((c,off+c if c>32 else 32) for c in CH),*extra]))
def boot(kernel,load,append=""):
    vm=VM(kernel,append)
    for t in (9,1): vm.cmd("vt",t); load(vm,t); vm.write(t,CLR)
    vm.put("/sys/class/graphics/fbcon/cursor_blink",b"0"); return vm

def pair(kernel,seed,secs,bigload=big):
    """Random output, resizing, selection, switching and the cursor, on both kernels."""
    a=boot(REF,small); b=boot(kernel,bigload); rnd=random.Random(seed); n=0; end=time.time()+secs
    def both(*c,**k): return [vm.cmd(*c,**k) for vm in (a,b)]
    cols,rows=a.shot().size; cols//=W; rows//=H
    try:
        while time.time()<end and len(fails)<3:
            s=rnd.randrange(1<<30); rr=random.Random(s); t=Term(cols,rows); both("write",1,data=(CLR+"\x1b[?5l\x1b[r").encode()); t.out=[]
            for _ in range(rr.choice([30,200,500])): t.op(rr)
            data="".join(t.out).encode(); back=rr.random()<.3; tag=f"g21-{kernel}-{s}"
            if back: both("vt",9)
            both("write",1,data=data)
            if back: both("vt",1)
            if not same(tag,b.shot(),a.shot()): continue
            if not check(tag+" vcsu",a.get("/dev/vcsu1")==b.get("/dev/vcsu1")): continue
            x,y=rr.randint(1,cols),rr.randint(1,rows); both("sel",1,x,y,rr.randint(1,cols),rr.randint(1,rows),0)
            if not same(tag+"-sel",b.shot(),a.shot()): continue
            both("write",1,data=b"\x1b[?25h\x1b[%d;%dH"%(y,x))
            if not same(tag+"-cursor",b.shot(),a.shot()): continue
            # a software cursor (toggle and set attribute bits) and the mask of the mouse pointer
            both("write",1,data=b"\x1b[?%d;%d;%dc"%(rr.choice([16,48,80,112])+rr.randint(0,6),rr.randrange(256),rr.randrange(256)))
            if not same(tag+"-softcursor",b.shot(),a.shot()): continue
            if not check(tag+" vcsu-softcursor",a.get("/dev/vcsu1")==b.get("/dev/vcsu1")): continue
            both("write",1,data=b"\x1b[?0c\x1b[?25l\x1b[?%d;0m"%rr.randrange(1,256)); both("sel",1,x,y,x,y,3)
            if not same(tag+"-mask",b.shot(),a.shot()): continue
            both("sel",1,x,y,x,y,4); both("write",1,data=b"\x1b[?0m")
            both("write",1,data=HIDE.encode())
            if n%4==0:
                both("resize",1,rows-rr.randint(1,9),cols-rr.randint(1,20)); both("write",1,data=b"after \x1b[44mresize")
                if not same(tag+"-resize",b.shot(),a.shot()): continue
                both("resize",1,rows,cols); both("vt",9); both("vt",1)
                if not same(tag+"-resize2",b.shot(),a.shot()): continue
            n+=1
    finally: pr=a.close()[0]; check("base kernel log",not pr,pr[:3])
    return b,f"{n} rounds"

def number(im,x,y):
    """The glyph number that a cell of the big font shows."""
    return sum((im.getpixel((x*W+7-i,y*H+4*b+2))[0]>60)<<(8*b+i) for b in range(3) for i in range(8))
def planes(kernel):
    """Characters inside and outside the BMP, and fonts up to 65536 glyphs."""
    vm=VM(kernel); vm.cmd("vt",1); vm.write(1,CLR)
    for count in (513,1000,5000,20000,65536):
        rnd=random.Random(count); us=[*range(0xe0a0,0xe0b4),*range(0x1fb00,0x1fb20),*range(0xf0001,0xf0020),0x10fffd,0x2500,0xffff-2]
        ps=[(u,g) for u,g in zip(us,rnd.sample(range(33,count),len(us)))]; ps[0]=(ps[0][0],count-1)
        err,_=vm.cmd("bigfont",1,W,H,count,count-257,data=b"",ok=False)
        if not check(f"font with {count} glyphs",err==0,f"errno {err}"): continue
        vm.cmd("unimap21",1,data=b"".join(struct.pack("<2I",*p) for p in ps)); vm.write(1,CLR+"\x1b[37m"+"".join(chr(u)+" " for u,_ in ps)); im=vm.shot(); c=im.size[0]//W
        bad=[(hex(u),g,number(im,2*i%c,2*i//c)) for i,(u,g) in enumerate(ps) if number(im,2*i%c,2*i//c)!=g]; check(f"glyphs of {count}",not bad,f"{len(bad)} of {len(ps)}: {bad[:4]}")
        err,d=vm.cmd("getmap21",1,4096,ok=False); got=sorted(struct.unpack_from("<2I",d,i) for i in range(0,len(d),8))
        check(f"map read back, {count}",err==0 and got==sorted(ps),f"errno {err}, {len(got)} pairs")
    return vm,"done"

def misc(kernel):
    """Old fonts after a big one, vcsa written back, a map that points past the font, kernel messages."""
    vm=boot(kernel,big); ref=boot(REF,small); txt=(CLR+"".join(f"\x1b[3{i%8};4{i//8%8}mA#g@" for i in range(400))).encode()
    vm.write(1,txt); ref.write(1,txt); want=ref.shot(); same("misc-first",vm.shot(),want)
    d=vm.get("/dev/vcsa1"); check("vcsa size",len(d)==4+4*64*24,f"{len(d)} bytes")  # 32-bit cells
    vm.put("/dev/vcsa1",d); same("misc-vcsa",vm.shot(),want)
    vm.write(1,CLR+"\x1b[31mz"); vm.put("/dev/vcs1",b"A"); v=struct.unpack_from("<I",vm.get("/dev/vcsa1"),4)[0]; check("vcs write over a high glyph",v&0x1fffff==65 and v>>24 not in (0,7),hex(v))
    small(vm,1); vm.shot(); vm.redraw(); vm.write(1,txt); same("misc-small-again",vm.shot(),want)
    big(vm,1); vm.write(1,txt); same("misc-big-again",vm.shot(),want)
    vm.cmd("unimap21",1,data=struct.pack("<4I",65,COUNT+7,66,0x10ffff)); vm.write(1,CLR+"ABAB"); vm.shot(); vm.redraw(); vm.shot()
    big(vm,1); vm.cmd("flood",0,3000); time.sleep(2); vm.write(1,txt); same("misc-flood",vm.shot(),want)
    for t in (20,21): vm.cmd("vt",t); big(vm,t); vm.write(t,"x"*5000); vm.cmd("vt",1); vm.cmd("dealloc",t,ok=False)
    same("misc-after-dealloc",vm.shot(),want); pr=ref.close()[0]; check("base log",not pr,pr[:3]); return vm,"done"

def blink(kernel):
    """16-bit cells, 512 glyphs: cleared areas have the background of the other cells, also with blink."""
    r=[]
    for k in ("base",kernel):
        vm=VM(k); run.setup(vm,1); vm.write(1,CLR+"\x1b[5;44m\x1b[2J\x1b[3;3Habc\x1b[41m\x1b[5X\x1b[9;1H\x1b[K\x1b[99;1H"+"\n"*9); r.append(vm.shot())
        if k=="base": vm.close()
    same("blink",r[1],r[0]); return vm,"done"
TEXTS={"unicode":"\u2500\u20ac\u0416\u2588\u2592 \x1b(0qxlk\x1b(B","missing glyph":"a\u4e00\u1234b","store":"\x1b[32m\x1b[8]\x1b[0mabc\x1b[37m\x1b[8]","combining":"\u4e2dab\u0301c\u4e2d\u200dx",
 "user map":"\x1b%@\x1b(K\x80\xe4A\x1b(B\x1b%G","direct glyphs":"\uf041\uf115\uf1ff\uf0fe","blink, bold":"\x1b[5;1;44mab\x1b[7mcd\x1b[K"}
def phases(vm):
    """VGA hardware blinks by itself, about twice a second: all pictures it shows."""
    r=set()
    for _ in range(12): r.add(vm.shot().tobytes()); time.sleep(.1)
    return r
def shots(kernel,vga):
    """What the letters-only tests don't reach: other characters, modes of a new tty, the font read back."""
    vm=VM(kernel,vga=vga); o={}; vm.cmd("vt",1); vm.shot(); o["boot text"]=vm.shot().tobytes(); w,h,n,d=psf512(); m=psfmap()
    if vga: w,h,d=8,16,b"".join(d[i*64:i*64+64:4] for i in range(n))   # left halves: enough to tell the glyphs apart
    for size in (256,512):
        if size==512: vm.cmd("font",1,w,h,n,data=d); vm.cmd("unimap",1,data=m)
        for t,s in TEXTS.items(): vm.write(1,CLR); vm.write(1,s.encode("latin1") if t=="user map" else s); o[f"{t}, {size}"]=phases(vm) if vga and "blink" in t else vm.shot().tobytes()
        vm.write(1,CLR+"\x1b[31mred\x1b[44mblue"); t=12+size//512; vm.cmd("vt",t); vm.write(t,CLR+"\x1b[31mred\x1b[44mblue\u2588\u0416")
        if not vga: vm.cmd("resize",t,20,50)
        o[f"new tty, {size}"]=vm.shot().tobytes(); vm.cmd("vt",1); o[f"back, {size}"]=vm.shot().tobytes()
        vm.write(1,"\x1b[2;2H\x1b[?17;30;64c\x1b[?25h"); o[f"software cursor, {size}"]=vm.shot().tobytes(); vm.write(1,"\x1b[?0c"+HIDE)
        m16=struct.pack("<256H",*(0x2500+i%3 if i>127 else i for i in range(256))); vm.cmd("scrnmap",1,data=m16)  # a user map
        vm.write(1,CLR); vm.write(1,b"\x1b%@\x1b(K\x80\x81\x82\xffA\x1b(B\x1b%G"); o[f"screen map, {size}"]=(vm.shot().tobytes(),vm.cmd("getscrnmap",1)==m16)
        vm.cmd("scrnmap",1,data=struct.pack("<256H",*(0xf000+i for i in range(256))))
        o[f"map read, too little room, {size}"]=vm.cmd("getmap",1,10,ok=False)
        o[f"font read, {size}"]=vm.cmd("getfont",1,w,h,ok=False)
    return vm,o
def unicode(kernel,vga=False):
    ref,want=shots("base",vga); ref.close(); vm,got=shots(kernel,vga)
    big="c32" in kernel or kernel in ("g21on","g21debug")  # there, blink and the cursor don't collide with a 9th glyph bit
    for k in want: check(k,got[k]==want[k] or big and k in ("blink, bold, 512","software cursor, 512"),"differs from unpatched")
    return vm,f"{len(want)} comparisons"
def old(vm,tty): small(vm,tty)
GROUPS={"hash-base":(run.hashes,"base"),"hash-off":(run.hashes,"g21off"),"hash-on":(run.hashes,"g21on"),
 "small-on":(pair,ON,3,35,old),"big-on":(pair,ON,4,35),"big-debug0":(pair,DEBUG,5,35),"big-debug1":(pair,DEBUG,6,35),
 "planes-on":(planes,ON),"planes-debug":(planes,DEBUG),"misc-on":(misc,ON),"misc-debug":(misc,DEBUG),"blink":(blink,"=c16-off" if KSET else "g21off"),
 **{f"unicode-{k.strip('=')}":(unicode,k) for k in (("=c16-off","=c16-fast","=c16-debug","=c32-off","=c32-fast","=c32-debug") if KSET else ("g21off","g21on","g21debug"))},
 **({"unicode-vga":(unicode,"=c16-vga",True)} if KSET else {})}
MUTANTS={"mutant1":(pair,"=cm1",3,25),"mutant2":(pair,"=cm2",3,25),"mutant3":(blink,"=cm3"),"mutant4":(pair,"=cm4",3,25)}  # must fail
def one(name):
    fails.clear(); vm=None; t=time.time(); fn,*a={**GROUPS,**MUTANTS}[name]; res=None; pr=[]
    try: vm,res=fn(*a)
    except Exception: fails.append(traceback.format_exc()[-1500:])
    if vm: pr,log=vm.close(); open(f"{WORK}/log-g21-{name}.txt","w").write(log)
    return name,res,list(fails),pr[:6],time.time()-t
if __name__=="__main__":
    initrd(); names=[g for g in {**GROUPS,**(MUTANTS if sys.argv[1:] else {})} if (not sys.argv[1:] and not (KSET and g.startswith("hash"))) or any(g.startswith(n) for n in sys.argv[1:])]; bad=0; res={}
    with ProcessPoolExecutor(6) as ex:
        for name,r,f,pr,dt in ex.map(one,names):
            res[name]=r; bad+=bool(f or pr); print(f"{'FAIL' if f or pr else 'ok  '} {name} ({dt:.0f}s)",r if not isinstance(r,list) else f"{len(r)} hashes",flush=True)
            for l in f[:8]+pr: print("     ",l[:700])
    b=res.get("hash-base")
    for n in ("hash-off","hash-on"):
        if b and res.get(n):
            for k,what in ((0,"pictures"),(1,"vcsa")):
                for h,font in ((0,"256"),(1,"512")):
                    x,y=b[h*48+k:h*48+48:2],res[n][h*48+k:h*48+48:2]; print(f"{n}: {what}, {font}-glyph font: {sum(i!=j for i,j in zip(x,y))} of {len(x)} differ from unpatched")
    sys.exit(bool(bad))
