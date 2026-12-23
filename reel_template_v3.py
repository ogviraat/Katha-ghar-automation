#!/usr/bin/env python3
"""
Viraat Gupta reel template v3 ("कम शब्द" style, approved by Viraat on 22 Dec 2026).

What it makes (1080x1920, 30 fps, H.264 + AAC):
  * his own wide video clip, gently colour-corrected per mood (no visible filter), smooth slow motion,
    then a very slow push-in; soft dark shade at the top and bottom
  * the lines as couplets (two lines at a time) near the top, words fading in one by one,
    key words in a warm colour; NO title and NO form word (शेर/नज़्म/क्षणिका) anywhere
  * his name "विराट गुप्ता" at the bottom between two thin lines (+ optional small handle)
  * a different self-made, copyright-free instrumental per mood
  * optional hook line (big, first ~2 s) and optional sign-off line on the last couplet
"""
import json, math, os, subprocess, sys, wave, urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, features

W, H, FPS, SR = 1080, 1920, 30, 44100
HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, 'fonts')
FONT_URLS = {
    'Kalam-Regular.ttf': 'ofl/kalam/Kalam-Regular.ttf',
    'Kalam-Bold.ttf': 'ofl/kalam/Kalam-Bold.ttf',
    'Amita-Bold.ttf': 'ofl/amita/Amita-Bold.ttf',
    'YatraOne-Regular.ttf': 'ofl/yatraone/YatraOne-Regular.ttf',
}


def check_raqm():
    if not features.check('raqm'):
        raise RuntimeError('Pillow has no raqm text layout: Hindi matras would break. Install Pillow with raqm.')


def ensure_fonts():
    os.makedirs(FONTS, exist_ok=True)
    for f, p in FONT_URLS.items():
        dst = os.path.join(FONTS, f)
        if not os.path.exists(dst):
            urllib.request.urlretrieve('https://raw.githubusercontent.com/google/fonts/main/' + p, dst)


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size, layout_engine=ImageFont.Layout.RAQM)


MOOD_ALIAS = {
    'dard': 'dard', 'tanhai': 'dard', 'akelapan': 'dard', 'yaadein': 'dard', 'sad': 'dard',
    'shehar': 'shehar', 'zindagi': 'shehar', 'mumbai': 'shehar', 'romantic': 'shehar', 'love': 'shehar',
    'maa': 'shehar', 'hausla': 'hausla', 'motivation': 'hausla', 'khuddari': 'hausla',
    'self-respect': 'hausla', 'motivational': 'hausla',
}

STYLES = {
    'dard': dict(
        font='Kalam-Regular.ttf', size=60, color=(250, 246, 238, 255), keycol=(255, 214, 160, 255),
        lh=96, stagger=.10, space=16, namecol=(240, 225, 200, 235), sa=None,
        grade='eq=contrast=1.07:saturation=1.02:gamma=0.97,colorbalance=rs=-0.03:bs=0.04:rh=0.02:bh=-0.02,unsharp=5:5:0.35',
    ),
    'shehar': dict(
        font='Amita-Bold.ttf', size=54, color=(255, 252, 245, 255), keycol=(255, 200, 120, 255),
        lh=104, stagger=.14, space=18, namecol=(255, 220, 170, 235),
        grade='eq=contrast=1.06:saturation=1.08:gamma=0.98,colorbalance=rh=0.04:bh=-0.04:bs=0.03,unsharp=5:5:0.35',
    ),
    'hausla': dict(
        font='YatraOne-Regular.ttf', size=58, color=(255, 255, 255, 255), keycol=(255, 196, 92, 255),
        lh=98, stagger=.09, space=18, namecol=(255, 225, 180, 235),
        grade='eq=contrast=1.06:saturation=1.10:gamma=0.99,colorbalance=rm=0.03:bm=-0.03:rh=0.03:bh=-0.03,unsharp=5:5:0.35',
    ),
}
NAME = 'विराट गुप्ता'
rng = np.random.default_rng(7)


def midi(n):
    return 440 * 2 ** ((n - 69) / 12)


def reverb(x, secs, mix):
    n = int(SR * secs)
    t = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-t * 3.2)
    ir /= np.sqrt(np.sum(ir ** 2))
    nf = 1 << (len(x) + n - 1).bit_length()
    out = np.zeros_like(x)
    for c in range(2):
        y = np.fft.irfft(np.fft.rfft(x[:, c], nf) * np.fft.rfft(np.roll(ir, c * 137), nf), nf)[:len(x)]
        out[:, c] = x[:, c] * (1 - mix) + y * mix * 1.6
    return out


