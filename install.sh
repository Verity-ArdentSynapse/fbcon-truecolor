#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Install fbcon-truecolor on any Linux distribution. Plain POSIX sh. Run it as your normal user: it asks before every
# change and uses sudo or doas only for the steps that need it. See ./install.sh --help.
set -u
P=$(cd "$(dirname "$0")" && pwd) || exit 1

KVER=7.3.10
KURL=https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-$KVER.tar.xz
KSUM=42d0e97a7573f377b98f372b69a71c4e7551c9694937917134f076d4961030a1
KBDVER=2.10.0
KBDURL=https://www.kernel.org/pub/linux/utils/kbd/kbd-$KBDVER.tar.xz
NERDVER=3.5.1
NERDURL=https://github.com/ryanoasis/nerd-fonts/releases/download/v$NERDVER/NerdFontsSymbolsOnly.tar.xz
NERDSUM=01172f37db8543edb102e5cb5c64101c9f4686630804d49b419aa07b23a69996
KBDSUM=6e5ca4f8d76ee9e3a8db700b667f13e12aac9933828a64e1aaad93d26be9b479

WORK=${XDG_CACHE_HOME:-${HOME:-/root}/.cache}/fbcon-truecolor
DESTDIR=${DESTDIR:-}
MANIFEST=/usr/local/share/fbcon-truecolor/installed
JOBS=$(nproc 2>/dev/null || echo 2)
SOURCE='' TREE='' BIG='' LLVM=''

usage() {
	cat <<EOF
Usage: ./install.sh [options] [step]

Without a step it checks the system and then goes through all of them. Every change is asked first.

  check      only look, change nothing: is this system ready?
  postcheck  only look, change nothing: did it all work? For after the reboot, best on a console (Ctrl+Alt+F2)
  test       show test screens on a console and ask if they look right. Elsewhere only a colour chart.
             What follows goes to the test: test --font FILE, test --help
  kernel     find or download the kernel source, patch, configure, build, install
  terminal   terminfo entry and login script, so that programs use the colours
  setfont    download, patch and build kbd's setfont, for fonts with more than 512 glyphs
  font       look for fonts, and make one with thousands of glyphs from them
  remove     take out what this script installed, and the patch from a source tree

  --source DIR   the kernel source to use, instead of searching for it
  --work DIR     where to download and build (now $WORK)
  --jobs N       parallel build jobs (now $JOBS)

Your boot loader's configuration is never changed. DESTDIR=dir puts all installed files below dir, for a trial or a package.
EOF
}

say() { printf '%s\n' "$*"; }
head1() { printf '\n== %s\n' "$*"; }
warn() { printf '  ! %s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

# ask QUESTION DEFAULT: the answer is in $REPLY
ask() {
	printf '%s [%s] ' "$1" "$2"
	IFS= read -r REPLY || { echo; die "no answer (end of input). Nothing more was changed."; }
	[ -n "$REPLY" ] || REPLY=$2
}
yes() { # yes QUESTION y|n
	while :; do
		ask "$1 (y/n)" "$2"
		case $REPLY in [Yy]|[Yy]es) return 0;; [Nn]|[Nn]o) return 1;; esac
	done
}
as_root() {
	if [ -n "$DESTDIR" ] || [ "$(id -u)" = 0 ]; then "$@"
	elif have sudo; then sudo "$@"
	elif have doas; then doas "$@"
	else die "this step needs root, and neither sudo nor doas is there. Run the script as root."
	fi
}
# Run something that writes to the source tree
in_tree() {
	if [ -w "$TREE" ] && [ -w "$TREE/drivers/tty/vt/vt.c" ]; then "$@"
	elif [ "$(id -u)" = 0 ]; then "$@"
	elif have sudo; then sudo "$@"
	elif have doas; then doas "$@"
	else die "$TREE is not writable for you, and neither sudo nor doas is there."
	fi
}
mk() { in_tree make -C "$TREE" $LLVM "$@"; }

# ---- What is there

gnu_patch() { patch --version 2>/dev/null | grep -q 'GNU patch'; }

packages() { # the command that installs what a build needs
	if have apt-get; then echo "apt-get install build-essential bc bison flex libssl-dev libelf-dev libdw-dev cpio kmod patch xz-utils zstd curl ncurses-bin ncurses-term pkg-config zlib1g-dev"
	elif have dnf; then echo "dnf install gcc make bc bison flex openssl-devel elfutils-libelf-devel elfutils-devel perl cpio kmod patch xz zstd curl diffutils ncurses ncurses-term pkgconf zlib-devel"
	elif have pacman; then echo "pacman -S --needed base-devel bc openssl libelf cpio kmod patch xz zstd curl diffutils ncurses zlib"
	elif have zypper; then echo "zypper install gcc make bc bison flex libopenssl-devel libelf-devel libdw-devel diffutils perl cpio kmod patch xz zstd curl ncurses-utils ncurses-devel terminfo pkg-config zlib-devel"
	elif have apk; then echo "apk add build-base bash bc bison flex openssl-dev elfutils-dev linux-headers perl findutils diffutils cpio kmod patch xz zstd curl ncurses ncurses-terminfo pkgconf zlib-dev"
	elif have xbps-install; then echo "xbps-install base-devel bc openssl-devel elfutils-devel perl cpio kmod patch xz zstd curl ncurses ncurses-term pkg-config zlib-devel"
	elif have emerge; then echo "emerge --ask --noreplace sys-devel/bc sys-devel/bison sys-devel/flex dev-libs/openssl virtual/libelf app-arch/cpio sys-devel/patch app-arch/zstd net-misc/curl"
	fi
}
font_packages() {
	if have apt-get; then echo "apt-get install console-setup-linux fonts-dejavu-mono fonts-noto-core libfreetype-dev zlib1g-dev pkg-config"
	elif have dnf; then echo "dnf install terminus-fonts-console dejavu-sans-mono-fonts google-noto-sans-symbols-fonts google-noto-sans-symbols-2-fonts freetype-devel zlib-devel pkgconf"
	elif have pacman; then echo "pacman -S --needed terminus-font ttf-dejavu noto-fonts ttf-nerd-fonts-symbols-mono freetype2 zlib pkgconf"
	elif have zypper; then echo "zypper install terminus-bitmap-fonts dejavu-fonts google-noto-sans-symbols-fonts google-noto-sans-symbols2-fonts freetype2-devel zlib-devel pkg-config"
	elif have apk; then echo "apk add font-terminus font-dejavu font-noto-symbols font-nerd-fonts-symbols freetype-dev zlib-dev pkgconf"
	elif have xbps-install; then echo "xbps-install terminus-font dejavu-fonts-ttf noto-fonts-ttf freetype-devel zlib-devel pkg-config"
	elif have emerge; then echo "emerge --ask --noreplace media-fonts/terminus-font media-fonts/dejavu media-fonts/noto media-fonts/symbols-nerd-font media-libs/freetype"
	else echo "(your package manager) Terminus for the console, DejaVu Sans Mono, Noto Sans Symbols and Symbols 2, FreeType with headers"
	fi
}
BUILD_TOOLS="make cc flex bison bc perl"
find_missing() { # find_missing TOOL...: sets $missing
	missing=
	for t in "$@"; do
		case $t in
			gnu-patch) gnu_patch || missing="$missing GNU-patch";;
			fetch) have curl || have wget || missing="$missing curl";;
			cc) have cc || have gcc || have clang || missing="$missing C-compiler";;
			*) have "$t" || missing="$missing $t";;
		esac
	done
}
need() { # need TOOL...: stop with a useful message if one is missing
	find_missing "$@"
	[ -z "$missing" ] && return 0
	warn "Missing:$missing"
	p=$(packages); [ -n "$p" ] && say "  This installs what is needed, as root:" && say "    $p"
	die "install the missing programs and start this script again."
}

