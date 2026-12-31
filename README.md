# fbcon-truecolor

A patch for Linux 7.3.10 that gives the native console (fbcon on DRM) real 24-bit colours: every character has its own
foreground and background colour. Also the full 256 colours, and bright backgrounds with 512-glyph fonts.

![Colour chart, unpatched kernel above, patched below](docs/chart.png)

More screenshots: [tmux and vim](docs/tmux.png), [vim](docs/vim.png).

## Install
1. Kernel: `patch -p1 < patches/fbcon-truecolor.patch` in the source tree, then build with
   `CONFIG_FRAMEBUFFER_CONSOLE_TRUECOLOR=y`. It needs a DRM driver with fbdev emulation (amdgpu, i915, ...).
   After the reboot, `/sys/class/graphics/fbcon/truecolor` contains 1. `fbcon=truecolor:off` on the kernel command line turns it off.
   Below that option, "Default console colors" sets the 16 colours the console starts with: Standard VGA (the default),
   Modus Vivendi, Catppuccin Mocha, Gruvbox Dark, Nord or Dracula. `vt.default_red`, `vt.default_grn` and `vt.default_blu`
   on the kernel command line override it, so remove them if you choose a theme here.
   To upgrade from an older version of this patch, take the old one out first with the patch file you applied then:
   `patch -R -p1 < old/fbcon-truecolor.patch`.
2. System: `setup/install.sh` as root. Read it first: it edits `/boot/refind_linux.conf` and expects boot lines named "Gentoo".
3. User: copy `setup/vimrc` to `~/.vimrc`, `setup/modus-vivendi.vim` to `~/.vim/colors/`, `setup/inputrc` to `~/.inputrc`, `setup/tmux.conf` to `~/.config/tmux/tmux.conf`, and add
   `setup/bashrc-ssh` to `~/.bashrc`.

`sh tests/colors.sh` shows a colour chart.

| File in `setup/` | What |
|---|---|
| `linux-truecolor.ti` | terminfo entries `linux-256color` (the one to use) and `linux-direct` ([why not](docs/term.png)) |
| `fbcon-truecolor.sh` | for `/etc/profile.d`: sets TERM and COLORTERM, only if the running kernel has the patch |
| `modus-vivendi.vtrgb` | the console palette, for `setvtrgb`: colours of the Modus themes, https://protesilaos.com/emacs/modus-themes |
| `modus-vivendi.vim` | the same colours for vim |
| `mocha.vtrgb` | not installed, an alternative: Catppuccin Mocha with a black background, from https://github.com/catppuccin/tty |
| `install.sh` | installs the terminfo entries, the profile script and the Modus palette; the palette goes on the kernel command line, unless the running kernel has a theme built in |

## Limits
- Italic and underline don't show on text with a 24-bit foreground. The console marks them with a colour, and the RGB one wins.
- A screen full of gradients scrolls slower than text, because each cell is drawn separately (450 against 613 lines/s at 4K).
- `/dev/vcsa` only knows the closest of the 16 colours.
- The patch is not meant for upstream, and a new kernel version may need a rebase.

## Develop and test
Needs clang, rsync, QEMU with KVM, Python with Pillow, a static glibc, and Terminus fonts (`ter-v32b`).

    tools/prepare-source.sh        # copies /usr/src/linux to work/, without and with the patch
    tools/build-vm.sh VARIANT      # base, off, fast, debug, legacy, themes: VM kernels
    tests/run.sh                   # all tests, about 2 minutes; "tests/run.sh speed" on an idle machine
    tests/mutants.sh; tests/run.sh mutant   # breaks the patch on purpose: every group must FAIL
    tests/demo.py restore          # real programs; also chart, term, vim, tmux for the screenshots
    tests/speed-tty.py             # speed of the real console, see the comment in it
    tools/make-patch.sh            # after changes in work/linux: writes the patch again

## Licence
GPL-2.0, see `LICENSE`, except `setup/modus-vivendi.vim`: GPL-3.0-or-later like the Modus themes, see `LICENSE-GPL-3.0`.
The patch is a derived work of the Linux kernel. The themes in it contain only colour values, no code
from the projects they come from: the Modus themes by Protesilaos Stavrou (GPL-3.0-or-later), Catppuccin, Gruvbox, Nord and
Dracula (all MIT, notices in `LICENSE-themes`). They are not affiliated with this patch. In Gruvbox, Nord and Dracula, colour 0
is the background of the theme, because the console has no separate background colour.
