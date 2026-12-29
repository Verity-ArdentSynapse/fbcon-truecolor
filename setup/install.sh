#!/bin/sh
# Install the system part of the console setup. Run as root. ROOT=dir for a trial run.
set -e
cd "$(dirname "$(readlink -f "$0")")"
tic -x -o "$ROOT/usr/share/terminfo" linux-truecolor.ti
install -m644 fbcon-truecolor.sh "$ROOT/etc/profile.d/fbcon-truecolor.sh"
# Modus Vivendi with a black background, from the first boot message on, for the two lines of the
# current kernel. Replaces a palette that is already there.
f=$ROOT/boot/refind_linux.conf
[ -e "$f.before-palette" ] || cp -p "$f" "$f.before-palette"
p=$(awk 'BEGIN{split("red grn blu",n)} {printf " vt.default_%s=%s",n[NR],$0}' modus-vivendi.vtrgb)
sed -i "/^\"Gentoo\"\|^\"Gentoo (lazy preemption)\"/{s/ vt\.default_[a-z]*=[0-9,]*//g;s/\"[[:space:]]*\$/$p\"/}" "$f"
echo "changed boot lines: $(grep -c 'vt.default_red' "$f") (expected 2)"
