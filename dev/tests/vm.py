"""Start the test VM and talk to the agent in it."""
import ctypes, gzip, io, json, os, re, shutil, socket, struct, subprocess, tempfile, time
from PIL import Image, ImageChops
HERE = os.path.dirname(os.path.abspath(__file__))
KVM = os.access("/dev/kvm", os.R_OK | os.W_OK)
ACCEL = ["-accel", "kvm", "-cpu", "host"] if KVM else ["-accel", "tcg,thread=multi", "-cpu", "max"]  # tcg: slow, not for speed tests
ROOT = os.path.dirname(os.path.dirname(HERE)); WORK = os.path.join(ROOT, "work")

def initrd():
    d = os.path.join(WORK, "initrd"); out = os.path.join(WORK, "initrd.gz")
    src = os.path.join(HERE, "agent.c")
    if os.path.exists(out) and os.path.getmtime(out) > os.path.getmtime(src): return out
    os.makedirs(d, exist_ok=True)
    subprocess.run(["gcc", "-O2", "-static", "-Wall", "-o", d + "/init", src], check=True)
    r = subprocess.run("echo init | cpio -o -H newc --quiet", shell=True, cwd=d, check=True, stdout=subprocess.PIPE)
    tmp = f"{out}.{os.getpid()}"  # several tests may run at once
    with open(tmp, "wb") as f: f.write(gzip.compress(r.stdout))
    os.replace(tmp, out); return out

# KSET=c16 or c32: test the combined patch (dev/tools/build-vm.sh c16-fast ...). "base", "g21..." and "=NAME" stay as they are.
KSET = os.environ.get("KSET", ""); CELL = 4 if KSET == "c32" else 2  # bytes of a cell in vcsa
def image(k):
    if k[0] == "=": k = k[1:]
    elif KSET and k != "base" and k[:3] != "g21": k = KSET + "-" + k
    return os.path.join(WORK, "bzImage-" + k)

