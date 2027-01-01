// Runs as init in the test VM. Takes commands on ttyS1, see vm.py.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/kd.h>
#include <linux/tiocl.h>
#include <linux/vt.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/klog.h>
#include <sys/wait.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

// From the 21-bit glyph series, not in the installed headers
struct unipair21 { unsigned int unicode, fontpos; };
struct unimapdesc21 { unsigned int entry_ct; struct unipair21 *entries; };
#define GIO_UNIMAP21 0x4B6E
#define PIO_UNIMAP21 0x4B6F

static int ctl;
static unsigned char buf[1 << 23];

static void rd(void *p, size_t n)
{
	while (n) {
		ssize_t r = read(ctl, p, n);
		if (r > 0) { p = (char *)p + r; n -= r; }
	}
}
static void wr(const void *p, size_t n)
{
	while (n) {
		ssize_t r = write(ctl, p, n);
		if (r > 0) { p = (const char *)p + r; n -= r; }
	}
}
static void reply(int err, const void *p, size_t n)
{
	char h[32];
	int l = snprintf(h, sizeof h, "%d %zu\n", err, n);
	wr(h, l); wr(p, n);
}
static int tty(int n)
{
	char s[32];
	snprintf(s, sizeof s, "/dev/tty%d", n);
	return open(s, O_RDWR | O_NOCTTY);
}
static int all(int fd, const void *p, size_t n)
{
	while (n) {
		ssize_t r = write(fd, p, n);
		if (r < 0) return errno;
		p = (const char *)p + r; n -= r;
	}
	return 0;
}
static double now(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec / 1e9;
}

