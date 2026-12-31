#!/bin/sh
# run.py with access to /dev/kvm, also in a login session from before the user was in group kvm
d=$(dirname "$(readlink -f "$0")")
[ -w /dev/kvm ] || exec sg kvm -c "python3 -B $d/run.py $*"
exec python3 -B "$d/run.py" "$@"
