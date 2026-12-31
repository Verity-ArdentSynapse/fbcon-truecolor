#!/bin/sh
# Test install.sh without root and without changing the system. Usage: install.sh KERNEL_SOURCE   (unpatched, only read)
# It works on a copy of the files that the patches change. One line per case; the logs are kept if one fails.
P=$(cd "$(dirname "$0")/../.." && pwd); K=${1:?usage: install.sh KERNEL_SOURCE}; T=$(mktemp -d); bad=0
mkdir "$T/src"
(cd "$K" && for f in scripts/config $(sed -n 's,^+++ b/,,p' "$P"/patches/fbcon*.patch "$P/patches/glyph21.patch" | sort -u); do
	[ ! -f "$f" ] || { mkdir -p "$T/src/${f%/*}"; cp "$f" "$T/src/$f"; }; done) 2>/dev/null
cp "$K/Makefile" "$T/src/"; cp -R "$T/src" "$T/orig"
result() { if [ "$2" = 0 ]; then echo "ok   $1"; else echo "FAIL $1 (log: $T/$1.log)"; bad=1; fi; }
run() { # run NAME STEP ANSWERS EXPECTED-EXIT EXPECTED-TEXT
	printf "$3" | DESTDIR=$T/root ${TEST_SH:-sh} "$P/install.sh" --source "$T/src" --work "$T/work" "$2" > "$T/$1.log" 2>&1; rc=$?
	case $rc in $4) ;; *) false;; esac && grep -q "$5" "$T/$1.log"; result "$1" $?
}
same() { diff -r "$T/orig" "$T/src" > "$T/$1.log"; result "$1" $?; }
run colours kernel '1\ny\nn\n' 0 'Patched: '
run colours-again kernel '1\nn\n' 0 'already has fbcon-truecolor.patch'
run swap-to-big kernel '2\ny\nn\n' 0 'and CONFIG_FB_GLYPH_21BIT=y'
run swap-refused kernel '1\nn\n' 1 'nothing was changed'
run take-out remove 'y\ny\n' 0 'Done. Build'
same take-out-complete
sed -i 's/fbcon_/fbXcon_/' "$T/src/drivers/video/fbdev/core/fbcon.c"
run does-not-fit kernel '1\n' 1 "doesn't fit"
cp "$T/orig/drivers/video/fbdev/core/fbcon.c" "$T/src/drivers/video/fbdev/core/fbcon.c"
same does-not-fit-unchanged
v=$T/src/drivers/video/fbdev/core/fbcon.c
sed -i '1i /* moved */' "$v"; run lines-moved kernel '1\nn\n' 1 'only some line numbers differ'
cp "$T/orig/drivers/video/fbdev/core/fbcon.c" "$v"
# another first line of context in the first change
n=$(sed -n '\,^--- a/drivers/video/fbdev/core/fbcon.c,,$ s/^@@ -\([0-9]*\).*/\1/p' "$P/patches/fbcon-truecolor.patch" | head -n 1)
sed -i "${n}s,\$, /* other */," "$v"; run inexact kernel '1\n\n' 1 'Not an exact match'
run inexact-accepted kernel '1\ny\nn\n' 0 'Patched: '
run inexact-out remove 'y\ny\n' 0 'Done. Build'
cp "$T/orig/drivers/video/fbdev/core/fbcon.c" "$v"; same inexact-out-complete
run no-files-listed postcheck '' '[01]' 'has no list of any'
run test-chart-only test '' 2 'Only this chart was shown'
run fonts-listed check '' 0 'Fonts for the console'
run no-answer kernel '' 1 'no answer'
run terminal terminal 'y\n' 0 'Installed /etc/profile.d'
run terminal-again terminal 'y\n' 0 'Installed /etc/profile.d'
echo '# mine' >> "$T/root/etc/profile.d/fbcon-truecolor.sh"
run remove-keeps-changed remove 'y\nn\n' 0 'was changed since, so it stays'
[ -z "$(find "$T/root" -name linux-256color)" ] && [ -f "$T/root/etc/profile.d/fbcon-truecolor.sh" ]; result removed-files $?
[ $bad = 0 ] && rm -r "$T"
exit $bad