is_source() { [ -f "$1/Makefile" ] && [ -f "$1/drivers/tty/vt/vt.c" ] && [ -f "$1/drivers/video/fbdev/core/fbcon.c" ]; }
version_of() {
	awk '/^(VERSION|PATCHLEVEL|SUBLEVEL|EXTRAVERSION) *=/{v[$1]=$3} /^NAME *=/{exit}
		END{print v["VERSION"] "." v["PATCHLEVEL"] "." v["SUBLEVEL"] v["EXTRAVERSION"]}' "$1/Makefile"
}
try_patch() { # try_patch DIR PATCH [-R]: would it apply?
	patch -s -p1 -f --dry-run ${3:-} -d "$1" < "$P/patches/$2.patch" >/dev/null 2>&1
}
# none, the name of the patch that is in it, or "other": some version that is not the one here
state_of() {
	if ! grep -q FRAMEBUFFER_CONSOLE_TRUECOLOR "$1/drivers/video/console/Kconfig" &&
		! grep -qs FB_GLYPH_21BIT "$1/drivers/gpu/drm/clients/Kconfig"; then echo none; return; fi
	for s in fbcon-truecolor-glyph21 fbcon-truecolor glyph21; do
		try_patch "$1" $s -R && { echo $s; return; }
	done
	echo other
}
state_text() {
	case $1 in
		none) echo "not patched";; other) echo "has another version of the patch";;
		*) echo "has $1.patch";;
	esac
}
find_sources() { # one directory per line, without duplicates
	for d in /usr/src/linux /usr/src/* /usr/src/kernels/* /lib/modules/*/source /lib/modules/*/build \
		"$WORK"/linux-* "${HOME:-/root}"/linux* "${HOME:-/root}"/src/linux* "$PWD"; do
		is_source "$d" && (cd "$d" && pwd -P)
	done 2>/dev/null | awk '!seen[$0]++'
}

running_config() { # the config of the running kernel, on stdout
	r=$(uname -r)
	if [ -r /proc/config.gz ] && gzip -dc /proc/config.gz 2>/dev/null; then return 0; fi
	for f in "/boot/config-$r" "/lib/modules/$r/config" "/usr/lib/modules/$r/config" "/lib/modules/$r/build/.config"; do
		[ -r "$f" ] && { cat "$f"; return 0; }
	done
	return 1
}
secure_boot() {
	for f in /sys/firmware/efi/efivars/SecureBoot-*; do
		[ -r "$f" ] && [ "$(od -An -tu1 -j4 -N1 "$f" 2>/dev/null | tr -d ' ')" = 1 ] && return 0
	done
	return 1
}
has_colours() { [ "$(cat /sys/class/graphics/fbcon/truecolor 2>/dev/null)" = 1 ]; }
# kmscon draws the consoles itself, without fbcon (Fedora does this since 45)
has_kmscon() {
	for l in /etc/systemd/system/autovt@.service /usr/lib/systemd/system/autovt@.service; do
		[ -L "$l" ] || continue
		case $(readlink "$l") in *kmscon*) return 0;; *) return 1;; esac
	done
	return 1
}
KMSCON_OFF="sudo systemctl disable kmsconvt@.service; sudo systemctl enable getty@.service"
has_big_fonts() { running_config 2>/dev/null | grep -q '^CONFIG_FB_GLYPH_21BIT=y'; }
setfont_patched() { f=$(command -v setfont 2>/dev/null) && grep -q PIO_UNIMAP21 "$f" 2>/dev/null; }

console_fonts() { # "HEIGHT FILE" of the fonts that a big font can start from, one per height
	for d in /usr/share/consolefonts /usr/share/kbd/consolefonts /usr/lib/kbd/consolefonts /lib/kbd/consolefonts; do
		for h in 20 22 24 28 32; do
			for f in "$d"/ter-v${h}b.psf* "$d"/Uni2-TerminusBold${h}x*.psf*; do [ -f "$f" ] && echo "$h $f"; done
		done
	done | sort -n | awk '!seen[$1]++'
}
outline_font() { # outline_font NAME...: the path of the first one that is installed
	for name in "$@"; do
		for d in /usr/share/fonts /usr/local/share/fonts "${HOME:-/root}/.local/share/fonts" "${HOME:-/root}/.fonts" "$WORK/fonts"; do
			[ -d "$d" ] || continue
			f=$(find -L "$d" -type f -name "$name" 2>/dev/null | head -n 1)
			[ -n "$f" ] && { printf '%s\n' "$f"; return 0; }
		done
	done
	return 1
}
show_font() { # show_font NAME PATH USE
	if [ -n "$2" ]; then say "    $1: $2"; else say "    $1: missing, for big fonts: $3"; lack=y; fi
}
fonts() { # what is there, what is missing
	F_BASE=$(console_fonts); lack=n
	F_TEXT=$(outline_font DejaVuSansMono.ttf NotoSansMono-Regular.ttf LiberationMono-Regular.ttf)
	F_ICON=$(outline_font SymbolsNerdFontMono-Regular.ttf)
	F_SYM=$(outline_font NotoSansSymbols-Regular.ttf 'NotoSansSymbols\[*.ttf')
	F_SYM2=$(outline_font NotoSansSymbols2-Regular.ttf)
	say "  Fonts for the console:"
	if [ -n "$F_BASE" ]; then say "    Terminus, heights: $(printf '%s\n' "$F_BASE" | cut -d' ' -f1 | tr '\n' ' ')"
	else say "    Terminus: missing. A clear font in many sizes, good for the colours too, and the base of a big font"; lack=y; fi
	show_font "DejaVu Sans Mono or similar" "$F_TEXT" "more scripts, arrows, mathematics, Braille"
	show_font "Symbols Nerd Font Mono" "$F_ICON" "icons and Powerline signs"
	show_font "Noto Sans Symbols" "$F_SYM" "more symbols"
	show_font "Noto Sans Symbols 2" "$F_SYM2" "more symbols"
	if [ $lack = y ]; then say "    These come with (as root): $(font_packages)"; fi
}

check() {
	head1 "This system"
	say "  Running kernel:  $(uname -r) ($(uname -m))"
	if has_colours; then say "  24-bit colours:  yes, this kernel shows them"
	elif running_config 2>/dev/null | grep -q '^CONFIG_FRAMEBUFFER_CONSOLE_TRUECOLOR=y'; then
		say "  24-bit colours:  the kernel has the patch, but it is not active"
		warn "It needs a DRM driver with at least 15 bits per pixel, and no fbcon=truecolor:off on the kernel command line."
	else say "  24-bit colours:  no, this kernel doesn't have the patch"
	fi
	if has_big_fonts; then say "  Big fonts:       yes"; else say "  Big fonts:       no"; fi
	if [ -s /proc/fb ]; then say "  Framebuffer:     $(sed 's/^[0-9]* //' /proc/fb | tr '\n' ' ')"
		grep -q drm /proc/fb || warn "This is not a DRM framebuffer. The patch needs a DRM driver such as amdgpu, i915, xe, nouveau or simpledrm."
	elif ! has_colours && [ ! -e /sys/class/graphics/fbcon ]; then
		warn "No framebuffer console found. The patch needs a DRM driver with fbdev emulation."
	fi
	if have infocmp && infocmp linux-256color >/dev/null 2>&1; then say "  Terminal setup:  linux-256color is known"
	else say "  Terminal setup:  not installed"; fi
	if setfont_patched; then say "  setfont:         can load big fonts"
	elif have setfont; then say "  setfont:         up to 512 glyphs"
	else say "  setfont:         not found"; fi
	if secure_boot; then warn "Secure Boot is on. A kernel you build yourself starts only if you sign it or turn Secure Boot off."; fi
	if has_kmscon; then
		warn "Your consoles are run by kmscon, not by the kernel, so nothing of this patch shows on them. To go back to the"
		say "    kernel's console, then reboot: $KMSCON_OFF"
	fi
	m=$(awk '$NF ~ /^\(.*O.*\)$/ {printf "%s ", $1}' /proc/modules 2>/dev/null)
	[ -z "$m" ] || warn "Modules from outside the kernel: ${m}- they must be built again for the new kernel."
	if grep -q 'vt\.default_red=' /proc/cmdline 2>/dev/null; then
		warn "vt.default_red/grn/blu are on the kernel command line. They override a colour theme chosen in the kernel."; fi
	fonts
	find_missing gnu-patch fetch $BUILD_TOOLS tic infocmp
	if [ -z "$missing" ]; then say "  Build tools:     found"
	else say "  Build tools:     missing:$missing"
		p=$(packages); [ -z "$p" ] || say "    To build a kernel, install (as root): $p"; fi
	say "  Kernel sources:"
	n=0
	l=$(find_sources)
	if [ -z "$l" ]; then say "    none found"
	else printf '%s\n' "$l" | while IFS= read -r d; do
		if gnu_patch; then s=$(state_text "$(state_of "$d")"); else s="GNU patch is missing, state unknown"; fi
		say "    $d ($(version_of "$d"), $s)"; done
	fi
}

result() { # result ok|FAIL|skip TEXT [WHAT TO DO]
	printf '  %-4s %s\n' "$1" "$2"
	[ "$1" != FAIL ] || { bad=$((bad + 1)); [ -z "${3:-}" ] || say "       $3"; }
}
postcheck() {
	head1 "Did it work?"
	bad=0; c=$(running_config 2>/dev/null)
	con=n; case $(tty 2>/dev/null) in /dev/tty[0-9]*) con=y;; esac
	if has_colours; then result ok "this kernel, $(uname -r), shows 24-bit colours"
	elif printf '%s\n' "$c" | grep -q '^CONFIG_FRAMEBUFFER_CONSOLE_TRUECOLOR=y'; then
		result FAIL "this kernel has the patch, but the colours are off" "See that a DRM graphics driver is loaded, and that fbcon=truecolor:off is not in /proc/cmdline."
	else
		o=$(grep -ls '^CONFIG_FRAMEBUFFER_CONSOLE_TRUECOLOR=y' /boot/config-* /lib/modules/*/config 2>/dev/null |
			sed 's,^/boot/config-,,; s,^/lib/modules/\(.*\)/config$,\1,' | sort -u | tr '\n' ' ')
		result FAIL "the running kernel, $(uname -r), doesn't have the patch" "${o:+Installed, but not running: $o- }Choose the new kernel in the boot loader. If it isn't there, add an entry."
	fi
	if has_kmscon; then result FAIL "your consoles are run by kmscon, not by the kernel, so the patch doesn't show" "Go back to the kernel's console, then reboot: $KMSCON_OFF"; fi
	if ! have infocmp; then result skip "terminal type: infocmp is missing"
	elif infocmp linux-256color >/dev/null 2>&1; then result ok "the terminal type linux-256color is installed"
	else result FAIL "the terminal type linux-256color is missing" "Run ./install.sh terminal"; fi
	if [ -f /etc/profile.d/fbcon-truecolor.sh ]; then result ok "the login script is installed"
	elif [ -e /etc/NIXOS ]; then result skip "login script: on NixOS it comes from the system configuration"
	else result FAIL "/etc/profile.d/fbcon-truecolor.sh is missing" "Run ./install.sh terminal"; fi
	if [ $con = n ]; then result skip "TERM and COLORTERM: this is not a console. Run it again on one (Ctrl+Alt+F2)"
	elif [ "${TERM:-}" = linux-256color ] && [ "${COLORTERM:-}" = truecolor ]; then result ok "programs are told about the colours"
	else result FAIL "TERM=${TERM:-} COLORTERM=${COLORTERM:-}, not linux-256color and truecolor" "Log out and in again. If that doesn't help, your shell doesn't read /etc/profile.d."; fi
	if [ -z "$c" ]; then result skip "big fonts: can't read this kernel's config"
	elif ! printf '%s\n' "$c" | grep -q '^CONFIG_FB_GLYPH_21BIT=y'; then result skip "big fonts: not in this kernel"
	else
		if setfont_patched; then result ok "$(command -v setfont) can load big fonts"
		else result FAIL "setfont can't load big fonts" "Run ./install.sh setfont"; fi
		if [ $con = y ] && setfont_patched; then
			t=$(mktemp -d) || exit 1; n=
			# PSF2: the number of glyphs is at byte 16
			setfont -O "$t/f" 2>/dev/null && [ "$(od -An -tx1 -N4 "$t/f" | tr -d ' ')" = 72b54a86 ] && n=$(od -An -tu4 -j16 -N4 "$t/f" | tr -d ' ')
			rm -rf "$t"
			if [ "${n:-0}" -gt 512 ]; then result ok "a font with $n glyphs is loaded"
			else result skip "no big font is loaded now. ./install.sh font makes one, setfont loads it"; fi
		fi
	fi
	if [ -f "$DESTDIR$MANIFEST" ]; then
		m=$(while IFS= read -r line; do
			f=$(printf '%s\n' "$line" | cut -c67-)
			[ -f "$DESTDIR$f" ] && [ "$(sha256sum < "$DESTDIR$f" | cut -d' ' -f1)" = "${line%% *}" ] || printf '%s ' "$f"
		done < "$DESTDIR$MANIFEST")
		if [ -z "$m" ]; then result ok "all installed files are there and unchanged"
		else result FAIL "missing or changed since: $m" "If you didn't do that on purpose, run the step again that installs them."; fi
	else result skip "installed files: this script has no list of any"; fi
	if l=$(dmesg 2>/dev/null) && [ -n "$l" ]; then
		if printf '%s\n' "$l" | grep -E 'Oops|BUG:|WARNING:' | grep -q .; then
			result FAIL "the kernel log has errors, which may have other causes" "Look at them: dmesg | grep -E -A20 'Oops|BUG:|WARNING:'"
		else result ok "no errors in the kernel log"; fi
	else result skip "kernel log: only root can read it (sudo dmesg)"; fi
	say ""
	if [ $bad = 0 ]; then say "Nothing is wrong as far as a script can tell. Now look for yourself, on a console:"
		say "  $P/install.sh test    # shows screens and asks if they look right"
		return 0
	fi
	say "Problems: $bad"; return 1
}

