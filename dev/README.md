# Changing the patches
You don't need any of this to use them. These tools build small kernels and test them in a virtual machine, and compare every pixel with a
model of what the console should show. They bring their own kernel config, so yours doesn't matter.

Needs clang, rsync, QEMU with KVM (your user must be able to open `/dev/kvm`), Python with Pillow, a static glibc, and the Terminus font
`/usr/share/consolefonts/ter-v32b.psf.gz`. Run everything from the top directory. Builds go to `work/`, which git ignores.

## Colours
    dev/tools/prepare-source.sh [KERNEL]   # copies the source (default /usr/src/linux) to work/, without and with the patch
    dev/tools/build-vm.sh VARIANT          # base, off, fast, debug, legacy, themes
    dev/tests/run.sh                       # all tests, about 2 minutes; "run.sh speed" on an idle machine
    dev/tools/make-patch.sh                # after changes in work/linux: writes the patch again; also "glyph21", "combined"

## Colours and big fonts
These use the combined patch, in `work/linux-combined`: a copy of `work/linux-base` with that patch. The variants are `c16-*` without and
`c32-*` with 21-bit glyphs, each with off, fast, debug and legacy. `g21off`, `g21on` and `g21debug` are the glyphs alone, in `work/linux-glyph21`.

    dev/tools/build-vm.sh c32-fast
    KSET=c32 dev/tests/run.py              # also with KSET=c16
    KSET=c32 dev/tests/glyphs.py           # also without KSET. Needs the variants base, fast and c16-vga too
    dev/tests/setfont.py SETFONT SHOWCONSOLEFONT big.psf small.psf   # the patched kbd programs

## Other
    dev/tests/install.sh KERNEL            # install.sh on small copies of a kernel source: patch, swap, take out, refuse
    dev/tests/install-answers.py PATCH [STEP]     # in a distribution's VM (distro-vm): runs install.sh and answers its questions
    dev/tests/console-shots.sh VM OUT.png [FONT]  # after the reboot: postcheck and the console test, as one picture
    dev/tests/demo.py restore              # less, vim and curses give the screen back; also chart, term, vim, tmux for the screenshots
    dev/tests/speed-tty.py                 # speed of the real console, see the comment in it
