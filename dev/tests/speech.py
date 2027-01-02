#!/usr/bin/env python3
"""VM tests of the Speakup screen reader and the braille console. The same screen and the same keys must give the same speech and
braille as on an unpatched kernel; then characters above 0xffff. Usage: speech.py [group...]. Kernels: build-vm.sh a11y-base, -c16, -c32, -g21."""
import os, random, struct, sys, time, traceback
from concurrent.futures import ProcessPoolExecutor
from run import CLR, check, fails
from vm import VM, WORK, initrd
from glyphs import small, big
SPK="/sys/accessibility/speakup/"; WIDE={0xe0b0:300,0xfffd:301,0x1f600:302,0xf0001:303,0x10fffd:304}
WIDTH=40  # of the braille line
K=("c16","c32","g21")

class A11y(VM):
    def __init__(self,k,append,**o):
        super().__init__("=a11y-"+k,append,serial=2,**o); self.pos={2:0,3:0}; self.k=k
        for t in (9,1): self.cmd("noecho",t); self.cmd("vt",t); big(self,t,extra=WIDE.items()) if k in ("c32","g21") else small(self,t)
        self.put("/sys/class/graphics/fbcon/cursor_blink",b"0")
    def heard(self,n):
        """What came out of ttyS<n> since the last call, once it is quiet."""
        p=f"{self.dir}/tty{n}"; s=-1
        while s!=(s:=os.path.getsize(p)): time.sleep(0.3)
        with open(p,"rb") as f: f.seek(self.pos[n]); d=f.read()
        self.pos[n]+=len(d); return d
    def key(self,*ks): self.qmp("send-key",keys=[{"type":"qcode","data":k} for k in ks],**{"hold-time":30}); time.sleep(0.08)
def speech(k,**o):
    vm=A11y(k,"speakup.synth=dummy speakup_dummy.dev=ttyS2",**o)
    vm.put(SPK+"dummy/jiffy_delta",b"200"); vm.put(SPK+"dummy/delay_time",b"1"); vm.put(SPK+"cursor_time",b"600",ok=False)
    vm.write(1,CLR); vm.heard(2); return vm
# without the "process speech" character and the flush, whose number depends on the time
def say(vm,*ks): vm.key(*ks); return vm.heard(2).translate(None,b"\n\r\x18")
def screen(seed,w=64,h=24):
    rnd=random.Random(seed); s=CLR
    for y in range(h):
        l="".join(rnd.choice("abcXYZ019    .,;-()#") for _ in range(w-1))
        for i in range(0,w-1,9): s+=f"\x1b[{y+1};{i+1}H\x1b[0;{rnd.choice(('','1;'))}{rnd.randrange(30,38)};{rnd.randrange(40,48)}m{l[i:i+9]}"
    return s+f"\x1b[0m\x1b[{rnd.randrange(1,h)};{rnd.randrange(1,w)}H"

KEYS=[(f"kp_{i}",) for i in range(1,10)]+[("kp_0",f"kp_{i}") for i in (2,4,6,8)]+[("kp_add",),("kp_0","kp_subtract"),("kp_decimal",),("kp_0","kp_decimal"),
 ("kp_0","home"),("kp_0","end"),("kp_0","pgup"),("kp_0","pgdn"),("kp_0","f2"),("kp_0","kp_add"),("kp_0","f3")]
def walk(a):
    """Random screens, random reading keys; returns what was said after each key."""
    k,seed=a; vm=None; r=[]
    try:
        vm=speech(k); rnd=random.Random(seed)
        for s in range(2):
            vm.write(1,screen(seed*10+s)); r.append(("screen",vm.heard(2).translate(None,b"\n\r\x18")))
            for _ in range(70): ks=rnd.choice(KEYS); r.append(("+".join(ks),say(vm,*ks)))
            for n in "12x","5y": # go to a column, a line
                vm.key("kp_0","kp_multiply"); vm.heard(2)
                for c in n: vm.key(c)
                r.append(("goto "+n,vm.heard(2).translate(None,b"\n\r\x18"))); r.append(("line",say(vm,"kp_8")))
    except Exception: r.append(("error",traceback.format_exc()[-800:]))
    return r,vm.close()[0] if vm else []