test_step() { # test_step [OPTION...]: the options are for console-test.py. 2 = only the chart was shown
	why=
	case $(tty 2>/dev/null) in /dev/tty[0-9]*) ;; *) [ $# -gt 0 ] || why="this is not a console. Run it again on one (Ctrl+Alt+F2)";; esac
	have python3 || why="python3 is missing"
	if [ -z "$why" ]; then python3 "$P/tests/console-test.py" "$@"; return; fi
	sh "$P/tests/colors.sh"
	say ""; say "The gradients must be smooth. Only this chart was shown: $why."
	return 2
}

# ---- Kernel

fetch() { # fetch URL SHA256 FILE
	if [ -f "$3" ] && echo "$2  $3" | sha256sum -c >/dev/null 2>&1; then say "Already downloaded: $3"; return; fi
	need fetch sha256sum
	say "Downloading $1"
	if have curl; then curl -fL --proto '=https' -o "$3.part" "$1"; else wget -O "$3.part" "$1"; fi || die "the download failed."
	echo "$2  $3.part" | sha256sum -c >/dev/null 2>&1 || { rm -f "$3.part"; die "wrong checksum for $1. The file was deleted."; }
	mv "$3.part" "$3"; say "Checksum is right."
}
unpack() { # unpack ARCHIVE DIR: DIR appears only when it is complete
	need tar xz
	rm -rf "$2.part"; mkdir -p "$2.part" || die "can't create $2"
	xz -dc "$1" | tar -xof - -C "$2.part" || die "can't unpack $1"
	mv "$2.part"/* "$2" && rmdir "$2.part"
}
download_kernel() {
	d=$WORK; while [ ! -d "$d" ]; do d=$(dirname "$d"); done
	free=$(df -Pk "$d" 2>/dev/null | awk 'NR==2{print int($4/1048576)}')
	say "It needs 2 GB unpacked in $WORK, and up to 30 GB to build with a distribution's config (free: ${free:-?} GB)."
	mkdir -p "$WORK" || die "can't create $WORK"
	fetch "$KURL" "$KSUM" "$WORK/linux-$KVER.tar.xz"
	[ -e "$WORK/linux-$KVER" ] || { say "Unpacking ..."; unpack "$WORK/linux-$KVER.tar.xz" "$WORK/linux-$KVER"; }
	TREE=$WORK/linux-$KVER
}
choose_source() { # sets TREE
	if [ -n "$SOURCE" ]; then
		is_source "$SOURCE" || die "$SOURCE is not a full kernel source tree (packages with only headers don't work)."
		TREE=$(cd "$SOURCE" && pwd -P); return
	fi
	list=$(find_sources); n=0
	if [ -n "$list" ]; then
		say "Kernel sources found:"; n=$(printf '%s\n' "$list" | wc -l); i=0
		while IFS= read -r d; do i=$((i + 1)); say "  $i) $d ($(version_of "$d"), $(state_text "$(state_of "$d")"))"; done <<EOF
$list
EOF
	else
		say "No full kernel source found in /usr/src, /lib/modules or your home directory."
	fi
	for f in /usr/src/linux-source-*.tar.*; do
		[ -f "$f" ] && say "  (There is also the archive $f. Unpack it somewhere to use it.)"
	done
	say "  d) download Linux $KVER from kernel.org, the version the patch is made for"
	say "  or type the directory of another kernel source"
	while :; do
		if [ "$n" -gt 0 ]; then ask "Which one?" 1; else ask "Which one?" d; fi
		case $REPLY in
			d|D) download_kernel; return;;
			*[!0-9]*) case $REPLY in "~/"*) REPLY=${HOME:-/root}/${REPLY#"~/"};; esac
				if is_source "$REPLY"; then TREE=$(cd "$REPLY" && pwd -P); return; fi
				warn "$REPLY is not a full kernel source tree (packages with only headers don't work).";;
			*) if [ "$REPLY" -ge 1 ] && [ "$REPLY" -le "$n" ]; then TREE=$(printf '%s\n' "$list" | sed -n "${REPLY}p"); return; fi;;
		esac
	done
}
patch_tree() { # patch_tree NAME [-R]
	try_patch "$TREE" "$1" "${2:-}" || return 1
	in_tree patch -s -p1 -f -E --no-backup-if-mismatch ${2:-} -d "$TREE" < "$P/patches/$1.patch"
}
fresh_source() { # an update: replace the source that an older version of this script unpacked and patched. Sets st
	say "This script unpacked it. A fresh copy gets the new patch; the kernel settings (.config) are kept, other changes in it are lost."
	yes "Delete $TREE and unpack it again?" y || return 0
	fetch "$KURL" "$KSUM" "$WORK/linux-$KVER.tar.xz"
	rm -rf "$TREE.new"; say "Unpacking ..."; unpack "$WORK/linux-$KVER.tar.xz" "$TREE.new"
	[ ! -f "$TREE/.config" ] || cp "$TREE/.config" "$TREE.new/.config" || die "can't copy $TREE/.config"
	rm -rf "$TREE" && mv "$TREE.new" "$TREE" || die "can't replace $TREE"
	st=none
}
choose_patch() { # sets BIG and applies the patch
	say ""
	say "Which patch?"
	say "  1) colours: 24-bit colours. Small, and nothing changes for other programs"
	say "  2) colours and big fonts: also fonts with thousands of glyphs (icons, Braille, symbols). It turns off the"
	say "     VGA text console and console rotation"
	while :; do ask "Which one?" 1; case $REPLY in 1) want=fbcon-truecolor; BIG=n; break;; 2) want=fbcon-truecolor-glyph21; BIG=y; break;; esac; done
	st=$(state_of "$TREE")
	[ "$st" = "$want" ] && { say "$TREE already has $want.patch."; return; }
	if [ "$st" = other ]; then
		warn "$TREE has another version of this patch, or it was changed since."
		[ "$TREE" != "$(cd "$WORK" 2>/dev/null && pwd -P)/linux-$KVER" ] || fresh_source
	fi
	if [ "$st" = other ]; then
		die "take the old one out with the patch file it was made with (patch -R -p1 < old.patch), or use a fresh source."
	fi
	if [ "$st" != none ]; then
		yes "$TREE has $st.patch. Replace it with $want.patch?" y || die "stopped, nothing was changed."
		patch_tree "$st" -R || die "could not take out $st.patch."
	elif ! try_patch "$TREE" "$want"; then
		die "$want.patch doesn't fit Linux $(version_of "$TREE"). It is made for $KVER: start again and choose d to download that."
	else
		v=$(version_of "$TREE"); case $v in "$KVER"*) ;; *) warn "The patch fits, but was only tested with $KVER, not with $v.";; esac
		# Lines that moved are harmless. "Fuzz" means that the code around a change is not what the patch expects
		l=$(patch -p1 -f --dry-run -d "$TREE" < "$P/patches/$want.patch" 2>/dev/null); d=y
		case $l in
			*fuzz*) d=n; warn "Not an exact match: in $(printf '%s\n' "$l" | grep -c fuzz) places the code around a change differs from what the patch expects:"
				printf '%s\n' "$l" | awk '/^(checking|patching) file/{f=$3} /fuzz/ && !seen[f]++{print "      " f}'
				say "    It may still work, but it can also fail to build or misbehave. Keep a kernel that works.";;
			*offset*) say "The patch matches exactly, only some line numbers differ. That is harmless.";;
			*) say "The patch matches this source exactly.";;
		esac
		yes "Patch $TREE?" $d || die "stopped, nothing was changed."
	fi
	patch_tree "$want" || die "$want.patch doesn't fit here. The source is without the patch now."
	say "Patched: $TREE"
}

cfg() { in_tree "$TREE/scripts/config" --file "$TREE/.config" "$@"; }
is_set() { grep -q "^CONFIG_$1=y" "$TREE/.config"; }
bad_config() { # a config made here isn't kept: the next start would use it again
	[ "$made" = n ] || in_tree rm -f "$TREE/.config" "$TREE/.config.old"
	die "$@"
}
configure_tree() {
	need $BUILD_TOOLS; made=n
	if [ -f "$TREE/.config" ]; then
		say "Using the .config that is in the source. A copy goes to .config.before-truecolor."
		in_tree cp -p "$TREE/.config" "$TREE/.config.before-truecolor"
	else
		t=$(mktemp) || exit 1
		running_config > "$t" || { rm -f "$t"; die "found no config of the running kernel. Put a .config into $TREE and start again."; }
		say "Starting from the config of the running kernel, $(uname -r)."
		in_tree cp "$t" "$TREE/.config"; in_tree chmod 644 "$TREE/.config"; rm -f "$t"; made=y
	fi
	if is_set CC_IS_CLANG && have clang && have ld.lld; then LLVM=LLVM=1; say "This config was made with clang, so clang builds it."; fi
	# Distribution configs name key files that only the distribution has
	for o in SYSTEM_TRUSTED_KEYS SYSTEM_REVOCATION_KEYS; do
		k=$(sed -n "s/^CONFIG_$o=\"\(.*\)\"/\1/p" "$TREE/.config")
		[ -z "$k" ] || [ -e "$k" ] || [ -e "$TREE/$k" ] || { cfg --set-str $o ""; say "Cleared $o: $k is not here."; }
	done
	# The key that signs the modules: the build makes one itself, but only under the kernel's default name
	k=$(sed -n 's/^CONFIG_MODULE_SIG_KEY="\(.*\)"/\1/p' "$TREE/.config")
	case $k in ''|certs/signing_key.pem|pkcs11:*) ;; *)
		[ -e "$k" ] || [ -e "$TREE/$k" ] || { cfg --set-str MODULE_SIG_KEY certs/signing_key.pem; say "Changed MODULE_SIG_KEY: $k is not here, so the build makes a key."; };;
	esac
	say ""
	say "The 16 colours the console starts with:"
	say "  1) Standard VGA   2) Modus Vivendi   3) Catppuccin Mocha   4) Gruvbox Dark   5) Nord   6) Dracula"
	while :; do
		ask "Which one?" 1
		case $REPLY in 1) th=VGA;; 2) th=MODUS_VIVENDI;; 3) th=CATPPUCCIN_MOCHA;; 4) th=GRUVBOX_DARK;; 5) th=NORD;; 6) th=DRACULA;; *) continue;; esac
		break
	done
	cfg -e FB -e DRM_FBDEV_EMULATION -e FRAMEBUFFER_CONSOLE -e FRAMEBUFFER_CONSOLE_TRUECOLOR
	for o in VGA MODUS_VIVENDI CATPPUCCIN_MOCHA GRUVBOX_DARK NORD DRACULA; do cfg -d FRAMEBUFFER_CONSOLE_PALETTE_$o; done
	cfg -e FRAMEBUFFER_CONSOLE_PALETTE_$th
	if [ "$BIG" = y ]; then
		cfg -e EXPERT -d VGA_CONSOLE -d MDA_CONSOLE -d FB_TILEBLITTING -d FRAMEBUFFER_CONSOLE_ROTATION \
			-e FB_GLYPH_21BIT
	fi
	mk -s olddefconfig || die "make olddefconfig failed."
	is_set FRAMEBUFFER_CONSOLE_TRUECOLOR || bad_config "CONFIG_FRAMEBUFFER_CONSOLE_TRUECOLOR can't be turned on with this config. It needs CONFIG_FRAMEBUFFER_CONSOLE."
	if ! is_set DRM_FBDEV_EMULATION; then
		say "This config has no DRM graphics driver, and the 24-bit colours need one. Kernels for servers and cloud images are"
		say "often built that way. Boot your distribution's standard kernel and start this script again (Gentoo:"
		say "sys-kernel/gentoo-kernel-bin), or put a .config with the driver of your graphics card into $TREE"
		bad_config "CONFIG_DRM_FBDEV_EMULATION can't be turned on with this config."
	fi
	if [ "$BIG" = y ] && ! is_set FB_GLYPH_21BIT; then
		bad_config "CONFIG_FB_GLYPH_21BIT can't be turned on. Still in the way: $(grep -E '^CONFIG_(VGA_CONSOLE|MDA_CONSOLE|FB_TILEBLITTING|STI_CONSOLE|SGI_NEWPORT_CONSOLE)=' "$TREE/.config" | tr '\n' ' ')"
	fi
	# A name of its own, so that the new kernel doesn't replace the one that works
	rel=$(release)
	if [ -d "/lib/modules/$rel" ]; then
		cur=$(sed -n 's/^CONFIG_LOCALVERSION="\(.*\)"/\1/p' "$TREE/.config")
		case $cur in *-truecolor) ;; *)
			warn "There already is a kernel with the name $rel."
			if yes "Name the new one $rel-truecolor, so that the old one stays?" y; then
				cfg --set-str LOCALVERSION "$cur-truecolor"; mk -s olddefconfig || die "make olddefconfig failed."
			fi;;
		esac
	fi
	say "Configured: $(release). To change more: make -C $TREE $LLVM menuconfig"
}
release() { mk -s --no-print-directory kernelrelease 2>/dev/null | tail -n 1; }

can_compress() { # does the program work that this config compresses the kernel with?
	for c in ZSTD:zstd XZ:xz LZ4:lz4 GZIP:gzip; do
		is_set "KERNEL_${c%%:*}" || continue
		c=${c#*:}; echo test | "$c" -c >/dev/null 2>&1 && continue
		warn "This config compresses the kernel with $c, and $c is missing or doesn't work:"
		echo test | "$c" -c 2>&1 >/dev/null | sed 's/^/      /'
		die "install $c, or update it if it is there (its library can be newer than the program), and start again."
	done
}
build_kernel() {
	can_compress
	free=$(df -Pk "$TREE" | awk 'NR==2{print int($4/1048576)}')
	if [ "$free" -lt 30 ]; then warn "Only $free GB free here. A distribution's config can need up to 30 GB, a small one 2 to 5 GB."; fi
	say "Building with $JOBS jobs. With a distribution's config this can take from minutes to hours."
	mk -j"$JOBS" || die "the build failed. The first line with \"error\" above says why. Start the script again to continue."
	say "Built: $(release)"
}
has_initramfs() { # has_initramfs RELEASE
	as_root sh -c 'ls /boot/init*"$1"* /boot/*/"$1"/init* /boot/efi/*/"$1"/init* /efi/*/"$1"/init* 2>/dev/null | grep -q .' sh "$1"
}
has_image() { # has_image RELEASE: is this kernel in /boot or on the EFI partition?
	[ -n "$DESTDIR" ] || as_root sh -c '
		for d in /boot /boot/efi /efi; do ls $d/*linu*-"$1" $d/kernel-"$1" $d/*/"$1"/linux $d/EFI/Linux/*"$1"*.efi; done 2>/dev/null | grep -q .' sh "$1"
}
boot_entry() { # boot_entry RELEASE: yes, no (GRUB without an entry) or unknown
	[ -z "$DESTDIR" ] || { echo unknown; return; }
	as_root sh -c '
		for d in /boot /boot/efi /efi; do ls $d/loader/entries/*"$1"*.conf $d/EFI/Linux/*"$1"*.efi; done 2>/dev/null | grep -q . && { echo yes; exit; }
		for f in /boot/grub/grub.cfg /boot/grub2/grub.cfg; do
			[ -f "$f" ] || continue
			if grep -qF -e "-$1 " "$f" || grep -qF -e "-$1.img" "$f"; then echo yes; else echo no; fi
			exit
		done
		echo unknown' sh "$1"
}
install_kernel() {
	rel=$(release); img=$TREE/$(mk -s --no-print-directory image_name | tail -n 1); B=$DESTDIR/boot
	[ -f "$img" ] || die "$img is missing. Build the kernel first."
	if [ -z "$DESTDIR" ]; then
		if awk '$1 !~ /^#/ && $2 == "/boot"{f=1} END{exit !f}' /etc/fstab 2>/dev/null &&
			! awk '$2 == "/boot"{f=1} END{exit !f}' /proc/mounts; then
			die "/boot is in /etc/fstab but not mounted. Mount it and start again."; fi
	fi
	if [ -d "$DESTDIR/lib/modules/$rel" ] || [ -e "$B/vmlinuz-$rel" ]; then
		yes "A kernel with the name $rel is already installed. Replace it?" n || return 1
	fi
	if is_set MODULES; then
		as_root make -C "$TREE" $LLVM -s INSTALL_MOD_PATH="$DESTDIR" INSTALL_MOD_STRIP=1 modules_install || die "installing the modules failed."
	fi
	initrd=n; copy=n
	# Not simply "make install": without a distribution's installkernel it overwrites /boot/vmlinuz
	if [ -z "$DESTDIR" ] && [ -x /sbin/installkernel ]; then
		as_root make -C "$TREE" $LLVM install || die "installing the kernel failed."
	elif [ -z "$DESTDIR" ] && have kernel-install && kernel-install inspect 2>/dev/null | grep -q 'Layout: *\(bls\|uki\)'; then
		as_root kernel-install add "$rel" "$img" || die "installing the kernel failed."
	else copy=y; fi
	# systemd's installkernel (Arch has it) does nothing and reports success if the boot loader is GRUB
	if [ $copy = y ] || ! has_image "$rel"; then
		as_root mkdir -p "$B" && as_root cp "$img" "$B/vmlinuz-$rel" && as_root cp "$TREE/System.map" "$B/System.map-$rel" &&
			as_root cp "$TREE/.config" "$B/config-$rel" || die "copying the kernel to $B failed."
		say "Copied to $B/vmlinuz-$rel"; initrd=y
	fi
	if [ $initrd = y ] && [ -z "$DESTDIR" ]; then
		if have mkinitcpio; then set -- mkinitcpio -k "$rel" -g "/boot/initramfs-$rel.img"
		elif have update-initramfs; then set -- update-initramfs -c -k "$rel"
		elif have dracut; then set -- dracut --force "/boot/initramfs-$rel.img" "$rel"
		elif have mkinitfs; then set -- mkinitfs -o "/boot/initramfs-$rel" "$rel"
		else set --; fi
		if [ $# -gt 0 ]; then
			if yes "Make an initramfs with \"$*\"? (say n only if you boot without one)" y; then as_root "$@" || warn "That failed. Make one before you reboot."; fi
		else warn "Found no program that makes an initramfs. If your current kernel uses one, make one for $rel."
		fi
	fi
	say ""
	say "Before you reboot:"
	g="grub-mkconfig -o /boot/grub/grub.cfg"; [ ! -d /boot/grub2 ] || g="grub2-mkconfig -o /boot/grub2/grub.cfg"
	case $(boot_entry "$rel") in
	yes) say "  - Your boot loader has an entry for $rel.";;
	no) warn "GRUB has no entry for $rel yet. Make one (as root): $g";;
	*)	say "  - See that your boot loader has an entry for $rel. This script doesn't change boot loaders. Many distributions"
		say "    do it when a kernel is installed. Otherwise copy the entry you use now and change the kernel and initramfs in it,"
		say "    or let the boot loader's own tool do it (GRUB: $g, LILO: lilo).";;
	esac
	if [ -z "$DESTDIR" ] && has_initramfs "$(uname -r)" && ! has_initramfs "$rel"; then
		warn "Your current kernel has an initramfs in /boot, but $rel has none. Make one, or it may not find its disk."
		! have emerge || say "    Gentoo: set USE=dracut for sys-kernel/installkernel, then install the kernel again."; fi
	say "  - Boot menus usually start the highest version. If that isn't $rel, pick it in the menu (GRUB: under Advanced options)."
	say "  - Keep the entry of your current kernel, $(uname -r), to have a way back."
	if secure_boot; then say "  - Secure Boot is on: sign the kernel, or it won't start."; fi
}
kernel() {
	head1 "Kernel"
	need gnu-patch
	choose_source
	say "Using $TREE"
	[ -w "$TREE/drivers/tty/vt/vt.c" ] || say "It belongs to root, so sudo or doas is used for the steps in it."
	choose_patch
	if ! yes "Configure this kernel now?" y; then
		say "Set CONFIG_FRAMEBUFFER_CONSOLE_TRUECOLOR=y$([ "$BIG" = y ] && echo ' and CONFIG_FB_GLYPH_21BIT=y'), then build and install the kernel as you always do."
		return
	fi
	configure_tree
	yes "Build it now?" y || { say "Build and install it as you always do, or run ./install.sh kernel again."; return; }
	build_kernel
	yes "Install $(release) and its modules now?" n || { say "Install it as you always do, or run ./install.sh kernel again."; return; }
	install_kernel || say "Not installed."
}

# ---- Files outside the kernel

listed() { [ -f "$DESTDIR$MANIFEST" ] && awk -v p="$1" 'substr($0, 67) == p{f=1} END{exit !f}' "$DESTDIR$MANIFEST"; }
record() { # keep the checksum of an installed file, for "remove"
	t=$(mktemp) || exit 1
	[ -f "$DESTDIR$MANIFEST" ] && awk -v p="$1" 'substr($0, 67) != p' "$DESTDIR$MANIFEST" > "$t"
	printf '%s  %s\n' "$(sha256sum < "$DESTDIR$1" | cut -d' ' -f1)" "$1" >> "$t"
	as_root mkdir -p "$DESTDIR${MANIFEST%/*}"; as_root cp "$t" "$DESTDIR$MANIFEST"; as_root chmod 644 "$DESTDIR$MANIFEST"; rm -f "$t"
}
put() { # put MODE SOURCE TARGET
	if [ -e "$DESTDIR$3" ] && ! cmp -s "$2" "$DESTDIR$3" && ! listed "$3"; then
		yes "$3 exists and is not from this script. Replace it?" n || { say "Left as it was: $3"; return 1; }
	fi
	as_root mkdir -p "$DESTDIR${3%/*}" && as_root cp "$2" "$DESTDIR$3" && as_root chmod "$1" "$DESTDIR$3" || die "can't write $3"
	record "$3"; say "Installed $3"
}
terminal() {
	head1 "Terminal setup"
	need tic infocmp sha256sum cmp
	infocmp linux-16color >/dev/null 2>&1 || { warn "The terminfo entry linux-16color is missing. It is in the package ncurses-term or ncurses-terminfo."
		p=$(packages); [ -n "$p" ] && say "    $p"; die "install it and run ./install.sh terminal."; }
	say "This installs the terminal type linux-256color, and a login script that selects it on the console, only when the"
	say "running kernel has the patch. Other terminals, SSH sessions and kernels stay as they are."
	yes "Install both?" y || return 0
	dir=/usr/share/terminfo
	infocmp -D 2>/dev/null | grep -qx /etc/terminfo && dir=/etc/terminfo
	d=$(mktemp -d) || exit 1
	tic -x -e linux-256color -o "$d" "$P/setup/linux-truecolor.ti" || die "tic failed."
	f=$(cd "$d" && find . -type f -name linux-256color | head -n 1); f=${f#./}
	put 644 "$d/$f" "$dir/$f"; rm -rf "$d"
	put 644 "$P/setup/fbcon-truecolor.sh" /etc/profile.d/fbcon-truecolor.sh
	grep -qs 'profile\.d' /etc/profile || warn "/etc/profile doesn't seem to read /etc/profile.d. Add this to it: . /etc/profile.d/fbcon-truecolor.sh"
	case ${SHELL:-} in */fish|*/nu|*/elvish) warn "Your shell, $SHELL, doesn't read /etc/profile. Set TERM and COLORTERM in its own configuration.";; esac
	say "Settings for vim and tmux are in $P/setup, to copy what you like. See README.md."
}
setfont_step() {
	head1 "setfont for big fonts"
	if setfont_patched; then yes "$(command -v setfont) can already load big fonts. Build it again?" n || return 0; fi
	say "This downloads kbd $KBDVER from kernel.org, patches and builds it, and puts only setfont, showconsolefont and"
	say "psfxtable into /usr/local/bin. Your distribution's kbd package stays as it is."
	yes "Do it?" y || return 0
	need gnu-patch make cc fetch sha256sum cmp xz tar
	have pkg-config || have pkgconf || warn "pkg-config is missing, so setfont may be built without support for compressed fonts."
	mkdir -p "$WORK" || die "can't create $WORK"
	fetch "$KBDURL" "$KBDSUM" "$WORK/kbd-$KBDVER.tar.xz"
	b=$WORK/kbd-$KBDVER; rm -rf "$b"; unpack "$WORK/kbd-$KBDVER.tar.xz" "$b"
	patch -s -p1 -f -d "$b" < "$P/patches/kbd-$KBDVER-glyph21.patch" || die "the kbd patch failed."
	# Where this distribution has its fonts, so that "setfont NAME" finds them
	data=/usr/share
	for d in /usr/share/kbd /usr/lib/kbd /lib/kbd /usr/share; do [ -d "$d/consolefonts" ] && { data=$d; break; }; done
	say "Building, messages are in $WORK/kbd.log ..."
	(cd "$b" && ./configure --prefix=/usr/local --datadir="$data" --disable-vlock --disable-tests --disable-nls &&
		make -C src -j"$JOBS") > "$WORK/kbd.log" 2>&1 || { tail -n 15 "$WORK/kbd.log"; die "building kbd failed, see $WORK/kbd.log."; }
	"$b/src/setfont" -V >/dev/null 2>&1 || die "the new setfont doesn't run."
	for f in setfont showconsolefont psfxtable; do put 755 "$b/src/$f" /usr/local/bin/$f; done
	case $(command -v setfont) in /usr/local/bin/setfont) ;; *) [ -n "$DESTDIR" ] || warn "/usr/local/bin is not first in your PATH. Use /usr/local/bin/setfont.";; esac
}
font_missing() { warn "$1 Install what is missing and run ./install.sh font:"; say "    $(font_packages)"; }
font_step() {
	head1 "Fonts"
	fonts
	say ""
	say "The 24-bit colours work with every console font. A big font needs a kernel with CONFIG_FB_GLYPH_21BIT and the setfont of"
	say "this script. It is made here from the fonts above: Terminus stays as it is, and the others add what it lacks."
	yes "Make a big font?" y || return 0
	[ -n "$F_BASE" ] || { font_missing "A big font starts from Terminus for the console."; return 1; }
	if [ -z "$F_ICON" ] && yes "Download Symbols Nerd Font $NERDVER from github.com for the icons (2 MB)?" y; then
		need fetch sha256sum tar xz
		mkdir -p "$WORK/fonts" || die "can't create $WORK/fonts"
		fetch "$NERDURL" "$NERDSUM" "$WORK/NerdFontsSymbolsOnly.tar.xz"
		xz -dc "$WORK/NerdFontsSymbolsOnly.tar.xz" | tar -xof - -C "$WORK/fonts" || die "can't unpack the font."
		F_ICON=$(outline_font SymbolsNerdFontMono-Regular.ttf)
	fi
	set --
	[ -z "$F_TEXT" ] || set -- "$@" "text:$F_TEXT"
	[ -z "$F_ICON" ] || set -- "$@" "icon:$F_ICON"
	[ -z "$F_SYM" ] || set -- "$@" "text:$F_SYM"
	[ -z "$F_SYM2" ] || set -- "$@" "text:$F_SYM2"
	[ $# -gt 0 ] || { font_missing "None of the other fonts is there, so there is nothing to add."; return 1; }
	need cc gzip sha256sum cmp
	pc=$(command -v pkg-config || command -v pkgconf) || pc=false
	flags=$($pc --cflags --libs freetype2 zlib 2>/dev/null) || { font_missing "pkg-config, or the development files of FreeType or zlib, are not there."; return 1; }
	# Letters are half as wide as high: about 160 to 190 per line
	x=$(cat /sys/class/drm/card*-*/modes 2>/dev/null | head -n 1); x=${x%%x*}; case $x in ''|*[!0-9]*) x=1920;; esac
	if [ "$x" -ge 3000 ]; then h=32; elif [ "$x" -ge 2300 ]; then h=24; else h=20; fi
	hs=$(printf '%s\n' "$F_BASE" | cut -d' ' -f1 | tr '\n' ' ')
	case " $hs" in *" $h "*) ;; *) h=${hs% }; h=${h##* };; esac
	while :; do
		ask "Height of the letters in pixels: one of ${hs% } (your screen is $x wide)" "$h"
		base=$(printf '%s\n' "$F_BASE" | awk -v h="$REPLY" '$1 == h{sub(/^[0-9]+ /, ""); print}'); [ -n "$base" ] && break
	done
	h=$REPLY; mkdir -p "$WORK" || die "can't create $WORK"
	c=$(command -v cc || command -v gcc || command -v clang)
	"$c" -O2 -o "$WORK/make-font" "$P/tools/make-font.c" $flags -lm || die "building make-font failed."
	"$WORK/make-font" "$base" "$WORK/big.psf" "$@" || die "making the font failed."
	gzip -9nf "$WORK/big.psf"
	out=/usr/local/share/consolefonts/fbcon-big-$h.psf.gz
	put 644 "$WORK/big.psf.gz" "$out" || return 1
	say "To load it, on a console:  setfont $out"
	say "For every boot, let a start script do that with /usr/local/bin/setfont: another setfont can't load it."
	say "The font contains parts of all these fonts. Read \"Credits and licence\" in README.md before you share it."
	case $(tty 2>/dev/null) in /dev/tty[0-9]*)
		if has_big_fonts && setfont_patched && yes "Load it now?" y; then as_root setfont "$out" || warn "That failed."; fi;;
	esac
}

