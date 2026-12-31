#!/usr/bin/env python3
"""Test big fonts and 24-bit colours on the native Linux console.

Run it on a text console (Ctrl+Alt+F1...), as your normal user:  python3 tests/console-test.py
Answer each screen with y (yes), n (no) or s (skip). Results go to ~/fbcon-test.log.
console-pages.py plays it in a VM and takes a picture of each screen.
Options: --anyway  run although the kernel or terminal is not the right one
"""
import gzip, os, re, shutil, struct, subprocess, sys, tempfile, time

ME = os.path.realpath(__file__)
HOME = os.path.expanduser('~')
LOG = os.environ.get('FBCON_TEST_LOG', HOME + '/fbcon-test.log')
COLORS = os.path.join(os.path.dirname(ME), 'colors.sh')
BIG = '/usr/local/share/consolefonts/ter-big.psf.gz'
SMALL = 'ter-v32b'
R = '\033[0m'
results = []

sys.stdout.reconfigure(encoding='utf-8')
sys.stdin.reconfigure(encoding='utf-8', errors='replace')


def rgb(r, g, b, bg=False):
    return f'\033[{48 if bg else 38};2;{r};{g};{b}m'


def record(name, res, note=''):
    results.append((name, res, note))
    with open(LOG, 'a') as f:
        f.write(f'{res:4} {name}{": " + note if note else ""}\n')


def auto(name, ok, note=''):
    print(f'  {"ok  " if ok else "FAIL"} {name}{": " + note if note else ""}')
    record(name, 'ok' if ok else 'FAIL', note)
    return ok


def line(prompt):
    print(prompt, end='', flush=True)
    s = sys.stdin.readline()
    if not s:
        raise EOFError
    return s.strip()


def ask(name, question):
    while True:
        a = line(f'\n{R}{question} [y = yes, n = no, s = skip] ').lower()
        if a in ('y', 'n', 's'):
            break
    note = line('What is wrong? (one line) ') if a == 'n' else ''
    record(name, {'y': 'ok', 'n': 'FAIL', 's': 'skip'}[a], note)


def page(title):
    print(f'{R}\033[2J\033[H\033[1m== {title} =={R}\n')


def glyphs():
    print('  icons       \uf015 house   \uf07b folder   \uf09b GitHub cat   \ue712 penguin')
    print('  powerline   \ue0b0 solid triangle to the right   \ue0b2 solid triangle to the left')
    print('  symbols     \u2713 tick   \u2717 cross   \u2605 star   \u2603 snowman   \u2600 sun   \u2665 heart')
    print('  letters     \u03b1\u03b2\u03b3 Greek   \u0416\u0429 Cyrillic   \u00e4\u00f6\u00fc\u00df\u00e9')
    print('  maths       \u2200 \u2211 \u222b \u221a \u2260   arrows \u2190 \u2191 \u2192 \u2193 \u21d2')
    print('  braille     \u280b \u283f \u28ff   shades \u2591\u2592\u2593\u2588')
    print('  > U+FFFF    \U0001d670\U0001d671\U0001d672 is ABC in typewriter letters\n')
    print('  \u256d' + '\u2500' * 20 + '\u256e\n  \u2502 round corners, no  \u2502\n  \u2502 gaps in the lines  \u2502'
          '\n  \u2570' + '\u2500' * 20 + '\u256f')
    for row in ('\u250f\u2501\u2501\u2533\u2501\u2501\u2513  \u2554\u2550\u2550\u2566\u2550\u2550\u2557  \u2552\u2550\u2550\u2564\u2550\u2550\u2555  \u2553\u2500\u2500\u2565\u2500\u2500\u2556',
                '\u2523\u2501\u2501\u254b\u2501\u2501\u252b  \u2560\u2550\u2550\u256c\u2550\u2550\u2563  \u255e\u2550\u2550\u256a\u2550\u2550\u2561  \u255f\u2500\u2500\u256b\u2500\u2500\u2562',
                '\u2517\u2501\u2501\u253b\u2501\u2501\u251b  \u255a\u2550\u2550\u2569\u2550\u2550\u255d  \u2558\u2550\u2550\u2567\u2550\u2550\u255b  \u2559\u2500\u2500\u2568\u2500\u2500\u255c'):
        print('  ' + row)


def console_font():
    """(glyphs, width, height) of the font this console uses now."""
    d = tempfile.mkdtemp(prefix='fbcon-test-')
    try:
        p = subprocess.run(['setfont', '-O', d + '/f'], capture_output=True, text=True, errors='replace')
        if p.returncode or not os.path.exists(d + '/f'):
            return None, (p.stderr.strip() or f'setfont -O exit {p.returncode}')
        with open(d + '/f', 'rb') as f:
            h = f.read(32)
        if h[:4] == b'\x72\xb5\x4a\x86':
            v = struct.unpack('<8I', h)
            return (v[4], v[7], v[6]), ''
        if h[:2] == b'\x36\x04':
            return (512 if h[2] & 1 else 256, 8, h[3]), ''
        return None, 'unknown font format'
    finally:
        shutil.rmtree(d, ignore_errors=True)


