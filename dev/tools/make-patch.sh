#!/bin/sh
# Write a patch from the difference between work/linux-base and a patched tree. Text above the first file in the
# patch (credits, changes) is kept. Usage: make-patch.sh [colors|glyph21|combined]
P=$(cd "$(dirname "$0")/../.." && pwd)
case ${1:-colors} in
	colors) src=linux; n=fbcon-truecolor;;
	glyph21) src=linux-glyph21; n=glyph21;;
	combined) src=linux-combined; n=fbcon-truecolor-glyph21;;
	*) echo "usage: make-patch.sh [colors|glyph21|combined]"; exit 1;;
esac
out=$P/patches/$n.patch; t=$(mktemp -d)
ln -s "$P/work/linux-base" "$t/a"; ln -s "$P/work/$src" "$t/b"
(cd "$t" && LC_ALL=C diff -urNp -x .git -x '*.orig' -x '*.rej' a/ b/ | sed -E '/^diff /d; s/^((---|\+\+\+) [^\t]*)\t.*/\1/; s,^--- a//,--- a/,; s,^\+\+\+ b//,+++ b/,') > "$t/new"
[ -s "$t/new" ] || { rm -r "$t"; echo "no difference"; exit 1; }
[ -e "$out" ] && sed '/^--- a\//,$d' "$out" > "$t/head"
cat "$t/head" "$t/new" > "$out.new" 2>/dev/null; rm -r "$t"
mv "$out.new" "$out"; echo "$out: $(grep -c '^+++ ' "$out") files"
