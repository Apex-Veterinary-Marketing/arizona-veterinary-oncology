"""Structural diff of built pages against the saved live Webflow pages.

For each URL path, compares the body (minus header, footer, popups and
scripts) of dist/<path>/index.html with client-docs/live/pages/<file>.html:
tag + classes + text + link targets + image file names, in order. Webflow
runtime details (CMS wrapper divs, hidden empty bindings, ids, srcset, IX
attributes) are ignored, so what's left is what a visitor can see.

Usage: python -I scripts/compare-live.py [path-prefix ...]   (default: all)
Prints one line per page: OK, or the number of differences and the first few.
"""
import difflib, os, re, sys, urllib.parse
from bs4 import BeautifulSoup, NavigableString, Comment

sys.stdout.reconfigure(encoding='utf-8')
LIVE = 'client-docs/live/pages'
IGNORE_CLASSES = {'ix', 'w-dyn-list', 'w-dyn-items', 'w-dyn-item', 'w--current', 'is-revealed'}
DROP = '.skip-link, .mainetopnav, .navbar, body > .footer, .w-embed.w-iframe, [data-lightbox-viewer], .uwy, script, style, noscript, link, .w-condition-invisible, .w-dyn-bind-empty, .w-dyn-hide, [hidden]'


CMS_IMG_CLASSES = {'doctor-page-header-profile-image', 'other-doctors-image', 'blog-post-image', 'graphic-icon', 'staff-image', 'image-fluid', 'page-header-background-image', 'blog-main-image', 'blog-main-image-2', 'service-image', 'content-image'}  # CMS-driven images: names are not compared

def img_name(src):
    if '/_astro/' in src or '/images/cms/' in src or '6a57' in src or '6544fb57' in src or '64fa1e376d409adada008754' in src:
        return '(cms)'  # CMS images are downloaded under their own names (importer)
    n = urllib.parse.unquote(src.split('?')[0].split('/')[-1])  # live names carry %20
    n = re.sub(r'^([0-9a-f]{24}_)+', '', n)  # some Webflow names carry two ids
    n = re.sub(r'(-p-\d+)?\.(jpe?g|png|webp|avif|gif|svg)$', '', n, flags=re.I)
    n = re.sub(r'\.[0-9a-f]{6,}.*$|_[A-Za-z0-9]{6,}$', '', n)  # astro hashes
    return re.sub(r'[^a-z0-9]', '', n.lower())[:24]


def tokens(path):
    s = BeautifulSoup(open(path, encoding='utf-8').read(), 'html.parser')
    b = s.body
    for x in b.select(DROP):
        x.decompose()
    for c in b.find_all(string=lambda t: isinstance(t, Comment)):
        c.extract()
    out = []

    def walk(el):
        for c in el.children:
            if isinstance(c, NavigableString):
                t = ' '.join(c.split())
                if t:
                    out.append('T ' + t)
                continue
            cls = [k for k in c.get('class', []) if k not in IGNORE_CLASSES]
            if c.name == 'main' or (c.name == 'div' and not cls and not c.get('id', '').startswith('w-node')):
                walk(c)  # bare wrapper divs (CMS list plumbing) don't matter
                continue
            tag = c.name + ('.' + '.'.join(sorted(cls)) if cls else '')
            if c.name == 'a':
                h = c.get('href', '')
                h = re.sub(r'^https?://(www\.)?arizonaveterinaryoncology\.com', '', h).rstrip('/') or '/'
                if h.startswith('tel:'):
                    h = 'tel:'  # every call link dials site.ts's number (phoneHref)
                if 'website-files.com' in h or h.startswith('/images/site/'):
                    h = '(asset) ' + img_name(h.replace('%20', '-'))
                if 'w-lightbox' in cls:
                    h = '(lightbox)'  # live: '#' + JSON data; here: the image itself
                tag += f' href={h}'
            if c.name == 'img':
                tag += ' img=' + ('(cms)' if set(c.get('class') or []) & CMS_IMG_CLASSES else img_name(c.get('src', '')))
            if c.name in ('input', 'textarea', 'select'):
                tag += f" name={c.get('name')} type={c.get('type')}"
            out.append(tag)
            walk(c)
    walk(b)
    return out


DIST = os.environ.get('DIST', 'dist')  # build output dir (agents build into their own: astro build --outDir dist-x)


def dist_file(p):
    p = p.strip('/')
    if p == '404':
        return f'{DIST}/404.html'
    return f'{DIST}/{p}/index.html' if p else f'{DIST}/index.html'


def live_file(p):
    p = p.strip('/')
    return f'{LIVE}/{p.replace("/", "__") or "home"}.html'


paths = [l.strip() for l in open('client-docs/live/urls.txt') if l.strip()]
if len(sys.argv) > 1:
    paths = [p for p in paths if any(p.startswith(a) for a in sys.argv[1:])]
total = 0
for p in paths:
    lf, df = live_file(p), dist_file(p)
    if not os.path.exists(lf):
        continue
    if not os.path.exists(df):
        print(f'{p}: NOT BUILT')
        total += 1
        continue
    a, b = tokens(lf), tokens(df)
    diff = [d for d in difflib.unified_diff(a, b, lineterm='', n=0) if d[:1] in '+-' and not d.startswith(('+++', '---'))]
    if diff:
        total += 1
        print(f'{p}: {len(diff)} diff lines')
        for d in diff[:8]:
            print('    ' + d[:150])
    else:
        print(f'{p}: OK')
print(f'-- {total} page(s) differ')
