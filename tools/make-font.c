// SPDX-License-Identifier: GPL-2.0
// Make a console font with more than 512 glyphs, for a kernel with CONFIG_FB_GLYPH_21BIT.
// A PSF2 font is kept as it is; characters that it lacks are drawn from outline fonts,
// box drawing lines from the position and thickness of its own lines.
// Usage: make-font BASE.psf[.gz] OUT.psf MODE:FONT...   The first font that has a character wins. MODE:
//   text: at the size where a normal letter fills the width of the cell, on the baseline of BASE
//   icon: as large as fits in the cell, in the middle
// The result contains parts of all these fonts: their licenses apply to it. See README.md before you share one.
#define _XOPEN_SOURCE 700
#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_OUTLINE_H
#include <locale.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <zlib.h>

struct psf2 { uint32_t magic, version, headersize, flags, length, charsize, height, width; };
static unsigned char have[0x110000 / 8 + 1], *bits, *table;
static size_t nbits, ntable;
static struct psf2 h;
static unsigned int pitch;
// Characters that BASE shows with the glyph of a similar one (a single line for a double one, x for a cross)
static struct { uint32_t c, glyph; } standin[1 << 16];
static size_t nstandin;

static void die(const char *m, const char *a) { fprintf(stderr, "make-font: %s %s\n", m, a); exit(1); }
static void add(unsigned char **p, size_t *n, const void *d, size_t len)
{
	if (!(*p = realloc(*p, *n + len))) die("out of memory", "");
	memcpy(*p + *n, d, len); *n += len;
}
static int utf8(uint32_t c, unsigned char *o)
{
	if (c < 0x80) { o[0] = c; return 1; }
	if (c < 0x800) { o[0] = 0xc0 | c >> 6; o[1] = 0x80 | (c & 63); return 2; }
	if (c < 0x10000) { o[0] = 0xe0 | c >> 12; o[1] = 0x80 | (c >> 6 & 63); o[2] = 0x80 | (c & 63); return 3; }
	o[0] = 0xf0 | c >> 18; o[1] = 0x80 | (c >> 12 & 63); o[2] = 0x80 | (c >> 6 & 63); o[3] = 0x80 | (c & 63); return 4;
}

static void read_base(const char *name)
{
	static unsigned char b[1 << 24]; gzFile f = gzopen(name, "rb"); int n = f ? gzread(f, b, sizeof(b)) : -1;
	if (n < (int)sizeof(h)) die("can't read", name);
	gzclose(f); memcpy(&h, b, sizeof(h)); pitch = (h.width + 7) / 8;
	if (h.magic != 0x864ab572 || !(h.flags & 1) || h.charsize != pitch * h.height ||
	    h.headersize + (uint64_t)h.length * h.charsize > (unsigned int)n) die("not a PSF2 font with a Unicode table:", name);
	add(&bits, &nbits, b + h.headersize, (size_t)h.length * h.charsize);
	unsigned char *p = b + h.headersize + h.length * h.charsize, *e = b + n; int seq = 0;
	uint32_t glyph = 0, low = ~0u; unsigned char u[4], end = 0xff;
	for (unsigned char *q = p, *from = p; q < e; ) { // from: where this glyph's characters begin
		uint32_t c = *q; int k = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : c >= 0xc0 ? 1 : 0;
		if (c == 0xff) { // now the lowest character is known: it keeps the glyph, and so do letters
			unsigned char *seq0 = NULL;
			for (unsigned char *r = from; r < q; ) {
				if (*r == 0xfe) { seq0 = r; break; } // sequences don't count
				c = *r++; k = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : c >= 0xc0 ? 1 : 0; if (k) c &= 0x3f >> k;
				while (k-- && r < q) c = c << 6 | (*r++ & 63);
				if (c >= 0x110000) continue;
				if (c >= 0x2190 && c != low && nstandin < sizeof(standin) / sizeof(*standin)) {
					standin[nstandin].c = c; standin[nstandin++].glyph = glyph; continue; }
				add(&table, &ntable, u, utf8(c, u)); have[c / 8] |= 1 << c % 8;
			}
			if (seq0) add(&table, &ntable, seq0, q - seq0);
			add(&table, &ntable, &end, 1); glyph++; low = ~0u; seq = 0; from = ++q; continue;
		}
		q++; if (c == 0xfe) { seq = 1; continue; }
		if (k) c &= 0x3f >> k;
		while (k-- && q < e) c = c << 6 | (*q++ & 63);
		if (!seq && c < low) low = c;
	}
}
// Stand-ins that no font could replace go back to the glyph they had
static void restore(void)
{
	unsigned char *old = table, u[4]; size_t n = ntable, i = 0, s = 0; uint32_t glyph = 0; int back = 0;
	table = NULL; ntable = 0;
	while (i < n) {
		for (; s < nstandin && standin[s].glyph == glyph; s++) {
			uint32_t c = standin[s].c;
			if (have[c / 8] >> c % 8 & 1) continue;
			add(&table, &ntable, u, utf8(c, u)); have[c / 8] |= 1 << c % 8; back++;
		}
		size_t j = i; while (j < n && old[j] != 0xff) j++;
		add(&table, &ntable, old + i, j - i + 1); i = j + 1; glyph++;
	}
	free(old); printf("%6d characters keep a similar glyph of the base font, %zu got their own\n", back, nstandin - back);
}
// the row below the letter H
static int baseline(void)
{
	unsigned char *g = bits + 'H' * h.charsize; int y = h.height;
	while (y > 0) { for (unsigned int i = 0; i < pitch; i++) if (g[(y - 1) * pitch + i]) return y; y--; }
	return h.height;
}