def bwalk(a):
    k,seed=a; vm=None; r=[]
    try:
        vm=A11y(k,"speakup.synth=none",log="brl,ttyS3",res=(1280,768)); rnd=random.Random(seed); vm.write(1,CLR); vm.heard(3)
        for s in range(2):
            vm.write(1,screen(seed*10+s,80)); r.append(("screen",vm.heard(3)))
            vm.key("insert"); r.append(("show",vm.heard(3)))
            for _ in range(40): q=rnd.choice(("left","right","up","down","home","pgup","pgdn")); vm.key(q); r.append((q,vm.heard(3)))
            vm.key("insert"); vm.heard(3)
    except Exception: r.append(("error",traceback.format_exc()[-800:]))
    return r,vm.close()[0] if vm else []
def compare(fn,k,seed):
    with ProcessPoolExecutor(2) as ex: (a,_),(b,pr)=ex.map(fn,(("base",seed),(k,seed)))
    for i,(x,y) in enumerate(zip(a,b)): check(f"{i} {x[0]}",x==y,f"{y} instead of {x}")
    check("number of answers",len(a)==len(b)); n=sum(len(x[1])>1 for x in b); check("something was said",n>len(b)*0.6,f"{n} of {len(b)}")
    check("no error",a[-1][0]!="error"!=b[-1][0],(a[-1],b[-1]) if "error" in (a[-1][0],b[-1][0]) else ""); return None,f"{n} of {len(b)} answers not empty",pr

def wide(k):
    """Known text: what is said, letter for letter. An emoji is two cells wide: a blank follows it on the screen."""
    vm=speech(k); new=k!="base"; full=k in ("c32","g21"); u=lambda s: s.encode()
    vm.write(1,"ab \U000f0001\U0001f600x \U0010fffd \ue0b0 end\r"); s=vm.heard(2)
    for c in "\U000f0001\U0001f600\U0010fffd\ue0b0": check(f"written {ord(c):x} is said",u(c) in s,s)
    if full:
        s=say(vm,"kp_8"); check("line",all(u(c) in s for c in ("ab","\U000f0001\U0001f600 x","\U0010fffd","\ue0b0","end")),s)
        for i,c in enumerate("ab \U000f0001\U0001f600 x \U0010fffd \ue0b0"):
            s=say(vm,"kp_0","kp_subtract"); check(f"number of character {i}",b"hex %02x, decimal %d"%(ord(c),ord(c)) in s,s)
            s=say(vm,"kp_3")
        say(vm,"kp_subtract"); s=say(vm,"kp_subtract"); check("unpark",b"unparked" in s,s); vm.write(1,"\r"); vm.heard(2)  # moving the reading position parks it
    # attributes and highlight tracking
    vm.write(1,CLR+"\x1b[1;31;44mred\x1b[0m\r"); vm.heard(2); s=say(vm,"kp_0","kp_decimal"); check("attributes",b"red" in s and b"blue" in s,s)
    vm.write(1,CLR+"one\r\ntwo\r\n"); vm.heard(2)
    for _ in range(5):
        s=say(vm,"kp_multiply")
        if b"ighlight" in s: break
    else: check("highlight mode",False,s)
    vm.key("down"); vm.write(1,"\x1b[1;1Hone\x1b[2;1H\x1b[7mtwo\x1b[0m"); time.sleep(0.7); s=vm.heard(2); check("highlighted text",b"two" in s and b"one" not in s,s)
    return vm,None,None
