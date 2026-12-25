#!/bin/sh
# Make the source trees for building and testing. Usage: prepare-source.sh [KERNEL_TREE]   (default /usr/src/linux)
# work/linux-base: a clean copy without the patch. work/linux: the same with the patch.
# The kernel tree is only read. It may have build output in it and may already have the patch.
set -e
P=$(cd "$(dirname "$0")/.." && pwd); W=${WORK:-$P/work}; S=$(readlink -f "${1:-/usr/src/linux}"); patch=$P/patches/fbcon-truecolor.patch
for d in linux linux-base; do [ -e "$W/$d" ] && { echo "$W/$d exists, move it away first"; exit 1; }; done
mkdir -p "$W"
rsync -a --chmod=u+w --exclude='*.o' --exclude='*.a' --exclude='*.ko' --exclude='.*.cmd' --exclude='/vmlinux' --exclude='/vmlinux.*' \
	--exclude='/.git' --exclude='/certs/signing_key.*' --exclude='/include/generated' --exclude='/include/config' "$S/" "$W/linux-base/"
make -s -C "$W/linux-base" LLVM=1 mrproper
rm -f "$W/linux-base/.config.before-kmanage" "$W/linux-base/.config.old"
if patch -s -R -p1 --dry-run -f -d "$W/linux-base" < "$patch" >/dev/null 2>&1; then
	patch -s -R -p1 -d "$W/linux-base" < "$patch"; echo "took the patch out of the copy"
fi
cp -a --reflink=auto "$W/linux-base" "$W/linux"
patch -s -p1 -d "$W/linux" < "$patch"
echo "ready: $W/linux and $W/linux-base"
