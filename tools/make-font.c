// SPDX-License-Identifier: GPL-2.0
// Make a console font with more than 512 glyphs, for a kernel with CONFIG_FB_GLYPH_21BIT.
// A PSF2 font is kept as it is; characters that it lacks are drawn from outline fonts.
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
	add(&table, &ntable, p, e - p);
	while (p < e) { // what the font has already; sequences (after 0xfe) don't count
		uint32_t c = *p++; int k = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : c >= 0xc0 ? 1 : 0;
		if (c >= 0xfe) { seq = c == 0xfe; continue; }
		if (k) c &= 0x3f >> k;
		while (k-- && p < e) c = c << 6 | (*p++ & 63);
		if (!seq && c < 0x110000) have[c / 8] |= 1 << c % 8;
	}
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

int main(int argc, char **argv)
{
	FT_Library lib; FILE *out; setlocale(LC_CTYPE, "C.UTF-8");
	if (argc < 4 || FT_Init_FreeType(&lib)) die("usage: make-font BASE.psf[.gz] OUT.psf text:FONT|icon:FONT...", "");
	read_base(argv[1]); printf("%6u from %s\n", h.length, argv[1]);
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
	h.headersize = sizeof(h);
	if (!(out = fopen(argv[2], "wb")) || fwrite(&h, sizeof(h), 1, out) != 1 || fwrite(bits, nbits, 1, out) != 1 || fwrite(table, ntable, 1, out) != 1 || fclose(out)) die("can't write", argv[2]);
	printf("%6u glyphs in %s, %zu KB\n", h.length, argv[2], (sizeof(h) + nbits + ntable) / 1024);
	free(bits); free(table); FT_Done_FreeType(lib); return 0;
}
