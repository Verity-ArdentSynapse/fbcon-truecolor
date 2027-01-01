"""Independent model of what the patched console should show."""
import random
from PIL import Image
# palette in VGA order, as in vt.c
R=[0,0xaa,0,0xaa,0,0xaa,0,0xaa,0x55,0xff,0x55,0xff,0x55,0xff,0x55,0xff]
G=[0,0,0xaa,0x55,0,0,0xaa,0xaa,0x55,0x55,0xff,0xff,0x55,0x55,0xff,0xff]
B=[0,0,0,0,0xaa,0xaa,0xaa,0xaa,0x55,0x55,0x55,0x55,0xff,0xff,0xff,0xff]
ANSI=[(R[i],G[i],B[i]) for i in range(16)]      # default_* are in ANSI order
def ansi(vga): return ((vga&1)<<2)|(vga&2)|((vga&4)>>2)|(vga&8)
def pal(vga): return ANSI[ansi(vga)]
def vga(a): return ansi(a)                      # its own inverse
def x256(n):
    if n<232:
        l=[0,0x5f,0x87,0xaf,0xd7,0xff]; n-=16; return (l[n//36],l[n//6%6],l[n%6])
    return ((n-232)*10+8,)*3
class S:                                         # attributes
    def __init__(s): s.x=s.y=0; s.reset()
    def reset(s): s.fg=7; s.bg=0; s.bold=s.half=s.it=s.ul=s.rev=False  # int 0-7: VGA colour; ('b',n): bright; tuple rgb
    def copy(s): n=S(); n.__dict__.update(s.__dict__); return n
def show(c): return pal(c) if isinstance(c,int) else pal(c[1]) if c[0]=='b' else c
class Term:
    def __init__(t,cols,rows): t.c,t.r=cols,rows; t.s=S(); t.saved=t.s.copy(); t.top,t.bot=0,rows; t.nw=False; t.scnm=False; t.alt=None; t.out=[]; t.g=[t.blank() for _ in range(rows)]
    def marks(t):
        """(underline, italic) as drawn: only where the foreground is not one of the 16 colours in the cell."""
        s=t.s; n=lambda c: not isinstance(c,int)
        return (s.ul,s.it) if n(s.fg) or n(s.bg) and s.rev^t.scnm else (False,False)
    def attr(t):
        s=t.s; f,b=s.fg,s.bg; ext=not(isinstance(f,int) and isinstance(b,int)); rev=s.rev^t.scnm
        if ext and rev:
            if isinstance(f,tuple) and f[0]!='b' and s.half: f=tuple(v//2 for v in f)
            return show(b),show(f)
        if isinstance(f,int):
            if s.it: f=2
            elif s.ul: f=3
            elif s.half: f=8
            if rev: f,b=(f&8)|b,f&7
            if s.bold: f^=8
        elif s.half and f[0]!='b': f=tuple(v//2 for v in f)
        return show(f),show(b)
    def blank(t):
        s=t.s; return [(' ',(0,0,0),show(s.fg if t.scnm else s.bg),False,False)]*t.c
    def scroll(t,top,bot,up,n):
        if top+n>=bot: n=bot-top-1
        if bot>t.r or top>=bot or n<1: return
        reg=t.g[top:bot]; new=[t.blank() for _ in range(n)]
        t.g[top:bot]=reg[n:]+new if up else new+reg[:len(reg)-n]
    def lf(t):
        if t.s.y+1==t.bot: t.scroll(t.top,t.bot,True,1)
        elif t.s.y<t.r-1: t.s.y+=1
        t.nw=False
    def text(t,w):
        t.out.append(w)
        for ch in w:
            if t.nw: t.s.x=0; t.lf()
            t.g[t.s.y][t.s.x]=(ch,*t.attr(),*t.marks())
            if t.s.x==t.c-1: t.nw=True
            else: t.s.x+=1
    def go(t,x,y): t.s.x=min(max(x,0),t.c-1); t.s.y=min(max(y,0),t.r-1); t.nw=False
    def fill(t,y,a,b): t.g[y][a:b]=t.blank()[a:b]
    def op(t,rnd,basic=False):
        s=t.s; e=t.out.append; k=rnd.random(); ri=rnd.randint
        if k<.30: t.text(''.join(rnd.choice("Ag#_ M@") for _ in range(ri(1,rnd.choice([3,20,t.c+9])))))
        elif k<.62: t.sgr(rnd,basic)
        elif k<.72: x,y=ri(0,t.c-1),ri(0,t.r-1); e(f"\x1b[{y+1};{x+1}H"); t.go(x,y)
        elif k<.75: e("\r"); s.x=0; t.nw=False
        elif k<.79:
            for _ in range(ri(1,4)): e("\n"); t.s.x=0 ; t.lf()     # onlcr
        elif k<.81:
            e("\x1bM")
            if s.y==t.top: t.scroll(t.top,t.bot,False,1)
            elif s.y>0: s.y-=1
            t.nw=False
        elif k<.83:
            m=ri(0,2); e(f"\x1b[{m}J")
            if m==0: t.fill(s.y,s.x,t.c); [t.fill(y,0,t.c) for y in range(s.y+1,t.r)]
            elif m==1: t.fill(s.y,0,s.x+1); [t.fill(y,0,t.c) for y in range(s.y)]
            else: [t.fill(y,0,t.c) for y in range(t.r)]
            t.nw=False
        elif k<.86: m=ri(0,2); e(f"\x1b[{m}K"); t.fill(s.y,*((s.x,t.c),(0,s.x+1),(0,t.c))[m]); t.nw=False
        elif k<.88: n=ri(1,30); e(f"\x1b[{n}X"); t.fill(s.y,s.x,min(t.c,s.x+n)); t.nw=False
        elif k<.90: n=ri(1,20); e(f"\x1b[{n}@"); n=min(n,t.c-s.x); l=t.g[s.y]; l[s.x:]=t.blank()[:n]+l[s.x:t.c-n]; t.nw=False
        elif k<.92: n=ri(1,20); e(f"\x1b[{n}P"); n=min(n,t.c-s.x); l=t.g[s.y]; l[s.x:]=l[s.x+n:]+t.blank()[:n]; t.nw=False
        elif k<.95: n=ri(1,6); up=rnd.random()<.5; e(f"\x1b[{n}{'M' if up else 'L'}"); n=min(n,t.r-s.y); t.scroll(s.y,t.bot,up,n); t.nw=False
        elif k<.965:
            a=ri(1,t.r-3); b=ri(a+1,t.r)
            if rnd.random()<.3: a,b=1,t.r
            e(f"\x1b[{a};{b}r"); t.top,t.bot=a-1,b; t.go(0,0)
        elif k<.975: e("\x1b7"); t.saved=s.copy()
        elif k<.985: e("\x1b8"); t.s=t.saved.copy(); t.nw=False
        elif k<.993:
            if t.alt is None: e("\x1b[?1049h"); t.alt=[l[:] for l in t.g]; t.saved=s.copy(); [t.fill(y,0,t.c) for y in range(t.r)]; t.nw=False
            else: e("\x1b[?1049l"); t.g=t.alt; t.alt=None; t.s=t.saved.copy(); t.nw=False
    def sgr(t,rnd,basic):
        s=t.s; k=rnd.randint(0,17); p=lambda:rnd.choice([0,1,127,128,200,254,255,rnd.randint(0,255)])
        if basic and k in(3,4,5,6,7,8,9,10,11): k=rnd.choice([1,2])
        if k==0: s.reset(); q="0"
        elif k==1: n=rnd.randint(0,7); s.fg=vga(n); q=str(30+n)
        elif k==2: n=rnd.randint(0,7); s.bg=vga(n); q=str(40+n)
        elif k in(3,4): s.fg=(p(),p(),p()); q="38;2;%d;%d;%d"%s.fg
        elif k in(5,6,7): s.bg=(p(),p(),p()); q="48;2;%d;%d;%d"%s.bg
        elif k==8: n=rnd.randint(0,255); s.fg=x256(n) if n>15 else ('b',vga(n)) if n>7 else vga(n); q=f"38;5;{n}"
        elif k==9: n=rnd.randint(0,255); s.bg=x256(n) if n>15 else ('b',vga(n)) if n>7 else vga(n); q=f"48;5;{n}"
        elif k==10: n=rnd.randint(0,7); s.fg=('b',vga(8+n)); q=str(90+n)
        elif k==11: n=rnd.randint(0,7); s.bg=('b',vga(8+n)); q=str(100+n)
        elif k==12: s.bold,s.half=True,False; q="1"
        elif k==13: s.bold,s.half=False,rnd.random()<.6; q="2" if s.half else "22"
        elif k==14: s.it=not s.it; q="3" if s.it else "23"
        elif k==15: s.ul=not s.ul; q="4" if s.ul else "24"
        elif k==16: s.rev=not s.rev; q="7" if s.rev else "27"
        else: s.fg,s.bg=7,0; q="39;49"
        t.out.append(f"\x1b[{q}m")
class Font:
    """Glyphs as the VM shows them. Row 0 must show CHARS in white on black."""
    CHARS="Ag#_ M@"
    def __init__(f,img,w,h): f.w,f.h=w,h; f.m={c:img.crop((i*w,0,i*w+w,h)).convert("L").point(lambda v:255 if v>60 else 0) for i,c in enumerate(f.CHARS)}; f.cache={}
    def shape(f,ch,ul,it):
        m=f.m[ch].copy()
        if it:
            for y in range(f.h): m.paste(0,(0,y,f.w,y+1)); m.paste(f.m[ch].crop((0,y,f.w,y+1)),((f.h//2-y)//4,y))
        if ul: m.paste(255,(0,f.h-(1 if f.h<10 else 2),f.w,f.h))
        return m
    def cell(f,c):
        if c not in f.cache: f.cache[c]=Image.composite(Image.new("RGB",(f.w,f.h),c[1]),Image.new("RGB",(f.w,f.h),c[2]),f.shape(c[0],*c[3:]))
        return f.cache[c]
    def draw(f,t,size):
        im=Image.new("RGB",size)
        for y,l in enumerate(t.g):
            for x,c in enumerate(l): im.paste(f.cell(c),(x*f.w,y*f.h))
        return im
