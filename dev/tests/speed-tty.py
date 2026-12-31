#!/usr/bin/env python3
"""Scrolling speed of the real console. Takes about 20 seconds and fills the screen.
On a fresh tty, which then switches back:  sudo openvt -s -w -- python3 -I speed-tty.py RESULTFILE
'plain' and 'ansi' come first, before the tty has used RGB: that is the code path of the unpatched kernel."""
import fcntl, os, platform, random, struct, sys, termios, time
def main():
    rows,cols=struct.unpack("4H",fcntl.ioctl(1,termios.TIOCGWINSZ,b"\0"*8))[:2]; rnd=random.Random(1); N=200
    words=lambda n: "".join(rnd.choice("abcdefghij klmnop") for _ in range(n))
    make=lambda fn: "".join(fn(i)+"\x1b[0m\r\n" for i in range(N)).encode()
    k=(cols-1)//8; r=lambda: rnd.randint(0,255)
    plain=make(lambda i: words(cols-1)); ansi=make(lambda i: "".join(f"\x1b[3{rnd.randint(1,7)}m{words(8)}" for _ in range(k)))
    rgb=make(lambda i: "".join(f"\x1b[38;2;{r()};{r()};{r()}m{words(8)}" for _ in range(k)))
    grad=make(lambda i: "".join(f"\x1b[48;2;{j%256};{(255-j)%256};{i%256}m " for j in range(cols-1)))
    def put(d):
        while d: d=d[os.write(1,d):]
    out=[f"{platform.version()}, {cols}x{rows} cells, load {os.getloadavg()[0]:.2f}"]
    try:
        put(b"\x1bc\x1b[?25l"); load=[]
        for name,d in (("plain",plain),("ansi",ansi),("rgb words",rgb),("gradient",grad),("plain, after rgb",plain),("ansi, after rgb",ansi)):
            put(d); t=[]; end=time.monotonic()+2.5
            while len(t)<4 or time.monotonic()<end:
                a=time.perf_counter(); put(d); t.append(time.perf_counter()-a)
                if len(t)>=4 and time.monotonic()>end: break
            t.sort(); m=t[len(t)//2]
            out.append(f"{name:18}{N/t[0]:9.0f} lines/s best {N/m:9.0f} median {rows/(N/m)*1000:8.1f} ms per full screen  ({len(t)} runs)")
    finally: put(b"\x1bc")
    return "\n".join(out)+"\n"
if __name__=="__main__":
    s=main()
    if len(sys.argv)>1: open(sys.argv[1],"w").write(s)
    else: print(s)
