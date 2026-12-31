#!/usr/bin/env python3
"""Play console-test.py in a VM and take an exact picture of every screen: work/shots/page-NN-NAME.png.
Usage: KSET=c32 console-pages.py SETFONT FONT.psf     SETFONT is the patched one.
The programs run on this machine, the VM shows what they print. So this can't test the mouse, switching consoles or
loading fonts: console-test.py does that on a real console, setfont.py in a VM."""
import glob, os, re, subprocess, sys, tempfile, time
import demo
from vm import VM, WORK, HERE
demo.BIG = (33, 120)
STEPS = [(r"skip\] $", b"y\n"), (r"paste: $", b"\n"), (r"Press Enter[^\n]*$|Press Enter now\. $|the screens\. $", b"\n")]


def main(setfont, font):
    vm = VM("fast", res=(1920, 1080)); vm.cmd("vt", 1)
    libs = set(re.findall(r"(/\S+) \(0x", subprocess.run(["ldd", setfont], capture_output=True, text=True).stdout))
    files = {"/setfont": setfont, "/big.psf": font, **{"/ld.so" if "ld-linux" in l else "/" + os.path.basename(l): l for l in libs}}
    for name, path in files.items(): vm.put(name, open(path, "rb").read())
    e = vm.cmd("exec", 1, 0, data=b"".join(x.encode() + b"\0" for x in ("/ld.so", "--library-path", "/", "/setfont", "/big.psf")), ok=False)
    if e[0]: sys.exit(f"setfont in the VM: {e}")
    vm.write(1, "\x1bc")
    for f in glob.glob(demo.SHOTS + "/page-*.png"): os.unlink(f)
    n = 0; page = "start"; inside = ""; seen = ""
    with tempfile.TemporaryDirectory() as d:
        with open(d + "/setfont", "w") as f: f.write("#!/bin/sh\nexit 0\n")  # there is no console to load a font into
        os.chmod(d + "/setfont", 0o755)
        os.environ.update(PATH=d + ":" + os.environ["PATH"], FBCON_TEST_LOG=d + "/log")
        pid, fd = demo.start([sys.executable, HERE + "/console-test.py", "--anyway"]); end = time.time() + 120
        while time.time() < end:
            out = demo.read(fd, .8)
            if not out:
                if os.waitpid(pid, os.WNOHANG)[0]: break
                continue
            vm.write(1, out); text = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\S", "", out.decode(errors="replace")); seen += text
            m = re.findall(r"== (?:\d+\. )?(.*?) ==", text); page = m[-1] if m else page
            n += 1; vm.shot().save(f"{demo.SHOTS}/page-{n:02}-{re.sub('[^a-z0-9]+', '-', (inside or page).lower())}.png")
            if inside == "vim": inside = ""; os.write(fd, b":q!\r"); continue
            if inside == "tmux": inside = ""; os.write(fd, b"\n"); continue
            for pat, answer in STEPS:
                if re.search(pat, text):
                    inside = "vim" if "vim opens" in text else "tmux" if "tmux starts" in text else ""
                    os.write(fd, answer); break
    log = vm.close()[0]; done = "Saved in" in seen
    print(f"{'ok  ' if done and not log else 'FAIL'} {n} pictures in {demo.SHOTS}", "" if done else f"stopped at {page}", log[:3] or "")
    return not done or bool(log)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) == 3 else __doc__)