def columns(k):
    """More columns than Speakup's buffers have room for (256): every way to read a line, without writing past their end."""
    vm=speech(k,res=(2400,600)); f=bytes([0]*3+[126]*10+[0]*3);
    vm.cmd("font",1,8,16,256,data=b"".join(f+bytes(16) for _ in range(256)))
    vm.cmd("unimap",1,data=b"".join(struct.pack("<2H",c,c) for c in range(32,127)))
    check("columns",len(vm.get("/dev/vcs1"))==300*37,len(vm.get("/dev/vcs1"))); vm.write(1,CLR+"ab. "*75+"\x1b[1;1H"); vm.heard(2)
    for ks in (("kp_8",),("kp_0","kp_6"),("kp_add",),("kp_0","pgup"),("kp_0","pgdn")): s=say(vm,*ks); check("+".join(ks),len(s)>3,s)
    for _ in range(5):  # read all goes sentence by sentence
        if b"all" in say(vm,"kp_multiply"): break
    vm.key("shift"); time.sleep(1); vm.heard(2); return vm,None,None
def soft(k):
    """/dev/softsynthu with reads of any size gives whole characters; /dev/softsynth leaves out what isn't Latin-1."""
    vm=speech(k); vm.put(SPK+"synth",b"soft\n"); t="aé\u20ac\U0001f600\U000f0001z\U0010fffd"*40
    dev=b"/dev/softsynthu"; e,d=vm.cmd("soft",0,64,data=dev,ok=False); check("open",e==0,e)
    for size in (4,5,6,7,64,1000):
        vm.write(1,CLR); vm.cmd("soft",0,64,data=dev); vm.write(1,t); d=vm.cmd("soft",0,size,data=dev); check(f"reads of {size}","".join(c for c in d.decode(errors="replace") if c in t)==t,d[:80])
    for size in (1,2,3): e,_=vm.cmd("soft",0,size,data=dev,ok=False); check(f"read of {size}",e==22,e)
    return vm,None,None
def braille(k):
    vm=A11y(k,"speakup.synth=none",log="brl,ttyS3"); full=k in ("c32","g21"); vm.write(1,CLR); vm.heard(3)
    vm.write(1,"abc\U000f0001\U0001f628x"+"."*40+"far end"+"\x1b[1;1H"); vm.key("insert"); s=vm.heard(3)[-WIDTH-4:]
    want=b"abc?? x"+b"."*(WIDTH-7)
    if full: check("braille line",want in s,s)
    vm.key("right"); s=vm.heard(3); check("right part",b"far end" in s,s); return vm,None,None
GROUPS={**{f"walk-{k}-{s}":(compare,walk,k,s) for k in K for s in (1,2)},**{f"bwalk-{k}":(compare,bwalk,k,1) for k in K},
 **{f"{f.__name__}-{k}":(f,k) for f in (wide,soft,braille,columns) for k in K}}
def one(name):
    fails.clear(); vm=None; t=time.time(); fn,*a=GROUPS[name]; res=None; pr=[]
    try: vm,res,pr=fn(*a)
    except Exception: fails.append(traceback.format_exc()[-1500:])
    if vm: pr,log=vm.close(); open(f"{WORK}/log-speech-{name}.txt","w").write(log)
    return name,res,list(fails),(pr or [])[:6],time.time()-t
if __name__=="__main__":
    import heavy; heavy.lock()
    initrd(); names=[g for g in GROUPS if not sys.argv[1:] or any(g.startswith(n) for n in sys.argv[1:])]; bad=0
    from concurrent.futures import ThreadPoolExecutor
    import subprocess
    if len(names)==1:
        name,r,f,pr,dt=one(names[0]); print(f"{'FAIL' if f or pr else 'ok  '} {name} ({dt:.0f}s)",r or "",f"{len(f)} failures" if f else "")
        for l in f[:5]+pr: print("     ",l[:500])
        sys.exit(bool(f or pr))
    def sub(n): return subprocess.run([sys.executable,"-B",__file__,n],stdout=subprocess.PIPE,text=True)  # a walk starts processes of its own
    with ThreadPoolExecutor(5) as ex:
        for p in ex.map(sub,names): bad+=bool(p.returncode); print(p.stdout,end="",flush=True)
    sys.exit(bool(bad))
