#!/bin/sh
# Put a bug into copies of work/linux-combined, build them and check that glyphs.py notices each one.
# 1: software cursor bits in the glyph number. 2: the same for the pointer mask. 3: clear color with bits that 16-bit cells
# don't have. 4: colors looked up as if cells had 16 bits.
cd "$(dirname "$0")/../work" || exit 1
m(){ rm -rf "linux-cm$1"; cp -a --reflink=auto linux-combined "linux-cm$1"; f=linux-cm$1/$2
	python3 -I -c 'import sys; f,a,b=sys.argv[1:]; s=open(f).read(); assert s.count(a)==1,f; open(f,"w").write(s.replace(a,b))' "$f" "$3" "$4" || exit 1; }
m 1 include/linux/console_struct.h '((((c) >> 16) & 0xff) << vc->vc_attr_shift_pos)' '(((c) & 0xff0000) >> 8)'
m 2 drivers/tty/vt/vt.c 'vc->vc_par[0] << vc->vc_attr_shift_pos |' 'vc->vc_par[0] << 8 |'
m 3 drivers/video/fbdev/core/fbcon.c '((c & vc->vc_attr_mask) >>' '(c >>'
m 4 drivers/video/fbdev/core/fbcon.c 'xpos * GLYPH_HW;' 'xpos;'
seq 4 | xargs -P4 -I{} sh ../tools/build-vm.sh cm{} 3 || exit 1
cd ../tests; n=$(KSET=c32 python3 -B glyphs.py mutant | tee /dev/stderr | grep -c '^FAIL mutant')
echo "$n of 4 bugs caught"; [ "$n" = 4 ]
