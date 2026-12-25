#!/bin/sh
# Write patches/fbcon-truecolor.patch from the difference between work/linux-base and work/linux.
P=$(cd "$(dirname "$0")/.." && pwd); out=$P/patches/fbcon-truecolor.patch; t=$(mktemp -d)
ln -s "$P/work/linux-base" "$t/a"; ln -s "$P/work/linux" "$t/b"
(cd "$t" && LC_ALL=C diff -urNp -x .git -x '*.orig' -x '*.rej' a/ b/ | sed -E '/^diff /d; s/^((---|\+\+\+) [^\t]*)\t.*/\1/; s,^--- a//,--- a/,; s,^\+\+\+ b//,+++ b/,') > "$out.new"
rm -r "$t"; [ -s "$out.new" ] || { rm "$out.new"; echo "no difference"; exit 1; }
mv "$out.new" "$out"; echo "$out: $(grep -c '^+++ ' "$out") files"