int main(void)
{
	int fds[64];
	memset(fds, -1, sizeof fds);
	mkdir("/proc", 0755); mkdir("/sys", 0755); mkdir("/dev", 0755);
	mount("proc", "/proc", "proc", 0, 0);
	mount("sys", "/sys", "sysfs", 0, 0);
	mount("dev", "/dev", "devtmpfs", 0, 0);
	mount("dbg", "/sys/kernel/debug", "debugfs", 0, 0);
	ctl = open("/dev/ttyS1", O_RDWR | O_NOCTTY);
	struct termios t;
	tcgetattr(ctl, &t); cfmakeraw(&t); cfsetspeed(&t, B115200); tcsetattr(ctl, TCSANOW, &t);
	wr("READY\n", 6);
	for (;;) {
		char line[256]; int i = 0; char c;
		do { rd(&c, 1); line[i++] = c; } while (c != '\n' && i < 255);
		line[i - 1] = 0;
		char cmd[16]; int a[6] = {0}, len = 0, err = 0;
		sscanf(line, "%15s %d %d %d %d %d %d %d", cmd, &len, a, a + 1, a + 2, a + 3, a + 4, a + 5);
		if (len > (int)sizeof buf - 1) len = sizeof buf - 1;
		if (len >= sizeof(buf)) _exit(1);
		rd(buf, len); buf[len] = 0;
		int fd = -1;
		// commands with a tty number in a[0]; the tty stays open
		if (a[0] > 0 && a[0] < 64) { if (fds[a[0]] < 0) fds[a[0]] = tty(a[0]); fd = fds[a[0]]; }
		errno = 0;
		if (!strcmp(cmd, "write")) { reply(all(fd, buf, len), 0, 0);
		} else if (!strcmp(cmd, "bench")) { // a[1] repetitions
			double s = now();
			for (i = 0; i < a[1] && !err; i++) err = all(fd, buf, len);
			char o[32]; int l = snprintf(o, 32, "%.4f", now() - s); reply(err, o, l);
		} else if (!strcmp(cmd, "vt")) {
			if (ioctl(fd, VT_ACTIVATE, a[0]) || ioctl(fd, VT_WAITACTIVE, a[0])) err = errno;
			reply(err, 0, 0);
		} else if (!strcmp(cmd, "dealloc")) {
			close(fd); fds[a[0]] = -1; int f = tty(63); if (ioctl(f, VT_DISALLOCATE, a[0])) err = errno; close(f); reply(err, 0, 0);
		} else if (!strcmp(cmd, "font")) { // payload: glyphs, a: tty w h count
			struct console_font_op op = { .op = KD_FONT_OP_SET, .width = a[1], .height = a[2], .charcount = a[3], .data = buf };
			if (ioctl(fd, KDFONTOP, &op)) err = errno;
			reply(err, 0, 0);
		} else if (!strcmp(cmd, "unimap")) { // payload: pairs of u16, Unicode and glyph
			struct unimapinit ui = {0}; struct unimapdesc ud = { len / 4, (void *)buf };
			if (ioctl(fd, PIO_UNIMAPCLR, &ui) || ioctl(fd, PIO_UNIMAP, &ud)) err = errno;
			reply(err, 0, 0);
		} else if (!strcmp(cmd, "bigfont")) { // payload: glyphs from number a[4] on, a: tty w h count first. The others show their number
			int bpr = (a[1] + 7) / 8, sz = bpr * 32; unsigned char *f = calloc(a[3], sz);
			struct console_font_op op = { .op = KD_FONT_OP_SET, .width = a[1], .height = a[2], .charcount = a[3], .data = f };
			for (int g = 0; f && g < a[3]; g++) for (int b = 0; b < 3 && g != 32; b++) f[g * sz + (4 * b + 2) * bpr] = f[g * sz + (4 * b + 3) * bpr] = g >> 8 * b;
			if (!f || (long)a[4] * sz + len > (long)a[3] * sz) err = EINVAL;
			else { memcpy(f + (long)a[4] * sz, buf, len); if (ioctl(fd, KDFONTOP, &op)) err = errno; }
			free(f); reply(err, 0, 0);
		} else if (!strcmp(cmd, "scrnmap") || !strcmp(cmd, "getscrnmap")) { // payload or reply: 256 u16
			int get = cmd[0] == 'g'; if (ioctl(fd, get ? GIO_UNISCRNMAP : PIO_UNISCRNMAP, buf)) err = errno;
			reply(err, buf, get && !err ? 512 : 0);
		} else if (!strcmp(cmd, "getfont")) { // a: tty w h; replies the glyphs, 32 rows each
			struct console_font_op o = { .op = KD_FONT_OP_GET, .width = 32, .height = 32, .charcount = 512, .data = buf };
			if (ioctl(fd, KDFONTOP, &o)) err = errno;
			reply(err, buf, err ? 0 : (o.width + 7) / 8 * 32 * o.charcount);
		} else if (!strcmp(cmd, "unimap21")) { // payload: pairs of u32, Unicode and glyph
			struct unimapinit ui = {0}; struct unimapdesc21 ud = { len / 8, (void *)buf };
			if (ioctl(fd, PIO_UNIMAPCLR, &ui) || ioctl(fd, PIO_UNIMAP21, &ud)) err = errno;
			reply(err, 0, 0);
		} else if (!strcmp(cmd, "getmap")) { // a[1]: room for this many pairs of u16; replies them also with an error
			struct unimapdesc ud = { a[1], (void *)buf }; memset(buf, 0xee, a[1] * 4);
			if (ioctl(fd, GIO_UNIMAP, &ud)) err = errno;
			reply(err, buf, a[1] * 4);
		} else if (!strcmp(cmd, "getmap21")) { // a[1]: room for this many pairs
			struct unimapdesc21 ud = { a[1], (void *)buf };
			if (ioctl(fd, GIO_UNIMAP21, &ud)) err = errno;
			reply(err, buf, err ? 0 : ud.entry_ct * 8);
		} else if (!strcmp(cmd, "resize")) {
			struct vt_sizes s = { .v_rows = a[1], .v_cols = a[2] };
			if (ioctl(fd, VT_RESIZE, &s)) err = errno;
			reply(err, 0, 0);
		} else if (!strcmp(cmd, "sel")) { // a: tty xs ys xe ye mode
			struct { char pad, type; struct tiocl_selection s; } __attribute__((packed)) q =
				{ 0, TIOCL_SETSEL, { a[1], a[2], a[3], a[4], a[5] } };
			if (ioctl(fd, TIOCLINUX, &q.type)) err = errno;
			reply(err, 0, 0);
		} else if (!strcmp(cmd, "tioc")) { // a: tty subcode [arg]
			char q[2] = { a[1], a[2] };
			if (ioctl(fd, TIOCLINUX, q) < 0) err = errno;
			reply(err, 0, 0);
		} else if (!strcmp(cmd, "mode")) {
			if (ioctl(fd, KDSETMODE, a[1])) err = errno;
			reply(err, 0, 0);
		} else if (!strcmp(cmd, "get")) { // payload: path
			int f = open((char *)buf, O_RDONLY); ssize_t n = 0, r;
			if (f < 0) err = errno;
			else { while ((r = read(f, buf + n, sizeof buf - n)) > 0) n += r; if (r < 0) err = errno; close(f); }
			reply(err, buf, n);
		} else if (!strcmp(cmd, "noecho")) { // typed keys don't appear on the tty
			struct termios t; tcgetattr(fd, &t); t.c_lflag &= ~(ECHO | ECHONL); reply(tcsetattr(fd, TCSANOW, &t), 0, 0);
		} else if (!strcmp(cmd, "soft")) { // what Speakup says to /dev/softsynth; payload: path, a[1]: size of each read. Stays open
			static int f = -1; ssize_t n = 0, r = 0;
			if (f < 0) f = open((char *)buf, O_RDONLY | O_NONBLOCK);
			if (f < 0) err = errno;
			else { while (n + a[1] <= (int)sizeof buf && (r = read(f, buf + n, a[1])) > 0) n += r; if (r < 0 && errno != EAGAIN) err = errno; }
			reply(err, buf, n);
		} else if (!strcmp(cmd, "put")) { // payload: path NUL data, a[1]: offset
			char *p = (char *)buf; size_t l = strlen(p) + 1; int f = open(p, O_WRONLY | (p[0] == '/' && !strrchr(p + 1, '/') ? O_CREAT : 0), 0755); // new files only in /
			if (f < 0) err = errno;
			else { if (a[1]) lseek(f, a[1], SEEK_SET); if (write(f, buf + l, len - l) < 0) err = errno; close(f); }
			reply(err, 0, 0);
		} else if (!strcmp(cmd, "exec")) { // a: tty; payload: program NUL arguments NUL; replies its output, error: exit status
			char *v[16], *p = (char *)buf; int n = 0, st = 0, o = open("/out", O_RDWR | O_CREAT | O_TRUNC, 0600);
			for (buf[len] = 0; p < (char *)buf + len && n < 15; p += strlen(p) + 1) v[n++] = p;
			v[n] = 0; pid_t c = fork();
			if (!c) { dup2(fd, 0); dup2(a[1] ? fd : o, 1); dup2(o, 2); execv(v[0], v); _exit(127); }
			waitpid(c, &st, 0); err = WIFEXITED(st) ? WEXITSTATUS(st) : 255;
			lseek(o, 0, SEEK_SET); ssize_t l = read(o, buf, 65536); close(o); reply(err, buf, l < 0 ? 0 : l);
		} else if (!strcmp(cmd, "fail")) { // a[1]: make allocations of this process fail or not
			static int f = -1; if (f < 0) f = open("/proc/self/make-it-fail", O_WRONLY);
			err = pwrite(f, a[1] ? "1" : "0", 1, 0) == 1 ? 0 : errno;
			reply(err, 0, 0);
		} else if (!strcmp(cmd, "flood")) { // child: a[1] kernel messages
			if (!fork()) {
				int f = open("/dev/kmsg", O_WRONLY); char s[64];
				for (i = 0; i < a[1]; i++) { int l = snprintf(s, 64, "<1>flood %d xxxxxxxxxxxxxxxxxxxxxxxx", i); if (write(f, s, l) < 0) break; }
				_exit(0);
			}
			reply(0, 0, 0);
		} else if (!strcmp(cmd, "dmesg")) { // all kernel messages, whatever the log level
			int n = klogctl(3, (char *)buf, sizeof buf); reply(n < 0 ? errno : 0, buf, n < 0 ? 0 : n);
		} else if (!strcmp(cmd, "off")) { reply(0, 0, 0); sync(); reboot(RB_POWER_OFF);
		} else reply(ENOSYS, 0, 0);
	}
}
