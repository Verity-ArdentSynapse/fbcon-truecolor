#!/usr/bin/env python3
"""VM tests. Usage: run.py [group...]; groups run in parallel. Screenshots of failures go to work/shots."""
import hashlib, os, random, struct, sys, time, traceback
from concurrent.futures import ProcessPoolExecutor
from PIL import Image, ImageChops
from vm import VM, WORK, CELL, KSET, psf512
from model import Term, Font, pal, vga
SHOTS=os.path.join(WORK,"shots"); os.makedirs(SHOTS,exist_ok=True)
HIDE="\x1b[?25l"; CLR="\x1bc"+HIDE
fails=[]
def check(name,ok,info=""):
    if not ok: fails.append(f"{name} {info}")
    return ok
def same(name,a,b):
    box=ImageChops.difference(a,b).getbbox()
    if box: a.save(f"{SHOTS}/{name}-got.png"); b.save(f"{SHOTS}/{name}-want.png")
    return check(name,box is None,f"differs in {box}")
def calibrate(vm,w,h):
    vm.write(1,CLR+"\x1b[97m"+Font.CHARS+CLR.join(["",""]) if False else CLR+"\x1b[37m"+Font.CHARS); return Font(vm.shot(),w,h)
def setup(vm,big):
    vm.cmd("vt",1); vm.write(1,CLR); w,h=8,16
    if big: w,h,n,d=psf512(); vm.cmd("font",1,w,h,n,data=d); vm.cmd("vt",9); vm.cmd("font",9,w,h,n,data=d); vm.cmd("vt",1)
    f=calibrate(vm,w,h); im=vm.shot(); return f,im.size,im.size[0]//w,im.size[1]//h

def fuzz(kernel,big,seed,secs,append=""):
    vm=VM(kernel,append); f,size,c,r=setup(vm,big); rnd=random.Random(seed); n=0; end=time.time()+secs
    while time.time()<end and len(fails)<3:
        s=rnd.randrange(1<<30); rr=random.Random(s); t=Term(c,r); vm.write(1,CLR+"\x1b[?5l\x1b[r"); t.out=[]
        for rnd2 in range(3):
            t.out=[]
            for _ in range(rr.choice([20,150,500])): t.op(rr)
            data="".join(t.out)
            back=rr.random()<.3                    # write while another tty is on the screen
            if back: vm.cmd("vt",9)
            # different chunk sizes: a run may be split anywhere
            if rr.random()<.3:
                for i in range(0,len(data),97): vm.write(1,data[i:i+97])
            else: vm.write(1,data)
            if back: vm.cmd("vt",1)
            want=f.draw(t,size); tag=f"fuzz-{kernel}-{'512' if big else '256'}-{s}-{rnd2}"
            if not same(tag,vm.shot(),want): break
            vm.redraw()
            if not same(tag+"-redraw",vm.shot(),want): break
            n+=1
    return vm,f"{n} rounds"

def streams():
    rnd=random.Random(5); out=[]
    for i in range(24):
        t=Term(128,48)
        for _ in range(300): t.op(rnd,basic=i%2==0)
        out.append("".join(t.out))
    return out
def cells16(d,big):
    """vcsa with 32-bit cells, as a kernel with 16-bit cells has it."""
    n=(len(d)-4)//4
    if n!=d[0]*d[1]: return d
    return d[:4]+struct.pack(f"<{n}H",*(((c>>24)<<(9 if big else 8)|c&0x1fffff)&0xffff for c in struct.unpack_from(f"<{n}I",d,4)))
def hashes(kernel,append=""):
    """Everything a kernel shows for the same input, with both fonts, and what vcsa reads."""
    vm=VM(kernel,append); out=[]
    for big in (0,1):
        setup(vm,big)
        for s in streams():
            vm.write(1,CLR+"\x1b[r"+s); im=vm.shot(); out.append(hashlib.md5(im.tobytes()).hexdigest()); out.append(hashlib.md5(cells16(vm.get("/dev/vcsa1"),big)).hexdigest())
    return vm,out
