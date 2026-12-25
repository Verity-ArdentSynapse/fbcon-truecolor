#!/bin/sh
# Break the patch in several ways, one kernel each. "run.sh mutant" must then FAIL for every one of them.
set -e
P=$(cd "$(dirname "$0")/.." && pwd); W=$P/work; L=$W/linux-mut
F=drivers/video/fbdev/core/fbcon.c; V=drivers/tty/vt/vt.c
[ -e $L ] || cp -a --reflink=auto $W/linux $L
mut() { # name file from to
	cp $W/linux/$F $L/$F; cp $W/linux/$V $L/$V; python3 -I - "$L/$2" "$3" "$4" <<'PY'
import sys; p,a,b=sys.argv[1:]; s=open(p).read(); assert s.count(a)==1,(s.count(a),a); open(p,'w').write(s.replace(a,b))
PY
	$P/tools/build-vm.sh mut 8; mv $W/bzImage-mut $W/bzImage-$1; }
mut m1 $F "(!rgb || vc_rgb_equal(rgb_s, rgb_d))" "true"
mut m2 $V "	vc_rgb_erase(vc, start + offset, count);
" ""
mut m3 $V "	vc_rgb_move(vc, dst, src, (rows - nr) * vc->vc_cols);
" ""
mut m4 $V "			    !vc_rgb_same(vc, q, p)) {" "			    false) {"
