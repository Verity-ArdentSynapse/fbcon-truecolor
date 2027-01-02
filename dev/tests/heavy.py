"""Lets test runners take turns with other heavy work on this PC (builds, other test suites): one lock file in $XDG_RUNTIME_DIR."""
import fcntl, os
def lock():
    """Held until the process ends. At once if it is held already by what started us: a runner, suite-gate or flock."""
    path=os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp","agent-heavy.lock")
    if os.environ.get("AGENT_HEAVY"): return
    os.environ["AGENT_HEAVY"]="held"
    for fd in os.listdir("/proc/self/fd"): # flock(1) hands its open file down
        try:
            if os.path.samefile(f"/proc/self/fd/{fd}",path): fcntl.flock(int(fd),fcntl.LOCK_EX|fcntl.LOCK_NB); return
        except OSError: pass
    global held; held=open(path,"a")
    try: fcntl.flock(held,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError: print("waiting for other heavy work on this PC",flush=True); fcntl.flock(held,fcntl.LOCK_EX)