def piano(f, dur, vel=1.0):
    t = np.arange(int(SR * dur)) / SR
    s = np.zeros_like(t)
    for h in range(1, 9):
        s += (vel / h ** 1.3) * np.exp(-t * (1.6 + .9 * h)) * np.sin(
            2 * np.pi * f * h * math.sqrt(1 + .0004 * h * h) * t
        )
    return s * np.minimum(1, t / .004)


def pluck(f, dur, bright=.55):
    n = int(SR * dur)
    p = max(2, int(SR / f))
    buf = rng.uniform(-1, 1, p) * bright
    out = np.zeros(n)
    for i in range(n):
        out[i] = buf[i % p]
        buf[i % p] = .996 * .5 * (buf[i % p] + buf[(i + 1) % p])
    return out


def pad(freqs, dur, a=.06):
    t = np.arange(int(SR * dur)) / SR
    s = np.zeros_like(t)
    for f in freqs:
        for d in (-.12, 0, .11):
            s += 2 * ((f * (1 + d / 100) * t) % 1) - 1
    y = np.zeros_like(s)
    acc = 0.0
    for i in range(len(s)):
        acc += a * (s[i] - acc)
        y[i] = acc
    return y * np.minimum(1, t / .8) * np.minimum(1, (dur - t) / .8) / len(freqs) / 3


def place(tr, sig, start, gain=1.0, pan=.5):
    s = int(start * SR)
    if s >= len(tr):
        return
    e = min(len(tr), s + len(sig))
    tr[s:e, 0] += sig[:e - s] * gain * (1 - pan) * 1.414
    tr[s:e, 1] += sig[:e - s] * gain * pan * 1.414