static int draw(FT_Face f, uint32_t c, int icon, double scale, double block[4])
{
	FT_Outline *o = &f->glyph->outline; FT_BBox b; FT_Matrix m = {0}; double sx = scale, sy = scale, dx = 0, dy;
	double W = h.width * 64, H = h.height * 64, base = (h.height - baseline()) * 64;
	int cell = (c >= 0x2500 && c < 0x25a0 && !icon) || (c >= 0xe0b0 && c <= 0xe0d7);
	unsigned char *g = calloc(1, h.charsize);

	if (!g || FT_Load_Char(f, c, FT_LOAD_NO_SCALE | FT_LOAD_NO_BITMAP) || f->glyph->format != FT_GLYPH_FORMAT_OUTLINE || !o->n_points) { free(g); return 0; }
	FT_Outline_Get_CBox(o, &b); double w = b.xMax - b.xMin, t = b.yMax - b.yMin;
	if (w <= 0 || t <= 0) { free(g); return 0; }
	if (cell) { // lines and separators have to reach the next cell
		double *k = block, own[4] = { b.xMin, b.yMin, b.xMax, b.yMax };
		if (c >= 0xe000) k = own;
		sx = W / (k[2] - k[0]); sy = H / (k[3] - k[1]); dx = -k[0] * sx; dy = -k[1] * sy;
	} else if (icon) {
		sx = sy = fmin(W / w, H * .75 / t); dx = (W - w * sx) / 2 - b.xMin * sx; dy = (H - t * sy) / 2 - b.yMin * sy;
	} else {
		if (w * sx > W) sx = sy = W / w;
		if (t * sy > H) sx = sy = H / t;
		double adv = f->glyph->metrics.horiAdvance * sx; dy = base;
		dx = (W - adv) / 2; // then move it inside the cell
		dx = fmin(fmax(dx, -b.xMin * sx), W - b.xMax * sx);
		dy = fmin(fmax(dy, -b.yMin * sy), H - b.yMax * sy);
	}
	// The points are small numbers without scaling: enlarge first, so that nothing is rounded away.
	m.xx = sx * 65536; m.yy = sy * 65536; FT_Outline_Transform(o, &m); FT_Outline_Translate(o, lround(dx), lround(dy));
	FT_Bitmap bm = { .rows = h.height, .width = h.width, .pitch = pitch, .buffer = g, .pixel_mode = FT_PIXEL_MODE_MONO };
	int ok = !FT_Outline_Get_Bitmap(f->glyph->library, o, &bm), any = 0;
	for (unsigned int i = 0; i < h.charsize; i++) any |= g[i];
	if (ok && any) add(&bits, &nbits, g, h.charsize);
	free(g); return ok && any;
}

