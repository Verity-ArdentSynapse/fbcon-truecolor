#!/bin/sh
# Install the system part of the console setup. Run as root. ROOT=dir for a trial run.
set -e
cd "$(dirname "$(readlink -f "$0")")"
tic -x -o "$ROOT/usr/share/terminfo" linux-truecolor.ti
install -m644 fbcon-truecolor.sh "$ROOT/etc/profile.d/fbcon-truecolor.sh"
# The colours from the first boot message on. If the running kernel has a theme built in
# (CONFIG_FRAMEBUFFER_CONSOLE_PALETTE_*), take the palette off the two lines of the current kernel, because it
# would override the theme. Otherwise put Modus Vivendi there, in place of a palette that is already there.
f=$ROOT/boot/refind_linux.conf
[ -e "$f.before-palette" ] || cp -p "$f" "$f.before-palette"
if zgrep '^CONFIG_FRAMEBUFFER_CONSOLE_PALETTE_.*=y' "${KCONFIG:-/proc/config.gz}" 2>/dev/null | grep -qv _VGA=; then p=; n=0
else n=2; p=$(awk 'BEGIN{split("red grn blu",n)} {printf " vt.default_%s=%s",n[NR],$0}' modus-vivendi.vtrgb)
fi
sed -i "/^\"Gentoo\"\|^\"Gentoo (lazy preemption)\"/{s/ vt\.default_[a-z]*=[0-9,]*//g;s/\"[[:space:]]*\$/$p\"/}" "$f"
echo "boot lines with a palette: $(grep -c '^"Gentoo\( (lazy preemption)\)\?".*vt\.default_red' "$f") (expected $n)"
