# fbcon-truecolor

A patch for Linux 7.3.10 that gives the native console (fbcon on DRM) real 24-bit colours: every character has its own
foreground and background colour. Also the full 256 colours, and bright backgrounds with 512-glyph fonts.

## Install
You need a graphics driver of the DRM kind (amdgpu, i915, xe, nouveau, ...), which nearly every PC has, and you have to build a kernel;
the script does that for you. Without a driver for your graphics card, `simpledrm` works too, see "By hand".

    git clone https://github.com/Verity-ArdentSynapse/fbcon-truecolor.git
    cd fbcon-truecolor
    ./install.sh check        # 1. is this system ready? Changes nothing
    ./install.sh              # 2. patch, build and install, one question at a time

Then see that your boot loader has an entry for the new kernel, keep the old one, and reboot. Log in on a console (Ctrl+Alt+F2):

    ./install.sh postcheck    # 3. did it all work? If not, it says what to do. Changes nothing
    ./install.sh test         # optional: shows screens and asks you if they look right. Needs Python 3

`./install.sh --help` lists the single steps and options. `./install.sh remove` deletes the installed files and takes the patch out of the
source; delete the kernel yourself. If the screen has problems, `fbcon=truecolor:off` on the kernel command line turns the colours off.

## What it looks like
![Colour chart, unpatched kernel above, patched below](docs/chart.png)

With the second patch in `patches/`, the console can also have fonts with thousands of glyphs instead of 512: icons, Braille,
mathematical symbols and more scripts.

![Terminus with Powerline and Nerd Font symbols, Braille and arrows](docs/glyphs.png)

More screenshots: [tmux and vim](docs/tmux.png), [vim](docs/vim.png).

## What the installer does
Run it as your normal user. It is written for any distribution (tried on Arch, Debian 13, Fedora 45, Gentoo, openSUSE Tumbleweed,
Ubuntu 26.04 and Void, in virtual machines up to the reboot into the new kernel, and in part on Alpine), asks before each change, and uses
`sudo` or `doas` only where it is needed:

1. **Kernel.** It looks for kernel sources in `/usr/src` and other usual places, takes a directory you type, or downloads Linux 7.3.10
   from kernel.org. Then it patches the source, starts from the config of your running kernel, and offers to build and install the result
   next to your current kernel. You can stop after any step and go on the way you usually build kernels.
   Other versions than 7.3.10 are allowed: the script tries the patch first, warns if the match isn't exact, and changes nothing if it doesn't fit.
2. **Terminal setup.** The terminal type `linux-256color` and a login script, so that programs know about the colours. The script does
   nothing on other kernels, in other terminals and over SSH.
3. **setfont**, if you want big fonts: it downloads kbd 2.10.0, patches and builds it, and puts three programs into `/usr/local/bin`.
   The kbd package of your distribution isn't touched.
4. **A big font**, also only if you want one: it looks for fonts you have, says which packages are missing, and makes one font out of them.

**The boot loader is up to you.** The script never changes its configuration. Many distributions add an entry when a kernel is installed;
otherwise copy your current entry (GRUB, systemd-boot, LILO, rEFInd, Limine, ...) and change the kernel and initramfs in it. Keep the entry of the
old kernel. With Secure Boot you have to sign the kernel.

**Fedora 45 and later** run the consoles with kmscon, a program that draws them without the kernel's console, so the patch doesn't show. To go
back to the kernel's console, then reboot: `sudo systemctl disable kmsconvt@.service; sudo systemctl enable getty@.service`

### NixOS
The script doesn't install anything there. Clone this repository into `/etc/nixos`, save this as `/etc/nixos/truecolor.nix`, add it to
`imports` in `configuration.nix`, and run `nixos-rebuild boot`, which builds the kernel. The big fonts weren't tried on NixOS.

```nix
{ pkgs, lib, ... }:
let fbcon = ./fbcon-truecolor; in {
  boot.kernelPackages = pkgs.linuxPackages_7_3;
  boot.kernelPatches = [ {
    name = "fbcon-truecolor";
    patch = fbcon + "/patches/fbcon-truecolor.patch";
    structuredExtraConfig.FRAMEBUFFER_CONSOLE_TRUECOLOR = lib.kernel.yes;
  } ];
  environment.systemPackages = [ (lib.hiPrio (pkgs.runCommand "linux-256color" { nativeBuildInputs = [ pkgs.ncurses ]; } ''
    mkdir -p $out/share/terminfo; tic -x -e linux-256color -o $out/share/terminfo ${fbcon}/setup/linux-truecolor.ti
  '')) ];
  environment.loginShellInit = builtins.readFile (fbcon + "/setup/fbcon-truecolor.sh");
}
```

### By hand
Apply **one** of these patches with `patch -p1` in the kernel source:

| Patch | What you get | Options |
|---|---|---|
| `fbcon-truecolor.patch` | 24-bit colours. Small, and nothing changes for other programs | `CONFIG_FRAMEBUFFER_CONSOLE_TRUECOLOR=y` |
| `fbcon-truecolor-glyph21.patch` | The same colours, and big fonts | also `CONFIG_FB_GLYPH_21BIT=y`, see "Big fonts" |

`glyph21.patch` has the big fonts without the colours. It is there to show which part comes from where.
To upgrade from an older version, take the old one out first with the patch file you applied then: `patch -R -p1 < old.patch`.
With `install.sh`, get the new version of this repository and run `./install.sh kernel`: it offers to replace the kernel source that it
downloaded itself and keeps your kernel settings.

