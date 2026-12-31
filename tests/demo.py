#!/usr/bin/env python3
"""Screenshots of real programs on the patched console, in work/shots. Usage: demo.py chart|term|vim|tmux|restore ...
The programs run on this machine in a pseudo-terminal, what they print goes to the VM. Their questions to the terminal are
taken out and stay unanswered: nothing in the VM reads the answers, so its tty would echo them onto the screen (^[[2;2R)."""
import fcntl, os, pty, re, select, struct, subprocess, sys, termios, time
from PIL import Image, ImageChops
from vm import VM, WORK, HERE, psf512, psfmap
SETUP=os.path.join(os.path.dirname(HERE),"setup"); SHOTS=WORK+"/shots"; TI=WORK+"/ti"; BIG=(24,64)
ASK=re.compile(rb"\x1b\[[56]n|\x1b\[[>=]?0?c|\x1bZ")  # cursor position, status, device attributes
def start(argv,term="linux-256color",color="truecolor"):
    pid,fd=pty.fork()
    if not pid:
        for k in ("TMUX","COLORTERM"): os.environ.pop(k,None)
        os.environ.update(TERM=term,TERMINFO_DIRS=TI+":/usr/share/terminfo",LESSHISTFILE="-",LESS="-R -M")
        if color: os.environ["COLORTERM"]=color
        fcntl.ioctl(0,termios.TIOCSWINSZ,struct.pack("4H",*BIG,0,0)); os.execvp(argv[0],argv)
    return pid,fd
def read(fd,wait=.5):
    out=b""
    while select.select([fd],[],[],wait)[0]:
        try: b=os.read(fd,65536)
        except OSError: break
        if not b: break
        out+=b
    return ASK.sub(b"",out).replace(b"\r\n",b"\n")
def vm(kernel="fast"):
    v=VM(kernel); w,h,n,d=psf512(); v.cmd("vt",1); v.cmd("font",1,w,h,n,data=d); v.cmd("unimap",1,data=psfmap()); v.write(1,b"\x1bc\x1b[?25l"); return v
def stack(ims,name):
    im=Image.new("RGB",(ims[0].width,sum(i.height+10 for i in ims)-10),"white"); y=0
    for i in ims: im.paste(i,(0,y)); y+=i.height+10
    im.save(f"{SHOTS}/{name}.png")
def chart():
    """The colour chart, unpatched above patched."""
    out=subprocess.run(["sh",HERE+"/colors.sh"],stdout=subprocess.PIPE).stdout; ims=[]
    for k in ("base","fast"): v=vm(k); v.write(1,out); ims.append(v.shot().crop((0,0,1000,520))); v.close()
    stack(ims,"chart")
CURSES='''
import curses, sys
def main(s):
    curses.start_color(); curses.use_default_colors(); curses.curs_set(0)
    s.addstr(0,0,"TERM=%s, %d colours"%(sys.argv[1],curses.COLORS)); n=1
    for i in range(16): curses.init_pair(n,i,-1); s.addstr(1,i*4,"%2d# "%i,curses.color_pair(n)); n+=1
    for i in range(60): curses.init_pair(n,-1,16+i*3); s.addstr(2,i," ",curses.color_pair(n)); n+=1
    for i in range(24): curses.init_pair(n,-1,232+i); s.addstr(3,i*2,"  ",curses.color_pair(n)); n+=1
    s.refresh(); s.getch()
curses.wrapper(main)'''
def term():
    """The same ncurses program with both terminal types: why TERM is not linux-direct."""
    ims=[]; v=vm()
    for t in ("linux-256color","linux-direct"):
        p,fd=start(["python3","-c",CURSES,t],t); v.write(1,b"\x1bc\x1b[?25l"+read(fd)); ims.append(v.shot().crop((0,0,1024,140))); os.write(fd,b"q"); read(fd); os.waitpid(p,0)
    v.close(); stack(ims,"term")
def vim():
    v=vm(); p,fd=start(["vim","-u",SETUP+"/vimrc","-i","NONE","-n","-R",HERE+"/vm.py"]); v.write(1,read(fd,1)); v.shot().save(SHOTS+"/vim.png"); v.close(); os.kill(p,9)
def tmux():
    T=["tmux","-L","fbtest"]; t=lambda *a: subprocess.run(T+list(a),capture_output=True)
    v=vm(); p,fd=start(T+["-f",SETUP+"/tmux.conf","new","-s","main","bash --norc"]); time.sleep(1)
    t("set","-g","status-right"," console ")  # no host name in the picture
    t("send-keys",f"clear; sh {HERE}/colors.sh | tail -n 15 | head -n 12","Enter"); time.sleep(.6)
    t("split-window","-v","-l","9",f"vim -u {SETUP}/vimrc -i NONE -n -R {HERE}/colors.sh"); time.sleep(1.2)
    v.write(1,read(fd)); v.shot().save(SHOTS+"/tmux.png"); t("kill-server"); os.waitpid(p,0); v.close()
def restore():
    """less and vim must bring back the coloured screen that was there before."""
    v=vm(); v.write(1,subprocess.run(["sh",HERE+"/colors.sh"],stdout=subprocess.PIPE).stdout); before=v.shot(); bad=0
    for argv,q in ((["less",HERE+"/run.py"],b"q"),(["vim","-u",SETUP+"/vimrc","-i","NONE","-n","-R",HERE+"/vm.py"],b":q!\r"),(["python3","-c",CURSES,"x"],b"q")):
        p,fd=start(argv); v.write(1,read(fd,1)); inside=v.shot(); os.write(fd,q); v.write(1,read(fd,1)+b"\x1b[?25l"); os.waitpid(p,0); after=v.shot()
        shown=ImageChops.difference(inside,before).getbbox() is not None; row=(0,0,before.width,32*14)
        ok=shown and ImageChops.difference(after.crop(row),before.crop(row)).getbbox() is None; bad+=not ok
        print("ok  " if ok else "FAIL",argv[0],"restores the screen")
        if not ok: stack([before,inside,after],"restore-"+argv[0])
    print("kernel messages:",v.close()[0]); return bad
if __name__=="__main__":
    os.makedirs(SHOTS,exist_ok=True); subprocess.run(["tic","-x","-o",TI,SETUP+"/linux-truecolor.ti"],check=True,stderr=subprocess.DEVNULL)
    sys.exit(sum(bool({"chart":chart,"term":term,"vim":vim,"tmux":tmux,"restore":restore}[a]()) for a in sys.argv[1:] or ["restore"]))
