// Console ioctls for gaps.py. No libc, so that the 32-bit build needs none: the same source is built for 32 and 64 bits and
// both must print the same. The tty is stdin. Input comes from /in. Prints: errno, fields that came back, hash of the buffer.
typedef unsigned int u32;
typedef unsigned long ul;
#ifdef __i386__
enum { READ = 3, WRITE = 4, OPEN = 5, IOCTL = 54, EXIT = 1 };
asm(".globl _start\n_start: mov %esp,%eax\nand $-16,%esp\nsub $12,%esp\npush %eax\ncall start");
static long sys(long n, ul a, ul b, ul c)
{
	long r;
	asm volatile("int $0x80" : "=a"(r) : "a"(n), "b"(a), "c"(b), "d"(c) : "memory");
	return r;
}
#else
enum { READ = 0, WRITE = 1, OPEN = 2, IOCTL = 16, EXIT = 60 };
asm(".globl _start\n_start: mov %rsp,%rdi\nand $-16,%rsp\ncall start");
static long sys(long n, ul a, ul b, ul c)
{
	long r;
	asm volatile("syscall" : "=a"(r) : "a"(n), "D"(a), "S"(b), "d"(c) : "rcx", "r11", "memory");
	return r;
}
#endif
#define ioc(fd, cmd, p) (-sys(IOCTL, fd, cmd, (ul)(p)))

static unsigned char buf[1 << 21];

static void num(ul v, char end)
{
	char s[24]; int i = 24;
	s[--i] = end;
	do s[--i] = '0' + v % 10; while (v /= 10);
	sys(WRITE, 1, (ul)(s + i), 24 - i);
}
static ul arg(const char *s)
{
	ul v = 0;
	while (*s) v = v * 10 + *s++ - '0';
	return v;
}
static u32 hash(ul n)
{
	u32 h = 2166136261u;
	for (ul i = 0; i < n; i++) h = (h ^ buf[i]) * 16777619u;
	return h;
}

__attribute__((used)) void start(ul *sp)
{
	char **v = (char **)(sp + 1); ul a[8] = {0}; long e = 0;
	for (ul i = 2; i < sp[0] && i < 10; i++) a[i - 2] = arg(v[i]);
	if (v[1][0] == 'm') { // map: command, entries, bytes of /in, bytes to hash, 1: bad pointer
		struct { u32 ct; void *p; } d = { a[1], a[4] ? (void *)16 : buf };
		long f = sys(OPEN, (ul)"/in", 0, 0);
		for (ul n = 0; n < a[2];) { long r = sys(READ, f, (ul)buf + n, a[2] - n); if (r <= 0) break; n += r; }
		e = ioc(0, a[0], &d); num(e, ' '); num(d.ct, ' '); num(hash(a[3]), '\n');
	} else if (v[1][0] == 'c') { // clear the map
		unsigned short adv[3] = {0};
		num(ioc(0, 0x4B68, adv), '\n');
	} else if (v[1][0] == 'f') { // font: op, width, height, count, bytes of /in, bytes to hash, 1: no buffer
		struct { u32 op, flags, w, h, n; void *p; } o = { a[0], 0, a[1], a[2], a[3], a[6] ? 0 : buf };
		long f = sys(OPEN, (ul)"/in", 0, 0);
		for (ul n = 0; n < a[4];) { long r = sys(READ, f, (ul)buf + n, a[4] - n); if (r <= 0) break; n += r; }
		e = ioc(0, 0x4B72, &o); num(e, ' '); num(o.w, ' '); num(o.h, ' '); num(o.n, ' '); num(hash(a[5]), '\n');
	} else if (v[1][0] == 'p') { // paste the selection into the tty and print what a program reads there
		u32 t[16], old[16]; char c = 3;
		e = ioc(0, 0x5401, t); e = ioc(0, 0x5401, old);
		t[0] = 0; t[3] = 0; ((char *)t)[17 + 5] = 0; ((char *)t)[17 + 6] = 0; // raw, no waiting: the paste is there when the call returns
		e = ioc(0, 0x5402, t); e = ioc(0, 0x541C, &c);
		for (long r; (r = sys(READ, 0, (ul)buf, 4096)) > 0;) sys(WRITE, 1, (ul)buf, r);
		if (ioc(0, 0x5402, old)) e = 1;
	} else if (v[1][0] == 'h') { // hash of the first a[0] bytes of framebuffer 0, much faster than sending them out
		long f = sys(OPEN, (ul)"/dev/fb0", 0, 0); ul n = 0;
		for (long r; n < a[0] && (r = sys(READ, f, (ul)buf + n, a[0] - n)) > 0;) n += r;
		num(n, ' '); num(hash(n), '\n');
	} else if (v[1][0] == 'b') { // framebuffer 0: bits per pixel
		u32 var[40]; long f = sys(OPEN, (ul)"/dev/fb0", 2, 0);
		e = ioc(f, 0x4600, var); var[6] = a[0]; var[7] = 0; var[21] = 128 | 64; // now, force, all consoles
		if (!e) e = ioc(f, 0x4601, var);
		num(e, ' '); num(var[0], ' '); num(var[1], ' '); num(var[6], '\n');
	}
	sys(EXIT, e & 127, 0, 0);
}