def setfont(name):
    p = subprocess.run(['setfont', name], capture_output=True, text=True, errors='replace')
    return p.returncode == 0, p.stderr.strip()


def kernel_log():
    p = subprocess.run(['dmesg'], capture_output=True, text=True, errors='replace')
    if p.returncode:
        return None
    return [l for l in p.stdout.splitlines()
            if re.search(r'Oops|BUG:|WARNING:|KASAN|general protection|Call Trace', l)]


def main():
    anyway = '--anyway' in sys.argv
    print('Checks without you:')
    try:
        tty = os.ttyname(0)
    except OSError:
        tty = 'none'
    native = bool(re.fullmatch(r'/dev/tty[0-9]+', tty))
    with gzip.open('/proc/config.gz', 'rt') as f:
        option = 'CONFIG_FB_GLYPH_21BIT=y\n' in f.read()
    if not (native and option) and not anyway:
        if not option:
            print(f'\nThis is kernel {os.uname().version.split()[0]}, without big-font support. Install the new one:\n'
                  '  sudo kmanage install\nthen reboot and start this script again.')
        if not native:
            print(f'\nThis is {tty}, not a native console. Use Ctrl+Alt+F1..F6, outside tmux.')
        return 2

    with open(LOG, 'w') as f:
        f.write(f'fbcon-test {time.strftime("%F %T")}  {os.uname().version}\n{tty} TERM={os.environ.get("TERM")} '
                f'COLORTERM={os.environ.get("COLORTERM")} size={tuple(shutil.get_terminal_size())}\n')
    auto('kernel has 21-bit glyphs', option)
    auto('native console', native, tty)
    try:
        with open('/sys/class/graphics/fbcon/truecolor') as f:
            tc = f.read().strip()
    except OSError as e:
        tc = str(e)
    auto('24-bit colours on', tc == '1', '' if tc == '1' else tc)
    auto('TERM and COLORTERM', os.environ.get('TERM') == 'linux-256color' and os.environ.get('COLORTERM') == 'truecolor',
         f'{os.environ.get("TERM")} {os.environ.get("COLORTERM")}')
    font, err = console_font()
    auto('big font loaded at boot', bool(font) and font[0] > 512, f'{font[0]} glyphs, {font[1]}x{font[2]}' if font else err)
    before = kernel_log()
    auto('kernel log clean', before == [], 'dmesg not readable' if before is None else (before or [''])[0])
    if font and font[0] <= 512:
        ok, err = setfont(BIG)
        auto('loading the big font by hand', ok, err)
    line('\nPress Enter to start the screens. ')

    page('1. Characters')
    glyphs()
    ask('characters', 'Does every sign match its description, and do all lines join without steps or gaps?')

    page('2. Colours')
    if os.path.exists(COLORS):
        subprocess.run(['sh', COLORS])
    ask('colours', 'Are the gradients smooth, without wrong or missing cells?')

    page('3. Characters and colours together')
    icons = '\uf015\ue0b0\u2713\u2605\u28ff\u2588\uf09b\u256d\u0416\U0001d670'
    for row in range(8):
        print('  ' + ''.join(rgb(255 - i * 4, 40 + row * 25, i * 4) + icons[(i + row) % len(icons)] for i in range(60)) + R)
    print()
    for i, name in enumerate(('red', 'green', 'blue')):
        c = [40, 40, 40]
        c[i] = 170
        print('  ' + rgb(*c, bg=True) + rgb(255, 255, 255) + f' \uf07b {name:6}' + R + rgb(*c) + '\ue0b0' + R, end='')
    print('\n\n  \033[7m reverse \u2713 \033[0m  \033[1mbold \u2713\033[0m  \033[4munderline \u2713\033[0m')
    ask('characters and colours', 'Signs in a red-to-blue gradient, then red, green and blue labels with matching triangles?')

    page('4. Scrolling, inserting, deleting')
    print('  Lines 1-200 scroll in a box of 10 lines; the frame must stay still.\n  ' + '\u2550' * 40)
    print('\n' * 10 + '  ' + '\u2550' * 40)
    print('\033[5;14r\033[5;1H', end='')
    for i in range(1, 201):
        print(f'\n  {rgb(255 - i, i, 200)}\uf07b line {i:3} \u2713{R}', end='', flush=True)
        time.sleep(0.004)
    print('\033[r\033[17;1H  before: \uf015\u2713\u2605\u2603\n  insert: \uf015\u2713\u2605\u2603\033[12G' + '\033[3@' + 'abc')
    print('  delete: \uf015xyz\u2713\u2605\u2603\033[12G\033[3P')
    ask('scrolling and editing', 'Lines 191-200 between two unbroken double lines; "insert" has abc after the house; '
        '"delete" looks like "before"?')

    page('5. Second screen')
    glyphs()
    line('\nRemember this screen. Press Enter: another screen appears for 2 seconds, then this one must come back. ')
    print('\033[?1049h\033[2J\033[H' + rgb(255, 200, 0) + '\u2605 \uf015 second screen ' * 8 + R, flush=True)
    time.sleep(2)
    print('\033[?1049l', end='', flush=True)
    ask('second screen', 'Did the first screen come back unchanged?')

    page('6. vim')
    line('vim opens a file with these signs. Move around, select with v, then leave with :q!  Press Enter. ')
    with tempfile.NamedTemporaryFile('w', suffix='.py', encoding='utf-8') as f:
        f.write('# \uf015 house \ue0b0 \u256d\u2500\u2500\u256e \u2713 \u28ff \U0001d670\n'
                + ''.join(f'def f{i}(x):  # \u2713 \u03b1 {i}\n    return "\uf07b" * {i}\n\n' for i in range(60)))
        f.flush()
        subprocess.run(['vim', f.name])
    ask('vim', 'Signs and colours right in vim, and this screen restored after it?')

    page('7. tmux')
    line('tmux starts with the same signs. Press Enter in it to leave. Press Enter now. ')
    env = {k: v for k, v in os.environ.items() if k != 'TMUX'}
    subprocess.run(['tmux', '-L', 'fbcon-test', 'new-session', f'{sys.executable} {ME} --glyphs'], env=env)
    ask('tmux', 'Signs, colours and status line right in tmux?')

    page('8. Switching consoles')
    glyphs()
    n = tty.removeprefix('/dev/tty')
    print(f'\n  Press Ctrl+Alt+F{"2" if n != "2" else "3"}, look at it, then come back with Ctrl+Alt+F{n}. Do it a few times.')
    ask('switching consoles', 'Screen unchanged after coming back, and the other console fine?')

    page('9. Copy with the mouse')
    want = '\uf015 \ue0b0 \u256d\u2500\u256e \u2713 \u0416 \u28ff \U0001d670 end'
    print('  Select exactly the text between the brackets with the left button, then paste with the middle\n'
          '  button and press Enter. Only Enter skips it.\n')
    print(f'  [{want}]\n')
    got = line('  paste: ')
    if got:
        ok = got.strip('[] ') == want
        auto('mouse copy', ok, '' if ok else 'got ' + ascii(got) + ' want ' + ascii(want))
    else:
        record('mouse copy', 'skip')
    ask('mouse highlight', 'Was the selection highlighted cleanly, with no marks left by the pointer?')

    page('10. Small font and back')
    line('The 512-glyph font is loaded for 3 seconds, then the big one again. Press Enter. ')
    try:
        ok1, e1 = setfont(SMALL)
        small, e2 = console_font()
        glyphs()
        time.sleep(3)
    finally:
        ok3, e3 = setfont(BIG)
    page('10. Small font and back')
    glyphs()
    print()
    auto('load the small font', ok1 and bool(small) and small[0] == 512, e1 or e2 or f'{small[0]} glyphs')
    now, err = console_font()
    auto('load the big font again', ok3 and bool(now) and now[0] > 512, e3 or err or f'{now[0]} glyphs')
    ask('font change', 'Is everything above right again? (Missing signs in the small font are normal.)')

    page('Result')
    after = kernel_log()
    new = None if after is None or before is None else [l for l in after if l not in before]
    auto('no new kernel errors', new == [], 'dmesg not readable' if new is None else (new or [''])[0])
    return 0


def summary():
    count = {k: sum(r[1] == k for r in results) for k in ('ok', 'FAIL', 'skip')}
    print(f'\n{R}{count["ok"]} ok, {count["FAIL"]} failed, {count["skip"]} skipped')
    for name, res, note in results:
        if res == 'FAIL':
            print(f'  FAIL {name}{": " + note if note else ""}')
    print(f'Saved in {LOG}')


if __name__ == '__main__':
    if '--glyphs' in sys.argv:
        glyphs()
        print('\n  ' + ''.join(rgb(255 - i * 4, 100, i * 4, bg=True) + ' ' for i in range(60)) + R)
        line('\n  Press Enter to leave tmux. ')
        sys.exit()
    rc = 1
    try:
        rc = main()
    except (KeyboardInterrupt, EOFError):
        print(f'{R}\033[r\nStopped early.')
        record('finished', 'FAIL', 'stopped early')
    if results:
        summary()
    sys.exit(rc)