def music(mood, dur):
    tr = np.zeros((int(SR * dur), 2))
    if mood == 'dard':
        chords = [[57, 60, 64, 69], [53, 57, 60, 65], [48, 52, 55, 60], [55, 59, 62, 67]]
        beat = 60 / 64
        t0 = .3
        k = 0
        while t0 < dur:
            ch = chords[(k // 8) % 4]
            if k % 8 == 0:
                place(tr, piano(midi(ch[0] - 12), 3.5, .9), t0, .5, .4)
            place(
                tr,
                piano(midi(ch[[0, 1, 2, 3, 2, 1, 2, 3][k % 8]]), 2.4, .7 + .2 * rng.random()),
                t0 + rng.uniform(0, .02), .32, .55,
            )
            if k % 16 == 6:
                place(tr, piano(midi(ch[3] + 12), 2.0, .5), t0 + beat / 2, .18, .65)
            t0 += beat / 2
            k += 1
        tr = reverb(tr, 2.6, .38)
    elif mood == 'shehar':
        chords = [[50, 57, 62, 66], [47, 54, 59, 62], [43, 50, 55, 59], [45, 52, 57, 61]]
        step = 60 / 84 / 2
        t0 = .25
        k = 0
        pat = [0, 2, 1, 3, 2, 1, 3, 2]
        while t0 < dur - .2:
            j = pat[k % 8]
            place(tr, pluck(midi(chords[(k // 8) % 4][j]), 1.6), t0 + rng.uniform(0, .015), .30 if j else .42, .35 + .1 * j)
            t0 += step
            k += 1
        for b in np.arange(.25 + step, dur, step * 2):
            L = int(.12 * SR)
            nz = rng.standard_normal(L) * np.exp(-np.arange(L) / SR * 40)
            place(tr, nz - np.convolve(nz, np.ones(6) / 6, 'same'), b, .035, .6)
        tr = reverb(tr, 1.6, .25)
    else:
        chords = [[48, 55, 60, 64], [43, 55, 59, 62], [45, 52, 57, 60], [41, 53, 57, 60]]
        bar = 60 / 80 * 4
        t0 = 0.0
        k = 0
        while t0 < dur:
            place(tr, pad([midi(n) for n in chords[k % 4]], bar + .8), t0, .55 + .1 * min(k, 3) / 3)
            t0 += bar
            k += 1
        for i, b in enumerate(np.arange(bar, dur, 60 / 80)):
            L = int(.45 * SR)
            tt = np.arange(L) / SR
            kick = np.sin(2 * np.pi * np.cumsum(48 * np.exp(-tt * 7) + 40) / SR) * np.exp(-tt * 8)
            place(tr, kick, b, .45 if i % 2 == 0 else .22)
        for j, n in enumerate([72, 74, 76, 79, 76, 74]):
            place(tr, piano(midi(n), 2.0, .6), dur / 2 + j * 60 / 80, .16, .6)
        tr = reverb(tr, 2.2, .3)
    tr = tr / (np.max(np.abs(tr)) + 1e-9) * .42
    fi, fo = int(.4 * SR), int(1.0 * SR)
    tr[:fi] *= np.linspace(0, 1, fi)[:, None]
    tr[-fo:] *= np.linspace(1, 0, fo)[:, None]
    return tr


def write_wav(path, x):
    w = wave.open(path, 'w')
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
    w.close()


def ease(x):
    x = min(max(x, 0), 1)
    return 1 - (1 - x) ** 3


def timg(txt, fnt, fill, shadow=210):
    l, t, r, b = ImageDraw.Draw(Image.new('L', (1, 1))).textbbox((0, 0), txt, font=fnt)
    im = Image.new('RGBA', (max(1, r - l) + 80, max(1, b - t) + 80), (0, 0, 0, 0))
    sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((40 - l, 43 - t), txt, font=fnt, fill=(0, 0, 0, shadow))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    ImageDraw.Draw(im).text((40 - l, 40 - t), txt, font=fnt, fill=fill)
    return im


def fade(im, a):
    if a >= 1:
        return im
    im = im.copy()
    im.putalpha(im.split()[3].point(lambda v: int(v * max(a, 0))))
    return im


def probe_dur(path):
    return float(
        subprocess.check_output(
            ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path]
        ).decode().strip()
    )


def prep_clip(clip, grade, dur, out):
    """grade, fill 9:16, smooth slow motion when the clip is shorter than the reel, hold the last frame"""
    d = probe_dur(clip)
    slow = 1.0 if d >= dur else min(2.0, max(1.0, dur / d))
    vf = 'scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,'
    if slow > 1.01:
        vf += f'setpts={slow:.3f}*PTS,minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:vsbmc=1,'
    else:
        vf += 'fps=30,'
    vf += grade + f',tpad=stop_mode=clone:stop_duration={dur}'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', clip, '-vf', vf, '-t', str(dur), '-an', out], check=True)


def frames(path):
    p = subprocess.Popen(
        ['ffmpeg', '-v', 'error', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
        stdout=subprocess.PIPE,
    )
    last = None
    while True:
        b = p.stdout.read(W * H * 3)
        if len(b) < W * H * 3:
            while True:
                yield last
        last = np.frombuffer(b, np.uint8).reshape(H, W, 3)
        yield last


def shade_top():
    a = np.clip(1 - np.arange(H) / 900, 0, 1) ** 1.6 * .55
    g = np.zeros((H, W, 4), np.uint8)
    g[..., 3] = (a[:, None] * 255).astype(np.uint8)
    return Image.fromarray(g, 'RGBA')


def shade_bottom():
    a = np.clip((np.arange(H) - 1450) / 470, 0, 1) ** 1.5 * .55
    g = np.zeros((H, W, 4), np.uint8)
    g[..., 3] = (a[:, None] * 255).astype(np.uint8)
    return Image.fromarray(g, 'RGBA')


def layout_line(text, st, fnt, key):
    words = [w for w in text.split(' ') if w]
    if not words:
        words = [text or ' ']
    ims = [timg(w, fnt, st['keycol'] if w.strip(',।?!.\'"‘’“”–-') in key else st['color']) for w in words]
    tw = sum(im.width - 80 for im in ims) + st['space'] * (len(ims) - 1)
    sc = min(1.0, 980 / max(1, tw))
    if sc < 1:
        ims = [im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS) for im in ims]
    return ims


def render(spec, outdir, work, out_mp4_override=None):
    check_raqm()
    ensure_fonts()
    mood = MOOD_ALIAS.get(spec.get('mood', 'dard').lower(), 'dard')
    st = STYLES[mood]
    dur = float(spec.get('duration', 15))
    N = int(dur * FPS)
    name = spec['name']
    key = set(spec.get('key', []))
    fnt = font(st['font'], st['size'])
    pairs = [p if isinstance(p, list) else [p] for p in spec['pairs']]
    lay = [[layout_line(l, st, fnt, key) for l in p] for p in pairs]
    hook = spec.get('hook')
    hook_end = 2.2 if hook else 0.0
    hook_im = None
    if hook:
        hook_im = timg(hook, font(st['font'], 84), st['color'], shadow=230)
        if hook_im.width > 1000:
            hook_im = hook_im.resize((1000, int(hook_im.height * 1000 / hook_im.width)), Image.LANCZOS)
    sign_im = timg(spec['signoff'], font('Kalam-Bold.ttf', 44), st['keycol']) if spec.get('signoff') else None
    nm = timg(NAME, font('Kalam-Bold.ttf', 42), st['namecol'], shadow=180)
    hd = timg(spec['handle'], font('Kalam-Regular.ttf', 30), (220, 210, 195, 200), shadow=160) if spec.get('handle') else None
    span = (dur - hook_end) / len(lay)
    seg = [(hook_end + .4 + k * span, hook_end + (k + 1) * span - .2) for k in range(len(lay))]
    seg[-1] = (seg[-1][0], dur + 5)

    os.makedirs(work, exist_ok=True)
    os.makedirs(outdir, exist_ok=True)
    bgp = os.path.join(work, name + '_bg.mp4')
    prep_clip(spec['clip'], st['grade'], dur, bgp)
    st_top, st_bot = shade_top(), shade_bottom()
    vtmp = os.path.join(work, name + '_v.mp4')
    wv = subprocess.Popen(
        [
            'ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
            '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
            '-c:v', 'libx264', '-preset', 'medium', '-crf', '21', '-pix_fmt', 'yuv420p', vtmp,
        ],
        stdin=subprocess.PIPE,
    )
    bg = frames(bgp)
    for i in range(N):
        t = i / FPS
        z = 1 + .04 * t / dur
        f = Image.fromarray(next(bg))
        f = f.resize((int(W * z), int(H * z)), Image.BICUBIC)
        x0, y0 = (f.width - W) // 2, (f.height - H) // 2
        fr = f.crop((x0, y0, x0 + W, y0 + H)).convert('RGBA')
        fr.alpha_composite(st_top)
        fr.alpha_composite(st_bot)
        if hook_im is not None and t < hook_end + .5:
            a = min(ease(t / .35), 1 - ease((t - hook_end + .3) / .6))
            if a > 0:
                fr.alpha_composite(fade(hook_im, a), ((W - hook_im.width) // 2, 300))
        for (s, e), rows in zip(seg, lay):
            out_a = 1 - ease((t - e + .6) / .6)
            if t < s or out_a <= 0:
                continue
            y = 250
            wi = 0
            for ims in rows:
                tw = sum(im.width - 80 for im in ims) + st['space'] * (len(ims) - 1)
                x = (W - tw) // 2 - 40
                for im in ims:
                    a = ease((t - s - wi * st['stagger']) / .7) * out_a
                    wi += 1
                    if a > 0:
                        fr.alpha_composite(
                            fade(im, a),
                            (x, y + int(14 * (1 - ease((t - s - (wi - 1) * st['stagger']) / .7)))),
                        )
                    x += im.width - 80 + st['space']
                y += st['lh']
            if sign_im is not None and (s, e) == seg[-1] and t > s + 2.5:
                fr.alpha_composite(fade(sign_im, ease((t - s - 2.5) / .8)), ((W - sign_im.width) // 2, y + 30))
        na = ease((t - .8) / 1.2)
        d = ImageDraw.Draw(fr)
        cy = 1650 + nm.height // 2
        lw = int(46 * na)
        half = nm.width // 2 - 40
        col = st['namecol'][:3] + (int(200 * na),)
        d.line((W // 2 - half - 20 - lw, cy, W // 2 - half - 20, cy), fill=col, width=2)
        d.line((W // 2 + half + 20, cy, W // 2 + half + 20 + lw, cy), fill=col, width=2)
        fr.alpha_composite(fade(nm, na), ((W - nm.width) // 2, 1650))
        if hd is not None:
            fr.alpha_composite(fade(hd, na), ((W - hd.width) // 2, 1650 + nm.height - 50))
        wv.stdin.write(np.array(fr.convert('RGB')).tobytes())
    wv.stdin.close()
    wv.wait()
    wav = os.path.join(work, name + '.wav')
    write_wav(wav, music(mood, dur))
    out = out_mp4_override or os.path.join(outdir, name + '.mp4')
    subprocess.run(
        [
            'ffmpeg', '-v', 'error', '-y', '-i', vtmp, '-i', wav,
            '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k',
            '-shortest', '-movflags', '+faststart', out,
        ],
        check=True,
    )
    for p in (bgp, vtmp, wav):
        if os.path.exists(p):
            os.remove(p)
    return out


if __name__ == '__main__':
    specs = json.load(open(sys.argv[1], encoding='utf-8'))
    outdir = sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    work = os.path.join(outdir, '_work')
    os.makedirs(work, exist_ok=True)
    for sp in specs:
        print('rendered', render(sp, outdir, work), flush=True)
