#!/usr/bin/env python3
"""VM tests of what the other suites leave out: 32-bit programs, mouse copying, boot logo, monochrome framebuffer.
Usage: gaps.py [group...]. Kernels: build-vm.sh gap-base, gap-tc (colour patch), gap-c16 and gap-c32 (combined patch)."""
import os, random, struct, subprocess, sys, time, traceback
from concurrent.futures import ProcessPoolExecutor
from PIL import Image
import run
from run import CLR, check, same, fails
from vm import VM, WORK, psf512, psfmap, initrd
from model import Term
from glyphs import small, big, CH, OFF, COUNT, W, H
HERE=os.path.dirname(os.path.abspath(__file__))
GIO,PIO,GIO21,PIO21=0x4B66,0x4B67,0x4B6E,0x4B6F

def helper(bits):
    out=f"{WORK}/ioctls{bits}"; src=HERE+"/ioctls.c"
    if not os.path.exists(out) or os.path.getmtime(out)<os.path.getmtime(src):
        subprocess.run(["gcc",f"-m{bits}","-O2","-Wall","-static","-nostdlib","-ffreestanding","-fno-pie","-no-pie","-fno-stack-protector","-fcf-protection=none","-mno-sse","-o",out,src],check=True)
    return open(out,"rb").read()
def boot(k,append=""):
    vm=VM("=gap-"+k,append)
    for b in (32,64): vm.put(f"/h{b}",helper(b))
    vm.cmd("vt",1); return vm
def call(vm,bits,*a,tty=1): return vm.cmd("exec",tty,0,data=b"".join(str(x).encode()+b"\0" for x in (f"/h{bits}",*a)),ok=False)[1]
def pairs(ps,wide): return b"".join(struct.pack("<2I" if wide else "<2H",*p) for p in ps)