Then `tic -x -e linux-256color setup/linux-truecolor.ti` as root, and copy `setup/fbcon-truecolor.sh` to `/etc/profile.d/`.

No driver for your graphics card? `simpledrm` draws on the screen that the firmware set up, at that resolution. Set `CONFIG_DRM=y`,
`CONFIG_DRM_SIMPLEDRM=y`, `CONFIG_DRM_FBDEV_EMULATION=y` and `CONFIG_SYSFB_SIMPLEFB=y`; without the last one the older `efifb` or `vesafb`
gets the screen, and those only show 16 colours. Tried in a virtual machine with UEFI.

### Colour themes
"Default console colors" in the kernel config sets the 16 colours the console starts with: Standard VGA (the default), Modus Vivendi,
Catppuccin Mocha, Gruvbox Dark, Nord or Dracula. The installer asks for it. `vt.default_red`, `vt.default_grn` and `vt.default_blu` on the kernel
command line override it. Debian and Ubuntu load their own 16 colours at boot (`setvtrgb.service`, from `/etc/vtrgb`): to keep the theme,
`sudo systemctl mask setvtrgb.service`.

### Fonts
The colours work with any console font. Good ones to start with:

| Font | What for |
|---|---|
| [Terminus](https://terminus-font.sourceforge.net) | clear at all sizes, made for the console: `setfont ter-v20b`, up to `ter-v32b` for 4K. On Debian `Uni2-TerminusBold20x10` and so on |
| [DejaVu Sans Mono](https://dejavu-fonts.github.io) | in a big font: more scripts, arrows, mathematics, Braille |
| [Symbols Nerd Font Mono](https://www.nerdfonts.com) | in a big font: icons and Powerline signs, for prompts, file managers and status lines |
| [Noto Sans Symbols and Symbols 2](https://fonts.google.com/noto) | in a big font: more symbols |

`./install.sh check` shows which of them you have, and the packages with the others. The console can't load outline fonts (TTF, OTF)
directly: `./install.sh font` turns them into a console font.

### Settings for your programs
Optional, to copy from `setup/`. They are examples: take what you like.

| File | What |
|---|---|
| `vimrc`, `modus-vivendi.vim` | 24-bit colours in vim, and a theme for `~/.vim/colors/` |
| `tmux.conf` | for tmux only the lines with `default-terminal`, `terminal-features` and `update-environment` matter |
| `bashrc-ssh` | for `~/.bashrc`: other machines don't know `linux-256color`, so ssh tells them `linux` |
| `modus-vivendi.vtrgb`, `mocha.vtrgb` | 16 colours to load without a new kernel: `setvtrgb FILE` |

`linux-truecolor.ti` also has `linux-direct`, which is [not recommended](docs/term.png).

## Big fonts
1. Kernel: `fbcon-truecolor-glyph21.patch` with `CONFIG_FB_GLYPH_21BIT=y`. The option is hidden while one of these is on, because they
   only know the old 16-bit cells: `VGA_CONSOLE` (to turn it off, set `CONFIG_EXPERT=y`), `FB_TILEBLITTING`, `MDA_CONSOLE`,
   `STI_CONSOLE`, `SGI_NEWPORT_CONSOLE`. The installer turns them off. Without the VGA console there is no picture on a PC that boots in VGA
   text mode until the graphics driver has loaded. Console rotation can't be used together with it.
2. `setfont`: `./install.sh setfont`, or build kbd 2.10.0 with `kbd-2.10.0-glyph21.patch` yourself, for example as a user patch of your
   package manager. It works with other kernels as before.
3. Font: `./install.sh font` finds the fonts and makes the big one. Under it is `tools/make-font.c`, which adds the characters that a PSF2 font lacks, drawn from outline fonts. Box drawing
   lines get the position and thickness of the font's own lines, so that they join. It changes nothing in the font itself.

       gcc -O2 -o make-font tools/make-font.c $(pkg-config --cflags --libs freetype2 zlib) -lm
       ./make-font /usr/share/consolefonts/ter-v32b.psf.gz big.psf text:DejaVuSansMono.ttf \
           icon:SymbolsNerdFontMono-Regular.ttf text:NotoSansSymbols-Regular.ttf text:NotoSansSymbols2-Regular.ttf
       setfont big.psf

Limits: each character has one cell, so there are no wide Chinese or Japanese characters, ligatures or colour emoji. `/dev/vcsa`
has 4 bytes per cell instead of 2 (character in bits 0 to 20, attribute in bits 24 to 31), and programs that read it have to know that.
Fonts can have up to 16 MB. The space must be glyph 32. A font loader without the patch still works for fonts up to 512 glyphs.

## Limits
- Underline is a line and italic a slanted character only on text with a 24-bit or bright (90-97) foreground. With the other colours
  the console marks both with a colour, as without the patch. Slanted characters can lose a pixel at the edge, and a rotated screen doesn't slant them.
- A screen full of gradients scrolls slower than text, because each cell is drawn separately (450 against 613 lines/s at 4K).
- `/dev/vcsa` only knows the closest of the 16 colours.
- The patch is not meant for upstream, and a new kernel version may need a rebase.

## What is where
| Directory | What |
|---|---|
| `patches/` | the patches for the kernel and for kbd |
| `setup/` | terminal type, login script and example settings |
| `tests/` | to see on your own console that it works |
| `tools/` | `make-font.c`, makes a big font |
| `dev/` | only for changing the patches: tests in a virtual machine. See [dev/README.md](dev/README.md) |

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
