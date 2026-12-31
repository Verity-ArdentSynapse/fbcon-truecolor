#!/bin/bash
# Console test in a VM of distro-vm (agent-library) that has booted the patched kernel: log in on tty2, run "install.sh postcheck" and
# the screens of "install.sh test", and put small pictures of them into one file. Looking at it is up to you.
# Usage: dev/tests/console-shots.sh VM OUT.png [FONT]    FONT: path in the VM, loaded first
# REPO: this repo's directory in the VM (default ~/fbcon-truecolor). PAGES: how many screens (default 5; vim comes after them)
set -eu
[ $# -ge 2 ] || { sed -n '2,5s/^# //p' "$0"; exit 2; }
vm=$1 out=$2 font=${3:-} repo=${REPO:-'~/fbcon-truecolor'} pages=${PAGES:-5}
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
type() { distro-vm type "$vm" "$1\n"; sleep "$2"; }
shell_on_tty2() { distro-vm ssh "$vm" 'ps -t tty2 -o comm= | grep -qE "^-?(ba|z|fi)?sh$"'; }

distro-vm ssh "$vm" 'echo "kernel $(uname -r), truecolor=$(cat /sys/class/graphics/fbcon/truecolor 2>/dev/null || echo none)"
	echo "kernel warnings: $(sudo dmesg | grep -ciE "warning:|bug:|oops|call trace")"
	! command -v systemctl >/dev/null || { echo "systemd: $(systemctl is-system-running)"; systemctl --failed --no-legend; }'
distro-vm ssh "$vm" '[ "$(cat /sys/class/graphics/fbcon/truecolor 2>/dev/null)" = 1 ]' ||
	{ echo "the running kernel doesn't show the colours: boot the patched one first (GRUB: Advanced options)"; exit 1; }
distro-vm key "$vm" ctrl+alt+f2; sleep 2
if ! shell_on_tty2; then
	type tester 2; type tester 3
	shell_on_tty2 || { distro-vm shot "$vm" "$out"; echo "no login on tty2, see $out"; exit 1; }
fi
if [ -n "$font" ]; then
	type "PATH=/usr/local/bin:\$PATH setfont $font" 2
fi
type "cd $repo; clear; echo \$TERM \$COLORTERM; sh install.sh postcheck" 5
distro-vm shot "$vm" "$t/0.png"
type 'clear; sh install.sh test' 3; distro-vm key "$vm" ret; sleep 2.5
for i in $(seq "$pages"); do
	distro-vm shot "$vm" "$t/$i.png"
	[ "$i" = "$pages" ] || type y 2.5
done
distro-vm key "$vm" ctrl+c; sleep 1; type clear 0
# The upper 62 % of each screen, two next to each other
ffmpeg -v error -y -start_number 0 -i "$t/%d.png" -frames:v 1 \
	-vf "crop=in_w:in_h*0.62:0:0,scale=640:-1:flags=area,tile=2x$((pages / 2 + 1)):padding=6:color=gray" "$out"
echo "pictures: $out"
