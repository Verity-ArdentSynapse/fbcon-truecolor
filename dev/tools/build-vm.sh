#!/bin/sh
# Build one VM kernel, work/bzImage-VARIANT. Usage: build-vm.sh VARIANT [jobs]. Needs prepare-source.sh first.
# base: unpatched. off: patched, option off. fast: patched. debug: with KASAN, lockdep and failure injection.
# themes: patched, one kernel (theme-NAME) for each choice of default colours.
# c16-*, c32-*: off, fast, debug, legacy or (only c16) vga, with the VGA text console, from work/linux-combined, without and with 21-bit glyphs.
# cm1 to cm4: work/linux-cmN, the combined patch with a bug put in on purpose, to see that the tests notice.
# g21off, g21on, g21debug: work/linux-glyph21, only the glyphs.
# gap-base, gap-tc, gap-c16, gap-c32: for gaps.py, with 32-bit programs, boot logo and virtual framebuffer: unpatched, colour patch,
# combined patch without and with 21-bit glyphs. All but gap-base with debug.config.
# a11y-base, a11y-c16, a11y-c32, a11y-g21: for speech.py, the same with Speakup and the braille console. g21: work/linux-glyph21.
# legacy: with fbcon's legacy acceleration and rotation. mut: work/linux-mut, the same for the colour patch.
set -e
T=$(cd "$(dirname "$0")" && pwd); W=${WORK:-$T/../../work}; W=$(cd "$W" && pwd)
v=$1; j=${2:-4}
if [ "$v" = themes ]; then # one output directory, so only vt.c is compiled again for the next one
	for n in vga modus-vivendi catppuccin-mocha gruvbox-dark nord dracula; do sh "$0" "theme-$n" "$j"; done; exit
fi
src=$W/linux; O=$W/build-${v%%-*}; frag=$T/vm.config; k=$v; g=
case $v in
	c16-*|c32-*) src=$W/linux-combined; O=$W/build-$v; k=${v#*-}; g=n; [ "${v%%-*}" = c32 ] && g=y;;
	cm*) src=$W/linux-$v; k=fast; g=y; [ $v = cm3 ] && { k=off; g=n; };;
	gap-*) O=$W/build-$v; k=debug; case $v in *-base) k=base; src=$W/linux-base;; *-c16) g=n; src=$W/linux-combined;; *-c32) g=y; src=$W/linux-combined;; esac;;
	a11y-*) O=$W/build-$v; k=debug; case $v in *-base) k=base; src=$W/linux-base;; *-c16) g=n; src=$W/linux-combined;; *-c32) g=y; src=$W/linux-combined;; *-g21) g=y; src=$W/linux-glyph21;; esac;;
	g21*) src=$W/linux-glyph21; k=${v#g21}; g=y; [ "$k" = off ] && g=n;;
esac
[ "$v" = base ] && src=$W/linux-base
[ "$v" = mut ] && src=$W/linux-mut
mkdir -p "$O"; M="make -s -C $src O=$O LLVM=1 -j$j"
$M allnoconfig
set -- "$frag"; [ "$k" = debug ] && set -- "$frag" "$T/debug.config"
case $v in gap-*) set -- "$@" "$T/gaps.config";; a11y-*) set -- "$@" "$T/a11y.config";; esac
echo "CONFIG_FRAMEBUFFER_CONSOLE_TRUECOLOR=$([ "$k" = off ] && echo n || echo y)" > "$O/tc.config"
[ "$k" = legacy ] && printf "CONFIG_FRAMEBUFFER_CONSOLE_%s=y\n" LEGACY_ACCELERATION ROTATION >> "$O/tc.config"
[ -n "$g" ] && printf "CONFIG_EXPERT=y\nCONFIG_VGA_CONSOLE=$([ "$k" = vga ] && echo y || echo n)\nCONFIG_FB_GLYPH_21BIT=$g\n" >> "$O/tc.config"
case $v in theme-*) echo "CONFIG_FRAMEBUFFER_CONSOLE_PALETTE_$(echo "${v#theme-}" | tr a-z- A-Z_)=y" >> "$O/tc.config";; esac
[ "$k" = base ] || set -- "$@" "$O/tc.config"
(cd "$src" && ./scripts/kconfig/merge_config.sh -m -O "$O" "$O/.config" "$@" >/dev/null)
$M olddefconfig
$M KCFLAGS=-Werror bzImage
cp "$O/arch/x86/boot/bzImage" "$W/bzImage-$v"
echo "built $v"
