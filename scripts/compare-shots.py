"""Compare two scripts/cdp-shot.mjs renders (live vs rebuilt): per-strip pixel
difference and per-element rect/style differences.

Usage: python -I scripts/compare-shots.py <live-prefix> <mine-prefix> [strip=200]
"""
import json, re, sys
from PIL import Image, ImageChops

sys.stdout.reconfigure(encoding='utf-8')
a_p, b_p = sys.argv[1], sys.argv[2]
strip = int(sys.argv[3]) if len(sys.argv) > 3 else 200
def load(p):
    """A full-page PNG, or the viewport tiles cdp-shot.mjs writes with TILES=1, stitched."""
    import os
    if os.path.exists(p + '.tiles.json'):
        meta = json.load(open(p + '.tiles.json'))
        im = Image.new('RGB', (meta['width'], meta['height']), 'white')
        for t in meta['tiles']:
            im.paste(Image.open(t['f']).convert('RGB'), (0, round(t['y'])))
        im.save(p + '.png')
        return im
    return Image.open(p + '.png').convert('RGB')


A, B = load(a_p), load(b_p)
print('sizes', A.size, B.size)
h = min(A.height, B.height)
w = min(A.width, B.width)
bad = []
for y in range(0, h, strip):
    box = (0, y, w, min(y + strip, h))
    d = ImageChops.difference(A.crop(box), B.crop(box)).convert('L')
    hist = d.histogram()
    n = sum(hist)
    big = sum(hist[40:]) / n  # share of pixels that differ visibly
    if big > 0.002:
        bad.append((y, round(big * 100, 2)))
print('strips (y, % pixels differing >40/255):', bad if bad else 'none')

def norm_color(v):
    """Chrome serialises color-mix() results as color(srgb r g b / a): same colour, other notation."""
    m = re.match(r'color\(srgb ([\d.]+) ([\d.]+) ([\d.]+)(?: / ([\d.]+))?\)', v or '')
    if not m:
        return v
    r, g, b = (round(float(x) * 255) for x in m.groups()[:3])
    a = m.group(4)
    return f'rgb({r}, {g}, {b})' if a in (None, '1') else f'rgba({r}, {g}, {b}, {a})'


ra = json.load(open(a_p + '.rects.json'))
rb = json.load(open(b_p + '.rects.json'))
for r in ra + rb:
    r['color'], r['bg'] = norm_color(r['color']), norm_color(r['bg'])
    if r['bg'] == 'rgba(0, 0, 0, 0)':
        r['bg'] = 'rgba(0, 0, 0, 0)'
mb = {}
for r in rb:
    mb.setdefault(r['key'], r)
only_a = [r['key'] for r in ra if r['key'] not in mb]
diffs = []
for r in ra:
    o = mb.get(r['key'])
    if not o:
        continue
    d = {k: (r[k], o[k]) for k in ('x', 'y', 'w', 'h') if abs(r[k] - o[k]) > float(__import__('os').environ.get('TOL', '1.5'))}
    d.update({k: (r[k], o[k]) for k in ('display', 'color', 'bg', 'fs', 'fw', 'op') if r[k] != o[k]})
    if d:
        diffs.append((r['key'], d))
print(f'elements: live {len(ra)}, mine {len(rb)}; only on live: {len(only_a)}; with differences: {len(diffs)}')
for k, d in diffs[:40]:
    print(' ', k[-110:], d)
for k in only_a[:15]:
    print('  only live:', k[-110:])