def compat(k):
    """Every ioctl that has its own 32-bit code, good and bad calls: the answer must be the one a 64-bit program gets."""
    vm=boot(k); w,h,n,font=psf512(); m=psfmap(); res={}
    bp=[(c,c) for c in CH]+[(0xe0a0+i,200+i) for i in range(40)]; wp=bp+[(0xf0001+i,300+i) for i in range(100)]
    for b in (64,32):
        r=res[b]=[]; c=lambda *a: r.append((a,call(vm,b,*a)))
        vm.put("/in",font); c("f",0,w,h,n,len(font),0); c("f",1,32,32,512,0,len(font)); c("f",1,32,32,10,0,0); c("f",1,32,32,512,0,0,1); c("f",0,w,99,n,len(font),0); c("f",0,w,h,0,0,0)
        vm.put("/in",m); c("c"); c("m",PIO,len(m)//4,len(m),0); c("m",GIO,4000,0,16000); c("m",GIO,5,0,40); c("m",GIO,0,0,16); c("m",GIO,4000,0,0,1); c("m",PIO,10,0,0,1)
        if k=="c32":
            big(vm,1); vm.put("/in",pairs(wp,1)); c("c"); c("m",PIO21,len(wp),len(wp)*8,0)
            c("m",GIO21,4000,0,32000); c("m",GIO21,7,0,80); c("m",GIO21,0,0,16); c("m",GIO21,4000,0,0,1); c("m",PIO21,10,0,0,1); c("m",PIO21,1<<31,0,0); c("m",PIO21,(1<<29)+1,0,0); c("m",GIO21,(1<<32)-1,0,0)
            c("m",GIO,4000,0,16000) # the old call, with characters it can't express
        else: c("m",GIO21,10,0,0)
    for x,y in zip(res[64],res[32]): check(f"32-bit call {x[0]}",x[1]==y[1] and x[1],f"{y[1]} instead of {x[1]}")
    # not only equal, but right
    if k=="c32": check("old call, characters above 0xffff",res[32][-1][1].startswith(b"22 "),res[32][-1]); res[32].pop()  # EINVAL on purpose
    d=dict(res[32]); ok=lambda a,ct=None: check(f"call {a} works",d[a].split()[0]==b"0" and (ct is None or int(d[a].split()[1])==ct),d[a])
    ok(("f",0,w,h,n,len(font),0)); ok(("m",PIO,len(m)//4,len(m),0)); ok(("m",GIO,4000,0,16000))
    if k=="c32": ok(("m",PIO21,len(wp),len(wp)*8,0)); ok(("m",GIO21,4000,0,32000),len(wp))
    return vm,f"{len(res[32])} calls"

ICONS="\ue0a0\ue0b2 \U000f0001\U000f0020x\U0001fb00 \u2500\u2502\u253c \u00e9\u00fc\u00df \u0416\u03a9"
def paste(k):
    """Select with the mouse, paste, and read what arrives. With and without the kernel's own record of the characters (vcsu)."""
    vm=boot(k); ref=boot("base"); n=0
    def sel(v,*a): v.cmd("sel",1,*a); return call(v,32 if n%2 else 64,"p")
    w,h,c,font=psf512()
    for v in (vm,ref):
        v.cmd("font",1,w,h,c,data=font); v.cmd("unimap",1,data=psfmap())
    cols=vm.shot().size[0]//w; lines=["plain text, two  spaces","box \u2500\u2502\u253c\u2588 \u00e9\u00fc\u00df end","path/to-file.txt:12 \u0416\u03a9","x"*(cols+5)+" wrapped","\u4e2d\u6587 wide e\u0301 combining"]
    for uni in (0,1):
        for v in (vm,ref):
            v.write(1,CLR+"\r\n".join(lines))
            if uni: v.get("/dev/vcsu1"); v.write(1,CLR+"\r\n".join(lines))
        for a in [(1,y,1,y,2) for y in range(1,8)]+[(x,y,x,y,1) for y in (1,2,3,6) for x in (2,7,14,22)]+[(1,1,cols,7,0),(5,2,9,3,0),(cols-3,4,4,5,0)]:
            n+=1; x,y=sel(vm,*a),sel(ref,*a); check(f"paste {a} vcsu={uni}",x==y and (x or a[4]==1),f"{x[:60]} instead of {y[:60]}")
        got=sel(vm,1,2,1,2,2).decode(errors="replace").strip("\r"); check(f"paste line vcsu={uni}",got==lines[1],repr(got))
    if k=="c32":
        us=[c for c in dict.fromkeys(ICONS) if ord(c)>126]; big(vm,1,extra=[(ord(c),700+i*37) for i,c in enumerate(us)])
        for uni in (0,1):
            vm.cmd("vt",9); vm.cmd("vt",1); vm.write(1,CLR+ICONS+"\r\nsecond")
            if uni: vm.get("/dev/vcsu1"); vm.write(1,CLR+ICONS+"\r\nsecond")
            for a,want in (((1,1,1,1,2),ICONS),((1,1,2,1,0),ICONS[:2]),((4,1,5,1,0),ICONS[3:5]),((9,1,11,1,0),ICONS[8:11])):
                n+=1; got=sel(vm,*a).decode(errors="replace").strip("\r"); check(f"big font, paste {a} vcsu={uni}",got==want,f"{got!a} instead of {want!a}")
    pr=ref.close()[0]; check("base log",not pr,pr[:3]); return vm,f"{n} selections"

def logo(k):
    """The boot logo stays as it is without the patch, also with scrolling, switching, resizing and another font, and colours are right after it."""
    vm=boot(k,"loglevel=5"); ref=boot("base","loglevel=5"); vs=(vm,ref); n=0  # 4 and less hides the logo
    def step(name,f):
        nonlocal n
        for v in vs: f(v)
        n+=1; return same(f"logo-{k}-{name}",vm.shot(),ref.shot())
    w=lambda s: lambda v: v.write(1,s)
    step("boot",w("\x1b[?25l\x1b[6;1H\x1b[0m\x1b[J\x1b[32mtext under the logo"))
    top=ref.shot().crop((0,0,160,80)).getcolors(1<<16) or []; check("there is a logo",len(top)>20,f"{len(top)} colours")
    step("text",w("\x1b[8;1H"+"".join(f"\x1b[3{i%8}mline {i}\r\n" for i in range(8))))
    step("scroll",w("\x1b[99;1H"+"".join(f"scrolled {i}\r\n" for i in range(5))))
    step("switch",lambda v:(v.cmd("vt",9),v.write(9,CLR+"other"),v.cmd("vt",1)))
    step("insert",w("\x1b[7;1H\x1b[3Lnew\x1b[2M"))
    step("much",w("\x1b[99;1H"+"".join(f"more {i}\r\n" for i in range(60))))
    step("font",lambda v:((big if k=="c32" and v is vm else small)(v,1),v.write(1,CLR+"after the font")))  # glyph numbers differ, so new text
    step("resize",lambda v:(v.cmd("resize",1,20,50),v.write(1,"\r\nresized")))
    vm.write(1,CLR+"\x1b[48;2;12;34;56m    \x1b[48;2;250;128;3m    \x1b[0m"); im=vm.shot(); got=im.getpixel((20,10)),im.getpixel((W*4+20,10)); check("24-bit colours after the logo",got==((12,34,56),(250,128,3)),got)
    pr=ref.close()[0]; check("base log",not pr,pr[:3]); return vm,f"{n} steps"

def mono(k,bpp,seed,secs=25):
    """Random output on the virtual framebuffer with 1 (or 8) bits per pixel, the same picture and cells as without the patch."""
    vm=boot(k,"video=vfb:"); ref=boot("base","video=vfb:"); vs=(vm,ref); rnd=random.Random(seed); n=0
    name=vm.get("/sys/class/graphics/fb0/name").strip(); check("console is on vfb",name==b"Virtual FB",name)
    def still(v):
        size=640*480*bpp//8; a=call(v,64,"h",size)
        for _ in range(50):
            time.sleep(.02); b=call(v,64,"h",size)
            if a==b: break
            a=b
        check("whole framebuffer read",b.split()[0]==str(size).encode(),b); return b
    def grab(v):
        size=640*480*bpp//8; a=v.get("/dev/fb0")[:size]; return Image.frombytes("1",(640,480),a,"raw","1;R").convert("RGB") if bpp==1 else Image.frombytes("L",(640,480),a).convert("RGB")
    def cmp(tag):
        return (still(vm)==still(ref) or same(f"mono{bpp}-{k}-{tag}",grab(vm),grab(ref)) and check(tag,False,"hashes differ")) and check(f"{tag} cells",cells(vm)==cells(ref))
    def cells(v):
        d=v.get("/dev/vcsa1"); c=k=="c32" and v is vm  # glyph moved up by OFF there, except the space
        if not c: return d[4:]
        return b"".join(struct.pack("<2B",(g&0x1fffff)-(OFF if g&0x1fffff!=32 else 0)&255,g>>24) for g in struct.unpack(f"<{(len(d)-4)//4}I",d[4:]))
    for v in vs:
        v.put("/sys/class/graphics/fbcon/cursor_blink",b"0")
        for t in (9,1): v.cmd("vt",t); (big if k=="c32" and v is vm else small)(v,t); v.write(t,CLR+"\x1b[1;31mbefore\x1b[0m \x1b[7mthe mode\x1b[0m \x1b[4mchange")
    if bpp==1:
        for v in vs: r=call(v,64,"b",1); check("mode set",r.split()==[b"0",b"640",b"480",b"1"],r)
        cmp("modechange")
    for v in vs: v.write(1,CLR+"\x1b[1mbold\x1b[0m \x1b[4munderline\x1b[0m \x1b[7mreverse\x1b[0m \x1b[3mitalic\x1b[0m \x1b[5mblink\x1b[0m \x1b[38;2;9;200;9mrgb\x1b[0m \x1b[93mbright\x1b[39m after")
    cmp("attributes"); px=grab(ref).getcolors(); check("picture isn't empty",len(px)>1 and min(c for c,_ in px)>200,px)
    cols,rows=640//W,480//H; end=time.time()+secs
    while time.time()<end and len(fails)<3:
        s=rnd.randrange(1<<30); rr=random.Random(s); t=Term(cols,rows); t.out=[]
        for _ in range(rr.choice([30,150])): t.op(rr)
        for v in vs: v.write(1,CLR+"\x1b[?5l\x1b[r"); v.write(1,"".join(t.out).encode())
        if not cmp(f"{s}"): continue
        x,y=rr.randint(1,cols),rr.randint(1,rows); a=(x,y,rr.randint(1,cols),rr.randint(1,rows),0); cur=b"\x1b[?25h\x1b[%d;%dH\x1b[?%dc"%(y,x,rr.choice([0,2,6]))
        for v in vs: v.cmd("sel",1,*a); v.write(1,cur)
        if not cmp(f"{s}-sel"): continue
        for v in vs: v.write(1,"\x1b[?0c\x1b[?25l"); v.cmd("vt",9); v.cmd("vt",1)
        if not cmp(f"{s}-switch"): continue
        n+=1
    if bpp==1:
        for v in vs: call(v,64,"b",8); v.write(1,CLR+"\x1b[31mback in colour")
        bpp=8; cmp("back")
    pr=ref.close()[0]; check("base log",not pr,pr[:3]); return vm,f"{n} rounds"

K=("tc","c16","c32")
GROUPS={**{f"compat-{k}":(compat,k) for k in K},**{f"paste-{k}":(paste,k) for k in K},**{f"logo-{k}":(logo,k) for k in K},
 **{f"mono1-{k}":(mono,k,1,7) for k in K},**{f"mono8-{k}":(mono,k,8,8) for k in K}}
def one(name):
    fails.clear(); vm=None; t=time.time(); fn,*a=GROUPS[name]; res=None; pr=[]
    try: vm,res=fn(*a)
    except Exception: fails.append(traceback.format_exc()[-1500:])
    if vm: pr,log=vm.close(); open(f"{WORK}/log-gap-{name}.txt","w").write(log)
    return name,res,list(fails),pr[:6],time.time()-t
if __name__=="__main__":
    import heavy; heavy.lock()
    initrd(); helper(32); helper(64); names=[g for g in GROUPS if not sys.argv[1:] or any(g.startswith(n) for n in sys.argv[1:])]; bad=0
    with ProcessPoolExecutor(5) as ex: # two VMs each
        for name,r,f,pr,dt in ex.map(one,names):
            bad+=bool(f or pr); print(f"{'FAIL' if f or pr else 'ok  '} {name} ({dt:.0f}s)",r,f"{len(f)} failures" if f else "",flush=True)
            for l in f[:5]+pr: print("     ",l[:400])
    sys.exit(bool(bad))