remove() {
	head1 "Remove"
	if [ -f "$DESTDIR$MANIFEST" ]; then
		say "Installed by this script:"; sed 's/^.\{66\}/  /' "$DESTDIR$MANIFEST"
		if yes "Delete these files?" y; then
			t=$(mktemp) || exit 1; cp "$DESTDIR$MANIFEST" "$t"; kept=n
			while IFS= read -r line <&3; do
				f=${line#??????????????????????????????????????????????????????????????????}
				[ -e "$DESTDIR$f" ] || continue
				if [ "$(sha256sum < "$DESTDIR$f" | cut -d' ' -f1)" = "${line%% *}" ]; then as_root rm "$DESTDIR$f"; say "Deleted $f"
				else warn "$f was changed since, so it stays."; kept=y; fi
			done 3< "$t"
			rm -f "$t"; as_root rm "$DESTDIR$MANIFEST"
			as_root rmdir "$DESTDIR${MANIFEST%/*}" 2>/dev/null
		fi
	else say "No list of installed files ($MANIFEST), so there is nothing to delete."
	fi
	if gnu_patch && yes "Also take the patch out of a kernel source?" n; then
		choose_source; st=$(state_of "$TREE")
		case $st in
			none) say "$TREE is not patched.";;
			other) die "$TREE has another version of the patch. Take it out with the patch file it was made with.";;
			*) yes "Take $st.patch out of $TREE?" y && { patch_tree "$st" -R || die "that failed."; say "Done. Build and install the kernel again."; };;
		esac
	fi
	say "To remove a kernel, delete its files in /boot and /lib/modules, and its boot loader entry. Boot another one first."
	say "Downloads and builds are in $WORK, and can be deleted."
}

