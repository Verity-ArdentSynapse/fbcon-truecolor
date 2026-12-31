#!/bin/sh
# Build one VM kernel, work/bzImage-VARIANT. Usage: build-vm.sh VARIANT [jobs]. Needs prepare-source.sh first.
# base: unpatched. off: patched, option off. fast: patched. debug: with KASAN, lockdep and failure injection.
# themes: patched, one kernel (theme-NAME) for each choice of default colours.
# legacy: with fbcon's legacy acceleration and rotation. mut: work/linux-mut, for tests/mutants.sh.
set -e
T=$(cd "$(dirname "$0")" && pwd); W=${WORK:-$T/../work}; W=$(cd "$W" && pwd)
v=$1; j=${2:-4}
if [ "$v" = themes ]; then # one output directory, so only vt.c is compiled again for the next one
	for n in vga modus-vivendi catppuccin-mocha gruvbox-dark nord dracula; do sh "$0" "theme-$n" "$j"; done; exit
fi
src=$W/linux; O=$W/build-${v%%-*}; frag=$T/vm.config
[ "$v" = base ] && src=$W/linux-base
[ "$v" = mut ] && src=$W/linux-mut
mkdir -p "$O"; M="make -s -C $src O=$O LLVM=1 -j$j"
$M allnoconfig
set -- "$frag"; [ "$v" = debug ] && set -- "$frag" "$T/debug.config"
echo "CONFIG_FRAMEBUFFER_CONSOLE_TRUECOLOR=$([ "$v" = off ] && echo n || echo y)" > "$O/tc.config"
[ "$v" = legacy ] && printf "CONFIG_FRAMEBUFFER_CONSOLE_%s=y\n" LEGACY_ACCELERATION ROTATION >> "$O/tc.config"
case $v in theme-*) echo "CONFIG_FRAMEBUFFER_CONSOLE_PALETTE_$(echo "${v#theme-}" | tr a-z- A-Z_)=y" >> "$O/tc.config";; esac
[ "$v" = base ] || set -- "$@" "$O/tc.config"
(cd "$src" && ./scripts/kconfig/merge_config.sh -m -O "$O" "$O/.config" "$@" >/dev/null)
$M olddefconfig
$M KCFLAGS=-Werror bzImage
cp "$O/arch/x86/boot/bzImage" "$W/bzImage-$v"
echo "built $v"
