# fbcon-truecolor

A patch for Linux 7.3.10 that gives the native console (fbcon on DRM) real 24-bit colours: every character has its own
foreground and background colour. Also the full 256 colours, and bright backgrounds with 512-glyph fonts.

![Colour chart, unpatched kernel above, patched below](docs/chart.png)

With the second patch in `patches/`, the console can also have fonts with thousands of glyphs instead of 512: icons, Braille,
mathematical symbols and more scripts.

![Terminus with Powerline and Nerd Font symbols, Braille and arrows](docs/glyphs.png)

More screenshots: [tmux and vim](docs/tmux.png), [vim](docs/vim.png).

## Which patch
Apply **one** of these to the kernel:

| Patch | What you get |
|---|---|
| `fbcon-truecolor.patch` | 24-bit colours. Small, and nothing changes for other programs |
| `fbcon-truecolor-glyph21.patch` | The same colours, and big fonts with `CONFIG_FB_GLYPH_21BIT=y`. See "Big fonts" |

`glyph21.patch` has the big fonts without the colours. It is there to show which part comes from where.
`kbd-2.10.0-glyph21.patch` is for `setfont`.

## Install
1. Kernel: `patch -p1 < patches/fbcon-truecolor.patch` (or the other one) in the source tree, then build with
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

## Big fonts
1. Kernel: `fbcon-truecolor-glyph21.patch` with `CONFIG_FB_GLYPH_21BIT=y`. The option is hidden while one of these is on, because they
   only know the old 16-bit cells: `VGA_CONSOLE` (to turn it off, set `CONFIG_EXPERT=y`), `FB_TILEBLITTING`, `MDA_CONSOLE`,
   `STI_CONSOLE`, `SGI_NEWPORT_CONSOLE`. Without the VGA console there is no picture on a PC that boots in VGA text mode
   until the graphics driver has loaded. Console rotation, Speakup and the braille console can't be used together with it.
2. `setfont`: patch kbd 2.10.0 with `kbd-2.10.0-glyph21.patch`. On Gentoo: copy it to `/etc/portage/patches/sys-apps/kbd-2.10.0/`
   and emerge kbd again. It works with other kernels as before.
3. Font: `tools/make-font.c` adds the characters that a PSF2 font lacks, drawn from outline fonts. Box drawing
   lines get the position and thickness of the font's own lines, so that they join. It changes nothing in the font itself.

       gcc -O2 -o make-font tools/make-font.c $(pkg-config --cflags --libs freetype2 zlib) -lm
       ./make-font /usr/share/consolefonts/ter-v32b.psf.gz big.psf text:DejaVuSansMono.ttf \
           icon:SymbolsNerdFontMono-Regular.ttf text:NotoSansSymbols-Regular.ttf text:NotoSansSymbols2-Regular.ttf
       setfont big.psf

Limits: each character has one cell, so there are no wide Chinese or Japanese characters, ligatures or colour emoji. `/dev/vcsa`
has 4 bytes per cell instead of 2 (character in bits 0 to 20, attribute in bits 24 to 31), and programs that read it have to know that.
Fonts can have up to 16 MB. The space must be glyph 32. A font loader without the patch still works for fonts up to 512 glyphs.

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
    tools/make-patch.sh            # after changes in work/linux: writes the patch again; also "glyph21", "combined"

The combined patch, from `work/linux-combined` (variants `c16-*` without and `c32-*` with 21-bit glyphs):

    tools/build-vm.sh c32-fast     # also c32-off, c32-debug, c32-legacy, the same with c16, and g21off, g21on, g21debug
    cd tests; KSET=c16 ./run.py; KSET=c32 ./run.py; KSET=c32 ./glyphs.py; ./glyphs.py
    # glyphs.py also needs the variants base, fast and c16-vga
    tests/mutants-glyphs.sh        # four bugs put in on purpose: all must be caught
    tests/setfont.py SETFONT SHOWCONSOLEFONT big.psf small.psf   # the patched kbd programs
    KSET=c32 tests/console-pages.py SETFONT big.psf   # pictures of the screens of tests/console-test.py
    tests/console-test.py          # on a real console: asks you about each screen

## Credits and licence
This repo is under GPL-2.0, see `LICENSE`, with these exceptions and authors. Nobody listed here is affiliated with this project
or has reviewed it, so please report bugs here and not to them.

| Part | From | Licence |
|---|---|---|
| All kernel patches | Derived works of the [Linux kernel](https://kernel.org), by its many authors | GPL-2.0 |
| 21-bit glyphs, in `glyph21.patch` and `fbcon-truecolor-glyph21.patch` | **Alan Mackenzie**, [patch series of 2026-08-27](https://ratatoskr.run/lkml/2026/08/17471304/t). Ported and changed here, the patches say how | GPL-2.0 |
| `kbd-2.10.0-glyph21.patch` | **Alan Mackenzie**, same thread, for [kbd](https://kbd-project.org). Ported and changed here | GPL-2.0-or-later |
| Colours of Modus Vivendi | [Modus themes](https://protesilaos.com/emacs/modus-themes) by Protesilaos Stavrou | GPL-3.0-or-later |
| `setup/modus-vivendi.vim` | Based on the Modus themes | GPL-3.0-or-later, see `LICENSE-GPL-3.0` |
| Colours of Catppuccin, Gruvbox, Nord and Dracula | Their projects | MIT, notices in `LICENSE-themes` |

Of the themes, the kernel patches contain only colour values, no code. In Gruvbox, Nord and Dracula, colour 0 is the
background of the theme, because the console has no separate background colour.

**Fonts are not included.** A font made with `make-font` contains parts of all its sources, and their licences apply when you share it:
Terminus and Noto Sans Symbols are under the SIL Open Font License, DejaVu under the Bitstream Vera licence, and Symbols Nerd Font
collects icon sets with [different licences](https://github.com/ryanoasis/nerd-fonts/blob/master/license-audit.md). Among other things, the result
must not be called "Terminus Font", "Bitstream" or "Vera". Making one for yourself is fine.

Much of the code here was written with Claude, an AI model by Anthropic.