// Box drawing characters that BASE lacks get the position and thickness of its own lines, so that they join.
// Each arm has two bits, from the lowest: left, up, right, down. 1 is light, 2 heavy, 3 double. 0: see lines().
static const unsigned char arms[128] = {
	0x11, 0x22, 0x44, 0x88, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x50, 0x60, 0x90, 0xa0,
	0x41, 0x42, 0x81, 0x82, 0x14, 0x24, 0x18, 0x28, 0x05, 0x06, 0x09, 0x0a, 0x54, 0x64, 0x58, 0x94,
	0x98, 0x68, 0xa4, 0xa8, 0x45, 0x46, 0x49, 0x85, 0x89, 0x4a, 0x86, 0x8a, 0x51, 0x52, 0x61, 0x62,
	0x91, 0x92, 0xa1, 0xa2, 0x15, 0x16, 0x25, 0x26, 0x19, 0x1a, 0x29, 0x2a, 0x55, 0x56, 0x65, 0x66,
	0x59, 0x95, 0x99, 0x5a, 0x69, 0x96, 0xa5, 0x6a, 0xa6, 0x9a, 0xa9, 0xaa, 0x00, 0x00, 0x00, 0x00,
	0x33, 0xcc, 0x70, 0xd0, 0xf0, 0x43, 0xc1, 0xc3, 0x34, 0x1c, 0x3c, 0x07, 0x0d, 0x0f, 0x74, 0xdc,
	0xfc, 0x47, 0xcd, 0xcf, 0x73, 0xd1, 0xf3, 0x37, 0x1d, 0x3f, 0x77, 0xdd, 0xff, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x01, 0x04, 0x10, 0x40, 0x02, 0x08, 0x20, 0x80, 0x21, 0x84, 0x12, 0x48,
};
static void box(unsigned char *g, int x0, int y0, int x1, int y1, int on) // x1 and y1 are included
{
	for (int y = y0 < 0 ? 0 : y0; y <= y1 && y < (int)h.height; y++)
		for (int x = x0 < 0 ? 0 : x0; x <= x1 && x < (int)h.width; x++)
			if (on) g[y * pitch + x / 8] |= 0x80 >> x % 8; else g[y * pitch + x / 8] &= ~(0x80 >> x % 8);
}
static int glyph_of(uint32_t c) // the first glyph in BASE's table for a character
{
	unsigned char u[4]; int k = utf8(c, u), n = 0, seq = 0;
	for (size_t i = 0; i < ntable; i++) {
		if (table[i] == 0xff) { n++; seq = 0; }
		else if (table[i] == 0xfe) seq = 1;
		else if (!seq && i + k <= ntable && !memcmp(table + i, u, k)) return n;
	}
	return -1;
}
// p[0], p[1]: first and last pixel of the light line across the cell's edge
static int measure(uint32_t c, int vertical, int p[2])
{
	int n = glyph_of(c), size = vertical ? h.width : h.height; p[0] = -1;
	if (n < 0) return 0;
	for (int i = 0; i < size; i++) {
		int x = vertical ? i : 0, y = vertical ? 0 : i;
		if (bits[n * h.charsize + y * pitch + x / 8] >> (7 - x % 8) & 1) { if (p[0] < 0) p[0] = i; p[1] = i; }
	}
	return p[0] > 0 && p[1] < size - 1;
}
// p[0..3]: first and last pixel of a double line and of the gap in it. From BASE's own cross if it has one.
static void measure_double(int vertical, const int light[2], int p[4])
{
	int t = light[1] - light[0] + 1, s = t > 2 ? t - 1 : 1, n = glyph_of(0x256c), q[2];
	p[0] = light[0] - s; p[1] = light[1] + s; p[2] = light[0]; p[3] = light[1];
	if (n < 0 || !measure(0x256c, vertical, q)) return;
	int a = 0, b = -1;
	for (int i = q[0]; i <= q[1]; i++) {
		int x = vertical ? i : 0, y = vertical ? 0 : i;
		if (!(bits[n * h.charsize + y * pitch + x / 8] >> (7 - x % 8) & 1)) { if (b < 0) a = i; b = i; }
	}
	if (b >= 0) { p[0] = q[0]; p[1] = q[1]; p[2] = a; p[3] = b; }
}
static int line_glyph(unsigned char *g, uint32_t c, const int v[2], const int z[2], const int dbv[4], const int dbz[4])
{
	int W = h.width - 1, H = h.height - 1, a = arms[c - 0x2500], l = a & 3, u = a >> 2 & 3, r = a >> 4 & 3, d = a >> 6;
	int t = v[1] - v[0] + 1;

	if (c >= 0x256d && c <= 0x2570) { // round corners: a quarter circle, then straight on
		int right = c == 0x256d || c == 0x2570, down = c <= 0x256e;
		double mx = (v[0] + v[1] + 1) / 2., my = (z[0] + z[1] + 1) / 2., R = fmin(fmin(mx, W + 1 - mx), fmin(my, H + 1 - my));
		double cx = right ? mx + R : mx - R, cy = down ? my + R : my - R;
		for (int y = 0; y <= H; y++) for (int x = 0; x <= W; x++) {
			double px = x + .5 - cx, py = y + .5 - cy; int bx = right ? px < 0 : px > 0, by = down ? py < 0 : py > 0;
			int on = bx && by ? fabs(hypot(px, py) - R) <= t / 2. : bx ? x >= v[0] && x <= v[1] : by ? y >= z[0] && y <= z[1] : 0;
			if (on) box(g, x, y, x, y, 1);
		}
		return 1;
	}
	if ((c >= 0x2504 && c <= 0x250b) || (c >= 0x254c && c <= 0x254f)) { // dashes
		int n = c >= 0x254c ? 2 : c < 0x2508 ? 3 : 4, e = c & 1, vert = c >= 0x254c ? c >= 0x254e : c >> 1 & 1, size = vert ? H + 1 : W + 1;
		for (int i = 0; i < size; i++) {
			if (i * n % size >= size * 2 / 3) continue;
			if (vert) box(g, v[0] - e, i, v[1] + e, i, 1); else box(g, i, z[0] - e, i, z[1] + e, 1);
		}
		return 1;
	}
	if (!a) return 0; // diagonals: from the outline fonts
	if (l < 3 && u < 3 && r < 3 && d < 3) { // light and heavy: each arm goes through the lines that it meets
		int ev = u > 1 || d > 1, ez = l > 1 || r > 1, x0 = v[0] - ev, x1 = v[1] + ev, y0 = z[0] - ez, y1 = z[1] + ez;
		if (!u && !d) { x1 = W / 2; x0 = x1 + 1; }
		if (!l && !r) { y1 = H / 2; y0 = y1 + 1; }
		if (l) box(g, 0, z[0] - (l > 1), x1, z[1] + (l > 1), 1);
		if (r) box(g, x0, z[0] - (r > 1), W, z[1] + (r > 1), 1);
		if (u) box(g, v[0] - (u > 1), 0, v[1] + (u > 1), y1, 1);
		if (d) box(g, v[0] - (d > 1), y0, v[1] + (d > 1), H, 1);
		return 1;
	}
	// double: a wide line, then the gap is cut out. A light line ends at the first line that it meets.
	int dz = l == 3 || r == 3, dv = u == 3 || d == 3, V0 = dbv[0], V1 = dbv[1], Z0 = dbz[0], Z1 = dbz[1];
	if (dz) box(g, l ? 0 : dv ? V0 : v[0], Z0, r ? W : dv ? V1 : v[1], Z1, 1);
	if (dv) box(g, V0, u ? 0 : dz ? Z0 : z[0], V1, d ? H : dz ? Z1 : z[1], 1);
	if (dz) box(g, l ? 0 : dbv[2], dbz[2], r ? W : dbv[3], dbz[3], 0);
	if (dv) box(g, dbv[2], u ? 0 : dbz[2], dbv[3], d ? H : dbz[3], 0);
	if (!dz && (l || r)) box(g, l ? 0 : u && d ? V1 : V0, z[0], r ? W : u && d ? V0 : V1, z[1], 1);
	if (!dv && (u || d)) box(g, v[0], u ? 0 : l && r ? Z1 : Z0, v[1], d ? H : l && r ? Z0 : Z1, 1);
	return 1;
}
static void lines(void)
{
	int v[2], z[2], dbv[4], dbz[4], n = 0, off = 0; unsigned char u[5], *g = malloc(h.charsize);
	if (!g || !measure(0x2502, 1, v) || !measure(0x2500, 0, z)) { free(g); return; }
	measure_double(1, v, dbv); measure_double(0, z, dbz);
	for (uint32_t c = 0x2500; c < 0x2580; c++) {
		int old = glyph_of(c); memset(g, 0, h.charsize);
		if (!line_glyph(g, c, v, z, dbv, dbz)) continue;
		if (old >= 0) { off += !!memcmp(g, bits + old * h.charsize, h.charsize); continue; }
		add(&bits, &nbits, g, h.charsize); int k = utf8(c, u); u[k++] = 0xff; add(&table, &ntable, u, k);
		have[c / 8] |= 1 << c % 8; h.length++; n++;
	}
	free(g); printf("%6d lines drawn like the font's own (%d of its own differ from this method)\n", n, off);
}

