#!/usr/bin/env python3
"""Load a big font with the patched setfont, in a VM. Usage: setfont.py SETFONT SHOWCONSOLEFONT FONT.psf SMALLFONT.psf
The programs and their libraries are copied into the VM. The picture goes to work/shots/setfont.png."""
import os, re, struct, subprocess, sys, unicodedata
from vm import VM, WORK
CLR="\x1bc\x1b[?25l"; bad=0
def check(n,ok,info=""):
    global bad; bad+=not ok; print("ok  " if ok else "FAIL",n,"" if ok else info)
def psf(d):
    hs,fl,n,cs,h,w=struct.unpack_from("<6I",d,8); m={}
    for g,e in enumerate(d[hs+n*cs:].split(b"\xff")[:n]):
        for c in e.split(b"\xfe")[0].decode(): m.setdefault(c,g)
    return w,h,cs,d[hs:hs+n*cs],m
def put(vm,name,path): vm.put(name,open(path,"rb").read())
def run(vm,*a,tty=1,out=0): return vm.cmd("exec",tty,out,data=b"".join(x.encode()+b"\0" for x in ("/ld.so","--library-path","/",*a)),ok=False)
def libs(p): return {l for l in re.findall(r"(/\S+) \(0x",subprocess.run(["ldd",p],capture_output=True,text=True).stdout)}
def shows(vm,f,text):
    """Compare the cells with the font's own bitmaps."""
    w,h,cs,bits,m=f; c=vm.shot().size[0]//w; wrong=[]  # each at its own place: the kernel gives some characters two cells
    vm.write(1,CLR+"\x1b[37m"+"".join(f"\x1b[{i//c+1};{i%c+1}H{x}" for i,x in enumerate(text))); im=vm.shot().convert("L").point(lambda v:255*(v>60))
    for i,ch in enumerate(text):
        b=im.crop((i%c*w,i//c*h,(i%c+1)*w,(i//c+1)*h)).convert("1").tobytes()
        if b!=bits[m[ch]*cs:m[ch]*cs+cs]: wrong.append(hex(ord(ch)))
    return wrong
sf,scf,big,small=sys.argv[1:]
for kernel in ("fast","debug","=fast"):
    vm=VM(kernel); vm.cmd("vt",1)
    for n,p in (("/setfont",sf),("/showconsolefont",scf),("/big.psf",big),("/small.psf",small)): put(vm,n,p)
    for l in libs(sf)|libs(scf): put(vm,"/ld.so" if "ld-linux" in l else "/"+os.path.basename(l),l)
    e,o=run(vm,"/setfont","/small.psf"); check(f"{kernel}: small font",e==0 and not o,(e,o)); fs=psf(open(small,"rb").read())
    t=[c for c in fs[4] if unicodedata.category(c)[0] not in "CMZ" and unicodedata.east_asian_width(c)!="W"][:700]; w=shows(vm,fs,"".join(t)); check(f"{kernel}: small font, {len(t)} characters",not w,w[:9])
    e,o=run(vm,"/setfont","/big.psf")  # below without U+2640, 2642, 26A7: every kernel gives them no cell of their own
    if kernel=="=fast": check("kernel without 21-bit glyphs refuses the big font",e!=0,(e,o)); w=shows(vm,fs,"abc─│"); check("and keeps the old one",not w,w); print("     ",o.decode()[:120].strip()); vm.close(); continue
    check(f"{kernel}: big font",e==0 and not o,(e,o)); fb=psf(open(big,"rb").read())
    al=[c for c in fb[4] if ord(c)>32 and c not in "\u2640\u2642\u26a7" and unicodedata.category(c) not in ("Cc","Cf","Mn","Me","Zs","Zl","Zp")]; w=[]
    for i in range(0,len(al),1400): w+=shows(vm,fb,"".join(al[i:i+1400]))
    check(f"{kernel}: big font, {len(al)} characters",not w,f"{len(w)} wrong: {w[:9]}")
    e,o=run(vm,"/showconsolefont"); check(f"{kernel}: showconsolefont leaves a big font alone",e==0 and str(max(fb[4].values())+1).encode() in o,(e,o[:200])); w=shows(vm,fb,"ab\uf015\U000f0001"); check(f"{kernel}: and its map",not w,w)
    demo=("ABC abc 123 @#{}[] ─│┌┐└┘├┤ ╭──╮╰──╯ ━┃┏┓┗┛ ▁▂▃▄▅▆▇█ ░▒▓\n\nαβγδ ЖДЯю ∀∂∈∑√∞≈≠≤≥ ←↑→↓⇒⇔ ✓✗★☆♠♥♦♣ ☀☁☂☎ ⠁⠃⠇⡇⣇⣧⣷⣿\n\n"
     "\x1b[30;44m  \uf015 ~/projects \x1b[34;42m\ue0b0\x1b[30m \ue0a0 main \x1b[32;40m\ue0b0\x1b[37m  \uf17c \uf0e7 \uf07b \uf121 \uf013 \uf023 \ue7a8 \ue606 \U000f0001 \U000f0219 \U000f02a2 \U000f0a0a\n\n\x1b[38;2;255;140;60m\uf004\x1b[38;2;90;200;255m \uf0c2 \x1b[38;2;200;120;255m\uf0eb\x1b[0m 24-bit color\n\n")
    vm.write(1,CLR+demo)
    if kernel=="fast": vm.shot().crop((0,0,1024,320)).save(WORK+"/shots/setfont.png")
    e,o=run(vm,"/setfont","/small.psf"); w=shows(vm,fs,"".join(t)); check(f"{kernel}: small font again",e==0 and not w,(e,o,w[:9]))
    e,o=run(vm,"/showconsolefont",out=1); check(f"{kernel}: showconsolefont",e==0,(e,o))
    if kernel=="fast": vm.shot().save(WORK+"/shots/showconsolefont.png")
    pr=vm.close()[0]; check(f"{kernel}: kernel log",not pr,pr[:3])
sys.exit(bool(bad))