def regress_base(): return hashes("base")
def regress_off(): return hashes("off")
def regress_param(): return hashes("fast","fbcon=truecolor:off")

def marks(w,h):
    """Underline and italic on direct colours, also with a font whose width is no multiple of 8."""
    vm=VM("debug"); vm.cmd("vt",1); _,_,n,d=psf512(); T=f"marks{w}x{h}-"; b=(w+7)//8; mask=(0xffff<<(16-w)&0xffff).to_bytes(2,"big")
    vm.cmd("font",1,w,h,n,data=b"".join(bytes(v&m for v,m in zip(d[g*64+y*2:g*64+y*2+b],mask)) if y<4+h else bytes(b) for g in range(n) for y in range(4,36)))  # always 32 rows
    vm.write(1,CLR); f=calibrate(vm,w,h); size=vm.shot().size; t=Term(size[0]//w,size[1]//h); t.out=[CLR]; s=t.s; cells=[]
    for fg,q in ((1,34),((9,200,9),"38;2;9;200;9"),(("b",9),"94")):
        # VGA number 1 is blue, ANSI 34 and 94
        for bg,qb in ((0,49),((90,0,40),"48;2;90;0;40")):
            for m in range(8):
                s.fg,s.bg=fg,bg; s.ul,s.it,s.rev=bool(m&1),bool(m&2),bool(m&4)
                t.out.append(f"\x1b[0;{q};{qb}{';4'*s.ul}{';3'*s.it}{';7'*s.rev}m"); cells.append((t.s.x,t.s.y)); t.text("A#gM@ ")
    vm.write(1,"".join(t.out)); want=f.draw(t,size); same(T+"draw",vm.shot(),want); vm.redraw(); same(T+"redraw",vm.shot(),want)
    for i,(x,y) in enumerate(cells):    # the cursor shows, leaves nothing behind, and keeps the line and the slant
        vm.write(1,f"\x1b[{y+1};{x+1}H\x1b[?8c\x1b[?25h"); box=(x*w,y*h,(x+1)*w,(y+1)*h); k=want.crop(box).tobytes()
        seen=set(); end=time.time()+3
        while time.time()<end and not any(v!=k for v in seen): seen.add(vm._shot().crop(box).tobytes())
        check(T+f"cursor{i}",any(v!=k for v in seen)); vm.write(1,HIDE); same(T+f"cursor{i}-gone",vm.shot(),want)
    vm.write(1,"\x1b[?0c"); vm.cmd("sel",1,1,1,t.c,2,0); im=vm.shot()
    inv=[[(c[0],c[2],c[1],*c[3:]) if y<2 and (c[3] or c[4]) else None for c in l] for y,l in enumerate(t.g)]
    for y,l in enumerate(inv):
        for x,c in enumerate(l):
            if c: check(T+"sel",im.crop((x*w,y*h,(x+1)*w,(y+1)*h)).tobytes()==f.cell(c).tobytes(),f"cell {x},{y}")
    vm.cmd("sel",1,1,1,1,1,4); same(T+"sel-clear",vm.shot(),want)
    vm.cmd("sel",1,1,1,t.c,2,0); vm.redraw(); same(T+"sel-switch",vm.shot(),want)   # switching consoles ends the selection
    return vm,"done"
def rotate():
    """Upside down must be the same picture, turned."""
    s=CLR+"".join("\x1b[38;2;%d;9;200;48;2;9;%d;80;%dmAg"%(i%256,i*7%256,(24,4)[i%5==0]) for i in range(3072))+"\x1b[H\x1b[3M\x1b[20;9H\x1b[48;2;1;2;3mxx\x1b[5X"; ims=[]
    for app in ("","fbcon=rotate:2"):
        vm=VM("legacy",app); vm.cmd("vt",1); vm.write(1,s); ims.append(vm.shot())
        if not app: check("rotate-0",not vm.close()[0])
    same("rotate-180",ims[1].transpose(Image.ROTATE_180),ims[0]); return vm,"done"
def px(im,f,x,y): # (fg?,bg) colours used in a cell
    return {c for _,c in im.crop((x*f.w,y*f.h,(x+1)*f.w,(y+1)*f.h)).getcolors()}
F1,B1,F2,B2=(250,120,10),(20,40,160),(90,200,255),(70,10,60)
def rgb(f,b): return "\x1b[38;2;%d;%d;%dm\x1b[48;2;%d;%d;%dm"%(*f,*b)
def targeted(big):
    vm=VM("debug"); f,size,c,r=setup(vm,big); T="t512-" if big else "t256-"
    base=CLR+rgb(F1,B1)+"#"*c+rgb(F2,B2)+"A#"*(c//2)+"\x1b[0m"+"g"*c
    def ck(n,im,x,y,want): check(T+n,px(im,f,x,y)==set(want),f"cell {x},{y}: {px(im,f,x,y)} want {set(want)}")
    vm.write(1,base); im0=vm.shot(); ck("rgb",im0,0,0,[F1,B1]); ck("rgb",im0,1,1,[F2,B2])
    check(T+"sysfs",vm.get("/sys/class/graphics/fbcon/truecolor").strip()==b"1")
    # selection over three lines, then cleared
    vm.cmd("sel",1,3,1,5,3,0); im=vm.shot(); ck("sel",im,2,0,[F1,B1]); ck("sel",im,1,1,[F2,B2]); check(T+"sel-visible",ImageChops.difference(im,im0).getbbox() is not None)
    f1=im.crop((2*f.w,0,3*f.w,f.h)); g1=im0.crop((2*f.w,0,3*f.w,f.h)); check(T+"sel-inverted",f1.getpixel((0,0))!=g1.getpixel((0,0)))
    vm.redraw(); im2=vm.shot(); vm.cmd("sel",1,1,1,1,1,4); same(T+"sel-clear",vm.shot(),im0)
    # mouse pointer walks and leaves no trace
    for x in range(1,9): vm.cmd("sel",1,x,1+x%3,x,1+x%3,3)
    im=vm.shot(); check(T+"pointer-visible",ImageChops.difference(im,im0).getbbox() is not None); vm.cmd("sel",1,1,1,1,1,4); vm.write(1,HIDE); vm.cmd("sel",1,c,r,c,r,3)
    a=vm.shot().crop((0,0,size[0],f.h*3)); same(T+"pointer-trace",a,im0.crop((0,0,size[0],f.h*3)))
    # cursor: hardware style and software style on an RGB cell
    for cur in ("\x1b[?0c","\x1b[?6c","\x1b[?17;0;64c","\x1b[?16;127;0c"):
        vm.write(1,base+"\x1b[1;4H"+cur+"\x1b[?25h"); seen=set()
        for _ in range(12):
            im=vm._shot(); seen.add(im.crop((3*f.w,0,4*f.w,f.h)).tobytes()); time.sleep(.06)
        check(T+"cursor-visible",any(x!=im0.crop((3*f.w,0,4*f.w,f.h)).tobytes() for x in seen),repr(cur))
        vm.write(1,"\x1b[1;1H"+HIDE); same(T+"cursor-gone",vm.shot(),im0)
    vm.write(1,"\x1b[?0c")
    # vcsa: a write makes the cell use 16 colours, others stay; reading doesn't change anything
    vm.write(1,base); d=vm.get("/dev/vcsa1"); same(T+"vcsa-read",vm.shot(),im0); check(T+"vcsa-size",d[0]==r and d[1]==c)
    vm.put("/dev/vcsa1",b"A\x17" if CELL==2 else b"A\0\0\x17",4); vm.redraw(); im=vm.shot()
    check(T+"vcsa-write",px(im,f,0,0)<={pal(i) for i in range(16)},str(px(im,f,0,0))); ck("vcsa-write",im,1,0,[F1,B1])
    # a character alone keeps the colours, also below a software cursor; the 16-colour value is right with bold
    for cur in (HIDE,"\x1b[1;1H\x1b[?17;0;64c\x1b[?25h"):
        vm.write(1,base+cur); vm.put("/dev/vcs1",b"M"); vm.write(1,"\x1b[1;5H"+HIDE+"\x1b[?0c"); im=vm.shot(); ck("vcs-char",im,0,0,[F1,B1]); check(T+"vcs-char-new",im.crop((0,0,f.w,f.h)).tobytes()!=im0.crop((0,0,f.w,f.h)).tobytes())
    if not big:
        vm.write(1,CLR+"\x1b[1;97mA\x1b[0;97;1mA\x1b[0;97mA\x1b[0;1;38;2;255;255;255mA\x1b[0;38;2;40;40;90;1mA\x1b[0m"); d=vm.get("/dev/vcsa1")
        check(T+"vcsa-bold",[d[3+CELL+CELL*i]&15 for i in range(5)]==[15,15,15,15,1],str([d[3+CELL+CELL*i] for i in range(5)]))
    # resize smaller and back: what is still there keeps its colours, new cells are blank
    vm.write(1,base+"\x1b[5;1H")
    vm.cmd("resize",1,r//2,c//2); vm.write(1,HIDE); im=vm.shot(); ck("shrink",im,0,0,[F1,B1]); ck("shrink",im,1,1,[F2,B2])
    vm.cmd("resize",1,r,c); vm.redraw(); im=vm.shot(); ck("grow",im,0,0,[F1,B1]); ck("grow",im,c-1,0,[(0,0,0)])
    # alternate screen, with resize inside
    vm.write(1,base); vm.write(1,"\x1b[?1049h"+rgb(F2,B1)+"\x1b[2Jxx"); im=vm.shot(); ck("alt",im,5,5,[B1]); vm.write(1,"\x1b[?1049l"); same(T+"alt-leave",vm.shot(),im0)
    vm.write(1,"\x1b[?1049h"+rgb(F2,B1)+"\x1b[2J"); vm.cmd("resize",1,r-4,c-10); vm.write(1,"\x1b[?1049l"); im=vm.shot(); ck("alt-resize",im,0,0,[F1,B1]); ck("alt-resize",im,1,1,[F2,B2]); vm.cmd("resize",1,r,c)
    # first extended colour inside the alternate screen; the old screen must not get any
    vm.cmd("vt",3); vm.write(3,CLR+"\x1b[31m"+"#"*c); im=vm.shot(); vm.write(3,"\x1b[?1049h"+rgb(F1,B1)+"\x1b[2Jyy\x1b[?1049l"); same(T+"alt-late",vm.shot(),im); vm.write(3,"\x1b[?1049h"+rgb(F1,B1)+"zz"); vm.write(3,"\x1bc"); vm.cmd("vt",1)
    # reverse screen
    vm.write(1,base+"\x1b[?5h"); im=vm.shot(); ck("decscnm",im,0,0,[F1,B1]); vm.write(1,"\x1b[?5l"); same(T+"decscnm-back",vm.shot(),im0)
    # blank and unblank (blanking turns the display off, the image stays)
    vm.write(1,base+rgb(F1,B2)); vm.cmd("tioc",1,14); vm.shot(); vm.cmd("tioc",1,4); same(T+"unblank",vm.shot(),im0)
    # graphics mode: writes meanwhile show up afterwards
    vm.write(1,CLR); vm.cmd("mode",1,1); vm.write(1,base); vm.cmd("mode",1,0); same(T+"kd-graphics",vm.shot(),im0)
    # a palette change reaches indexed colours, not the RGB ones
    vm.write(1,CLR+"\x1b[103m \x1b[0m"+rgb(F1,B1)+"#\x1b]PB123456"); vm.redraw(); im=vm.shot(); ck("palette",im,0,0,[(0x12,0x34,0x56)]); ck("palette",im,1,0,[F1,B1]); vm.write(1,"\x1b]R")
    # intensity must not leak out of extended colours
    vm.write(1,CLR+"\x1b[91mA\x1b[38;2;255;255;255mA\x1b[39mA"); im=vm.shot(); ck("no-leak",im,2,0,[pal(7),(0,0,0)])
    # background consoles are written without being shown
    vm.write(4,base); vm.cmd("vt",4); same(T+"background",vm.shot(),im0); vm.cmd("vt",1); vm.cmd("dealloc",4)
    # font change with colours on screen
    vm.write(1,base); w,h,n,d=psf512()
    if big: vm.cmd("font",1,8,16,256,data=b"".join((bytes([255]*8+[0]*8)+bytes(16)) for _ in range(256))); vm.shot(); vm.write(1,CLR+rgb(F1,B1)+"#"); check(T+"font-change",{c for _,c in vm.shot().crop((0,0,8,16)).getcolors()}=={F1,B1}); vm.cmd("font",1,w,h,n,data=d)
    else: vm.cmd("font",1,w,h,n,data=d); check(T+"font-change",{c for _,c in vm.shot().crop((0,0,16,32)).getcolors()}=={F1,B1})
    vm.write(1,CLR)
    # kernel messages while drawing, in a colour, with scrolling
    vm.cmd("put",0,0,data=b"/proc/sys/kernel/printk\x008"); vm.cmd("flood",0,3000)
    for _ in range(60): vm.write(1,(rgb(F1,B1)+"x"*200+rgb(F2,B2)+"\n")*20)
    vm.cmd("put",0,0,data=b"/proc/sys/kernel/printk\x001"); time.sleep(1); vm.shot()
    # unbind and bind fbcon
    for v in (b"0",b"1"): vm.put("/sys/class/vtconsole/vtcon1/bind",v)
    vm.cmd("vt",1); vm.write(1,CLR+rgb(F1,B1)+"#"); vm.shot()
    return vm,"done"

def nomem():
    """Allocations fail: the console must go on with 16 colours."""
    vm=VM("debug"); f,size,c,r=setup(vm,0); D="/sys/kernel/debug/failslab/"
    P="/sys/kernel/debug/fail_page_alloc/"
    for d in (D,P):
        for k,v in (("probability","100"),("times","-1"),("task-filter","Y"),("ignore-gfp-wait","N"),("verbose","0")): vm.put(d+k,v.encode())
    vm.put(P+"min-order",b"0"); vm.put(P+"ignore-gfp-highmem",b"N")
    def fail(on): vm.cmd("fail",0,on)
    s=CLR+rgb(F1,B1)+"#"*c+"\x1b[93;104mA\x1b[0m"
    fail(1); vm.write(1,s); fail(0); im=vm.shot(); ok={pal(i) for i in range(16)}
    check("nomem-16",px(im,f,0,0)<=ok and len(px(im,f,0,0))==2,str(px(im,f,0,0)))
    vm.write(1,s); im1=vm.shot(); check("nomem-recover",px(im1,f,0,0)=={F1,B1},str(px(im1,f,0,0)))
    for prob in (100,50,20):
        for d in (D,P): vm.put(d+"probability",str(prob).encode())
        for i in range(40):
            fail(1); vm.cmd("resize",1,r-i%5,c-i%7,ok=False)
            for q in ("\x1b[?1049h",rgb(F2,B2)+"zz","\x1b[?1049l","\x1b[2J",rgb(F1,B1)+"q\n"): vm.cmd("write",1,data=q.encode(),ok=False)
            fail(0)
    vm.cmd("resize",1,r,c); vm.write(1,s); same("nomem-end",vm.shot(),im1)
    return vm,"done"

def speed(kernel,append=""):
    """Scrolling speed in lines/s, with lines that differ from each other. '+': the console has used RGB before."""
    vm=VM(kernel,append); out={}; rnd=random.Random(1)
    def rows(c,fn): return "".join(fn(i)+"\x1b[0m\n" for i in range(100)).encode()
    for big in (0,1):
        vm.cmd("vt",5+big)
        if big: w,h,n,d=psf512(); vm.cmd("font",6,w,h,n,data=d)
        c=64 if big else 128; T=5+big
        words=lambda n: "".join(rnd.choice("abcdefghij klmnop") for _ in range(n))
        plain=rows(c,lambda i: words(c-1)); col=rows(c,lambda i: "".join(f"\x1b[3{rnd.randint(1,7)}m{words(8)}" for _ in range(c//8-1)))
        rgbw=rows(c,lambda i: "".join("\x1b[38;2;%d;%d;%dm%s"%(rnd.randint(0,255),rnd.randint(0,255),rnd.randint(0,255),words(8)) for _ in range(c//8-1)))
        grad=rows(c,lambda i: "".join("\x1b[48;2;%d;%d;%dm "%(j*2,255-j*2,i*2) for j in range(c-1)))
        vm.write(T,CLR)
        for n,d in (("plain",plain),("ansi",col),("rgbwords",rgbw),("gradient",grad),("plain+",plain),("ansi+",col)):
            one=float(vm.cmd("bench",T,1,data=d)); k=max(1,int(.12/max(one,1e-4)))
            best=min(float(vm.cmd("bench",T,k,data=d)) for _ in range(5)); out[f"{n}-{'16x32' if big else '8x16'}"]=round(100*k/best)
    return vm,out

# the default colours that Kconfig offers, black red green yellow blue magenta cyan white, then the bright ones
THEMES={"vga":"000000 aa0000 00aa00 aa5500 0000aa aa00aa 00aaaa aaaaaa 555555 ff5555 55ff55 ffff55 5555ff ff55ff 55ffff ffffff",
 "modus-vivendi":"000000 ff8059 44bc44 d0bc00 2fafff feacd0 00d3d0 bfbfbf 595959 ef8b50 70b900 c0c530 79a8ff b6a0ff 6ae4b9 ffffff",
 "catppuccin-mocha":"1e1e2e f38ba8 a6e3a1 f9e2af 89b4fa f5c2e7 94e2d5 bac2de 585b70 f38ba8 a6e3a1 f9e2af 89b4fa f5c2e7 94e2d5 a6adc8",
 "gruvbox-dark":"282828 cc241d 98971a d79921 458588 b16286 689d6a a89984 928374 fb4934 b8bb26 fabd2f 83a598 d3869b 8ec07c ebdbb2",
 "nord":"2e3440 bf616a a3be8c ebcb8b 81a1c1 b48ead 88c0d0 e5e9f0 4c566a bf616a a3be8c ebcb8b 81a1c1 b48ead 8fbcbb eceff4",
 "dracula":"282a36 ff5555 50fa7b f1fa8c bd93f9 ff79c6 8be9fd f8f8f2 6272a4 ff7777 70fa9b ffb86c cfa9ff ff88e8 97e2ff ffffff"}
def theme(name,append="",want=None):
    """A kernel with this theme built in has its colours from the start, and boot options override them."""
    vm=VM("theme-"+name,append); cols=[tuple(bytes.fromhex(x)) for x in THEMES[name].split()]
    if want: cols=[tuple(want[c][i] for c in range(3)) for i in range(16)]
    for c,n in enumerate(("red","grn","blu")):
        got=vm.get(f"/sys/module/vt/parameters/default_{n}").decode().strip(); check(f"{name}-{n}",got==",".join(str(q[c]) for q in cols),got)
    vm.cmd("vt",1); s=CLR+"".join(f"\x1b[48;5;{i}m " for i in range(16))+"\x1b[0m#"
    def screen(tag):
        im=vm.shot(); f=Font.__new__(Font); f.w,f.h=8,16
        for i in range(16): check(f"{name}-{tag}-{i}",px(im,f,i,0)=={cols[i]},str(px(im,f,i,0)))
        check(f"{name}-{tag}-text",px(im,f,16,0)=={cols[7],cols[0]},str(px(im,f,16,0)))
        check(f"{name}-{tag}-screen",im.getpixel((im.size[0]-1,im.size[1]-1))==cols[0])
    vm.write(1,s); screen("start")
    vm.write(1,"\x1b]P1010203\x1b]R"); vm.redraw(); screen("reset")   # ESC ] R goes back to the theme
    return vm,"done"
def theme_param():
    w=[[(i*k+9)%256 for i in range(16)] for k in (3,7,11)]
    return theme("nord"," ".join(f"vt.default_{n}="+",".join(map(str,v)) for n,v in zip(("red","grn","blu"),w)),w)

GROUPS={**{f"fuzz256-{i}":(fuzz,"debug",0,i,45) for i in range(2)},**{f"fuzz512-{i}":(fuzz,"debug",1,10+i,45) for i in range(2)},"fuzzfast":(fuzz,"fast",1,99,45),
 "regress-base":(regress_base,),"regress-off":(regress_off,),"regress-param":(regress_param,),"targeted256":(targeted,0),"targeted512":(targeted,1),"nomem":(nomem,),**{f"marks{w}":(marks,w,h) for w,h in ((8,16),(12,24),(16,24))},"rotate":(rotate,),**{"theme-"+n:(theme,n) for n in THEMES},"theme-param":(theme_param,),"legacy":(fuzz,"legacy",1,5,25)}
SPEED={**{f"mutant{i}":(fuzz,f"m{i}",i%2,7,25) for i in range(1,5)},**{f"speed-{k}{i}":(speed,k) for i in (1,2) for k in ("base","off","fast")}}
def run(name):
    fails.clear(); vm=None; t=time.time(); fn,*a={**GROUPS,**SPEED}[name]; res=None; pr=[]
    try: vm,res=fn(*a)
    except Exception: fails.append(traceback.format_exc()[-1800:])
    if vm: pr,log=vm.close(); open(f"{WORK}/log-{name}.txt","w").write(log)
    return name,res,list(fails),pr[:6],time.time()-t
if __name__=="__main__":
    import heavy; heavy.lock()
    # with 32-bit cells there is no rotation; the themes don't depend on the cells
    names=sys.argv[1:] or [g for g in GROUPS if not KSET or not g.startswith("theme") and (g!="rotate" or CELL==2)]; names=[g for n in names for g in {**GROUPS,**SPEED} if g==n or g.startswith(n)]; bad=0; res={}
    # speed is measured one VM at a time
    with ProcessPoolExecutor(1 if any(n.startswith("speed") for n in names) else 6) as ex:
        for name,r,f,pr,dt in ex.map(run,names):
            res[name]=r; bad+=bool(f or pr); print(f"{'FAIL' if f or pr else 'ok  '} {name} ({dt:.0f}s)",r if not isinstance(r,list) else f"{len(r)} hashes",flush=True)
            for l in f[:12]+pr: print("     ",l[:1800])
    b=res.get("regress-base")
    for n in ("regress-off","regress-param"):
        if b and res.get(n):
            d=[i for i,(x,y) in enumerate(zip(b,res[n])) if x!=y]; bad+=bool(d or len(b)!=len(res[n])); print(f"{'FAIL' if d else 'ok  '} {n} identical to unpatched",d[:10] or "")
    sp={k:[v for n,v in res.items() if n.startswith("speed-"+k) and v] for k in ("base","off","fast")}
    if sp["base"]:
        print(f"{'lines/s':18}"+"".join(f"{k:>10}" for k in sp)+"   fast/base  spread of base")
        for t in sp["base"][0]:
            m={k:max(r[t] for r in v) for k,v in sp.items() if v}; lo=min(r[t] for r in sp["base"])
            print(f"{t:18}"+"".join(f"{m.get(k,0):>10}" for k in sp)+f"{m.get('fast',0)/m['base']:>10.2f}{lo/m['base']:>12.2f}")
    sys.exit(bool(bad))