# ---- Main

step=
while [ $# -gt 0 ]; do
	case $1 in
		-h|--help) usage; exit 0;;
		--source|--work|--jobs) [ $# -ge 2 ] || die "$1 needs a value."
			case $1 in --source) SOURCE=$2;; --work) WORK=$2;; --jobs) JOBS=$2;; esac; shift;;
		test) [ -z "$step" ] || die "only one step at a time."; step=test; shift; break;; # the rest is for the test
		check|postcheck|kernel|terminal|setfont|font|remove) [ -z "$step" ] || die "only one step at a time."; step=$1;;
		*) usage >&2; die "unknown argument: $1";;
	esac
	shift
done
case $JOBS in ''|*[!0-9]*) die "--jobs needs a number.";; esac
case $WORK in /*) ;; *) WORK=$PWD/$WORK;; esac
[ "$(uname -s)" = Linux ] || die "this is only for Linux."
case $step in ''|kernel|terminal|setfont|font)
	if [ -z "$DESTDIR" ] && [ -e /etc/NIXOS ]; then
		die "NixOS takes its kernel and its files from the system configuration, so this script can't install them. \"NixOS\" in README.md has what to add there."; fi;;
esac

case $step in
	check) check;;
	postcheck) postcheck; exit;;
	test) test_step "$@"; exit;;
	kernel) kernel;;
	terminal) terminal;;
	setfont) setfont_step;;
	font) font_step;;
	remove) remove;;
	'')
		check
		say ""
		if has_colours; then d=n; q="This kernel already has the colours. Patch and build one anyway?"; else d=y; q="Set up a patched kernel?"; fi
		if yes "$q" $d; then kernel; fi
		terminal
		if [ "$BIG" = y ] || has_big_fonts; then setfont_step; font_step; fi
		head1 "Done"
		if has_colours; then say "Log in again on a console (Ctrl+Alt+F2), then run: $P/install.sh postcheck"
		else say "After you have booted the new kernel, log in on a console and run: $P/install.sh postcheck"
		fi;;
esac