def child_setup():
    """Runs in QEMU's process before it starts. The VM must not outlive the test. And no io_uring: since 10.2 QEMU's main thread can miss
    a wake-up and sleep 20 s or more (gitlab.com/qemu-project/qemu/-/issues/4581), so io_uring_setup fails with ENOSYS (seccomp, x86-64)."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl(1, 15)
    # wrong architecture: allow; io_uring_setup (425): ENOSYS (38); everything else: allow
    rules = [(0x20, 0, 0, 4), (0x15, 0, 3, 0xC000003E), (0x20, 0, 0, 0), (0x15, 0, 1, 425), (0x06, 0, 0, 0x00050000 | 38), (0x06, 0, 0, 0x7FFF0000)]
    code = ctypes.create_string_buffer(b"".join(struct.pack("HBBI", *r) for r in rules))
    prog = ctypes.create_string_buffer(struct.pack("HxxxxxxQ", len(rules), ctypes.addressof(code)))
    if libc.prctl(38, 1, 0, 0, 0) or libc.prctl(22, 2, ctypes.c_void_p(ctypes.addressof(prog)), 0, 0):
        raise OSError(ctypes.get_errno(), "seccomp")

class VM:
    def __init__(self, kernel, append="", mem=768, vga=False, res=(1024, 768), serial=0, log="ttyS0"):
        rd = initrd(); self.dir = tempfile.mkdtemp(prefix="vm-", dir=os.environ.get("VMTMP", "/tmp"))
        q, a = self.dir + "/qmp", self.dir + "/agent"; self.log = self.dir + "/console.log"
        self.p = subprocess.Popen(["qemu-system-x86_64", *ACCEL, "-smp", "2", "-m", str(mem),
            "-display", "none", "-nic", "none", *(("-vga", "std") if vga else ("-vga", "none", "-device", f"bochs-display,edid=on,xres={res[0]},yres={res[1]}")),
            "-kernel", image(kernel), "-initrd", rd, "-no-reboot",
            "-append", f"console=tty0 console={log} " + "loglevel=4 panic=-1 consoleblank=0 log_buf_len=4M " + ("nomodeset " if vga else "") + append,
            "-serial", "file:" + self.log, "-chardev", f"socket,id=a,path={a},server=on,wait=off", "-serial", "chardev:a", *(x for i in range(serial) for x in ("-serial", f"file:{self.dir}/tty{i + 2}")),  # ttyS2, ttyS3: what the kernel writes
            "-qmp", f"unix:{q},server=on,wait=off"], stderr=open(self.dir + "/qemu.err", "w"),
            preexec_fn=child_setup)
        self.q = self._conn(q).makefile("rw"); self.q.readline(); self.qmp("qmp_capabilities")
        self.a = self._conn(a); self.a.settimeout(90 if KVM else 240); self.f = self.a.makefile("rb")
        while self.f.readline() != b"READY\n": pass
    def _conn(self, path):
        for _ in range(200):
            try:
                s = socket.socket(socket.AF_UNIX); s.connect(path); return s
            except OSError: time.sleep(0.05)
        raise RuntimeError("no VM: " + open(self.dir + "/qemu.err").read())
    def qmp(self, cmd, **args):
        self.q.write(json.dumps({"execute": cmd, "arguments": args}) + "\n"); self.q.flush()
        while True:
            r = json.loads(self.q.readline())
            if "return" in r: return r["return"]
            if "error" in r: raise RuntimeError(r)
    def cmd(self, name, *a, data=b"", ok=True):
        self.a.sendall(f"{name} {len(data)} {' '.join(map(str, a))}\n".encode() + data)
        l = self.f.readline()
        if not l: raise RuntimeError("VM died:\n" + self.console()[-3000:])
        err, n = map(int, l.split()); d = self.f.read(n)
        if ok and err: raise RuntimeError(f"{name} {a}: {os.strerror(err)}")
        return d if ok else (err, d)
    def write(self, tty, s): self.cmd("write", tty, data=s.encode() if isinstance(s, str) else s)
    def get(self, path): return self.cmd("get", 0, data=path.encode())
    def put(self, path, data, off=0, ok=True): return self.cmd("put", 0, off, data=path.encode() + b"\0" + data, ok=ok)
    def _shot(self):
        p = self.dir + "/s.ppm"; self.qmp("screendump", filename=p); return Image.open(io.BytesIO(open(p, "rb").read())).convert("RGB")
    def shot(self):
        """Screenshot, once the screen stands still for VMSETTLE seconds. 0.04 is enough for a small kernel; one with many debug options needs 0.2."""
        time.sleep(0.06); a = self._shot()
        for _ in range(100):
            time.sleep(float(os.environ.get("VMSETTLE", "0.04"))); b = self._shot()
            if ImageChops.difference(a, b).getbbox() is None: return b
            a = b
        raise RuntimeError("screen doesn't stand still")
    def redraw(self, tty=1, other=9):
        self.cmd("vt", other); self.cmd("vt", tty)
    def console(self): return open(self.log, errors="replace").read()
    def problems(self):
        # dmesg also has the warnings, which loglevel=4 keeps off the consoles. If the VM died there is only the serial log.
        return [l for l in (getattr(self, "dmesg", "") or self.console()).splitlines() if re.search(r"BUG|KASAN|UBSAN|WARNING|Oops|possible (circular|recursive)|inconsistent lock|Call Trace|sleeping function|refcount|Kernel panic|general protection", l)]
    def close(self):
        try: self.dmesg = self.cmd("dmesg").decode(errors="replace")
        except Exception: pass
        try: self.cmd("off"); self.p.wait(10)
        except Exception: self.p.kill(); self.p.wait()
        pr = self.problems(); log = self.console() + "\n==== dmesg\n" + getattr(self, "dmesg", ""); shutil.rmtree(self.dir); return pr, log

def psf512():
    d = gzip.open("/usr/share/consolefonts/ter-v32b.psf.gz").read()
    _, _, hs, _, n, sz, h, w = struct.unpack("<8I", d[:32]); assert (n, h, w, sz) == (512, 32, 16, 64)
    return w, h, n, d[hs:hs + n * sz]

def psfmap():
    """The font's own Unicode table, as setfont loads it. Without it the kernel takes the glyphs for code page 437."""
    d = gzip.open("/usr/share/consolefonts/ter-v32b.psf.gz").read(); _, _, hs, fl, n, sz, _, _ = struct.unpack("<8I", d[:32]); assert fl & 1
    t = d[hs + n * sz:].split(b"\xff")[:n]  # per glyph: characters in UTF-8, then sequences that start with 0xfe
    return b"".join(struct.pack("<2H", ord(c), i) for i, e in enumerate(t) for c in e.split(b"\xfe")[0].decode() if ord(c) < 65536)