int main(int argc, char **argv)
{
	FT_Library lib; FILE *out; setlocale(LC_CTYPE, "C.UTF-8");
	if (argc < 4 || FT_Init_FreeType(&lib)) die("usage: make-font BASE.psf[.gz] OUT.psf text:FONT|icon:FONT...", "");
	read_base(argv[1]); printf("%6u from %s\n", h.length, argv[1]); lines();
	for (int i = 3; i < argc; i++) {
		FT_Face f; int icon = !strncmp(argv[i], "icon:", 5), n = 0; FT_UInt gi; double block[4] = { 0, 0, 1, 1 }; FT_BBox b;
		if ((!icon && strncmp(argv[i], "text:", 5)) || FT_New_Face(lib, argv[i] + 5, 0, &f)) die("can't open", argv[i]);
		if (FT_Load_Char(f, 'n', FT_LOAD_NO_SCALE) || !FT_Get_Char_Index(f, 'n')) f->glyph->metrics.horiAdvance = f->units_per_EM * 6 / 10;
		double scale = h.width * 64. / f->glyph->metrics.horiAdvance;
		if (FT_Get_Char_Index(f, 0x2588) && !FT_Load_Char(f, 0x2588, FT_LOAD_NO_SCALE)) { FT_Outline_Get_CBox(&f->glyph->outline, &b); block[0] = b.xMin; block[1] = b.yMin; block[2] = b.xMax; block[3] = b.yMax; }
		for (FT_ULong c = FT_Get_First_Char(f, &gi); gi; c = FT_Get_Next_Char(f, c, &gi)) {
			int pua = (c >= 0xe000 && c < 0xf900) || c >= 0xf0000; unsigned char u[5];
			// private characters only from icon fonts; no control or combining characters
			if (c < 0xa0 || c >= 0x110000 || have[c / 8] >> c % 8 & 1 || (pua ? !icon : wcwidth(c) < 1)) continue;
			if (!draw(f, c, icon, scale, block)) continue;
			int k = utf8(c, u); u[k++] = 0xff; add(&table, &ntable, u, k); have[c / 8] |= 1 << c % 8; h.length++; n++;
		}
		printf("%6d from %s\n", n, argv[i] + 5); FT_Done_Face(f);
	}
	restore(); h.headersize = sizeof(h);
	if (!(out = fopen(argv[2], "wb")) || fwrite(&h, sizeof(h), 1, out) != 1 || fwrite(bits, nbits, 1, out) != 1 || fwrite(table, ntable, 1, out) != 1 || fclose(out)) die("can't write", argv[2]);
	printf("%6u glyphs in %s, %zu KB\n", h.length, argv[2], (sizeof(h) + nbits + ntable) / 1024);
	free(bits); free(table); FT_Done_FreeType(lib); return 0;
}
