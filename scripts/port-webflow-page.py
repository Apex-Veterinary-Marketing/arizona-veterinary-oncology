"""Port a saved live Webflow page's body into src/ported/<name>.html.

The replica keeps the live markup (class names, grid-cell ids, copy) and
renders it with src/components/PortedPage.astro. This script:
  - keeps everything between the site header and footer (they're components)
  - downloads every Webflow-CDN asset into public/images/site/ and points
    src/srcset/inline-style URLs at the local copy
  - turns the page's Webflow interactions (IX2, from ix2.json) into the
    replica's attributes: scroll-in slides → class "ix" + data-reveal*,
    heading-line hovers → data-line-hover
  - turns Webflow lightboxes (w-json) into a[data-lightbox], sliders into
    [data-slider], and links to the live domain into relative links
  - prints the page's <title>, meta description and any IX it didn't map

Usage: python -I scripts/port-webflow-page.py <live.html> <name> [ix2.json]
Run from the repo root.
"""
import json, os, re, sys, urllib.request, urllib.parse, html as htmlmod
sys.stdout.reconfigure(encoding="utf-8")
from bs4 import BeautifulSoup, Comment

src, name = sys.argv[1], sys.argv[2]
ix_file = sys.argv[3] if len(sys.argv) > 3 else 'client-docs/live/ix2.json'
soup = BeautifulSoup(open(src, encoding='utf-8').read(), 'html.parser')
ix = json.load(open(ix_file))
SITE_HOSTS = ('https://www.arlingtonanimal.com', 'https://arlingtonanimal.com', 'http://www.arlingtonanimal.com', 'http://arlingtonanimal.com')

title = soup.title.get_text() if soup.title else ''
desc = (soup.find('meta', attrs={'name': 'description'}) or {}).get('content', '')
og = (soup.find('meta', attrs={'property': 'og:image'}) or {}).get('content', '')

body = soup.body
for x in body.select(':scope > .header, :scope > .footer, :scope > #scheduled-popup, :scope > script, :scope > link, #floatingEstimator'):
    x.decompose()
for c in body.find_all(string=lambda t: isinstance(t, Comment)):
    c.extract()

# ---------- assets ----------
CDN = re.compile(r'https://(?:cdn\.prod\.website-files\.com|uploads-ssl\.webflow\.com|assets-global\.website-files\.com)/[^\s"\'),]+')
local_names = {}
MAP_FILE = 'client-docs/live/asset-map.json'  # local file -> CDN url (outside public/)
asset_map = json.load(open(MAP_FILE)) if os.path.exists(MAP_FILE) else {}


def localise(url):
    url = htmlmod.unescape(url)
    if url in local_names:
        return local_names[url]
    base = urllib.parse.unquote(url.split('/')[-1].split('?')[0])
    if '%2F' in url:  # encoded folder (background videos)
        base = urllib.parse.unquote(url).split('/')[-1]
    clean = re.sub(r'^[0-9a-f]{24}_', '', base)
    clean = re.sub(r'[^A-Za-z0-9._-]+', '-', clean).strip('-').lower() or 'file'
    path = f'public/images/site/{clean}'
    # same name, different file → keep the Webflow id to tell them apart
    if asset_map.get(path, url) != url:
        clean = re.sub(r'[^A-Za-z0-9._-]+', '-', base).lower()
        path = f'public/images/site/{clean}'
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        q = url.replace(' ', '%20')
        try:
            data = urllib.request.urlopen(urllib.request.Request(q, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read()
            open(path, 'wb').write(data)
        except Exception as e:  # noqa
            print('  ! download failed', url, e)
    asset_map[path] = url
    json.dump(asset_map, open(MAP_FILE, 'w'), indent=1)
    local_names[url] = f'/images/site/{clean}'
    return local_names[url]


def fix_urls(text):
    return CDN.sub(lambda m: localise(m.group(0)), text)


for el in body.find_all(True):
    for attr in ('src', 'href', 'poster', 'data-poster-url'):
        if el.get(attr):
            v = el[attr]
            for h in SITE_HOSTS:
                if v.startswith(h):
                    v = v[len(h):] or '/'
            el[attr] = fix_urls(v)
    if el.get('srcset'):
        el['srcset'] = fix_urls(el['srcset'])
    if el.get('data-video-urls'):
        el['data-video-urls'] = ','.join(localise(u) for u in el['data-video-urls'].split(','))
    if el.get('style'):
        el['style'] = fix_urls(el['style'])
    for st in el.find_all('source'):
        if st.get('src'):
            st['src'] = fix_urls(st['src'])

# ---------- interactions ----------
events = list(ix['events'].values())
lists = ix['actionLists']
unmapped = set()
# Interactions handled site-wide by site.css / WebflowInteractions.astro.
GLOBAL_IX = {f'a-{n}' for n in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 23, 24, 26, 27, 30, 31, 44, 54, 55, 57, 58, 67, 68)} | {'fadeOut'}
DIRS = {'slideInBottom': '', 'slideInTop': 'down', 'slideInLeft': 'left', 'slideInRight': 'right', 'fadeIn': 'fade', 'growIn': 'scale', 'shrinkIn': 'scale', 'growBigIn': 'scale', 'shrinkBigIn': 'scale'}


def events_for(el):
    wid = el.get('data-w-id')
    classes = el.get('class', [])
    for e in events:
        t = e.get('target') or {}
        tid = t.get('id', '')
        if wid and tid.split('|')[-1] == wid:
            yield e
        elif t.get('selector') and t.get('appliesTo') == 'CLASS':
            sel = t['selector'].lstrip('.')
            if all(c in classes for c in sel.split('.')):
                yield e


for el in body.find_all(True):
    seen = False
    for e in events_for(el):
        a = e['action']
        lid = (a.get('config') or {}).get('actionListId') or a.get('actionTypeId')
        et = e['eventTypeId']
        if et == 'SCROLL_INTO_VIEW' and lid in DIRS:
            if seen:
                continue
            seen = True
            cfg = e.get('config') or {}
            el['class'] = el.get('class', []) + ['ix']
            el['data-reveal'] = DIRS[lid]
            if cfg.get('delay'):
                el['data-reveal-delay'] = str(cfg['delay'])
            if cfg.get('scrollOffsetValue') is not None:
                el['data-reveal-offset'] = str(cfg['scrollOffsetValue'])
            mq = e.get('mediaQueries') or []
            if 'small' not in mq:  # live only animates it on larger screens
                el['data-reveal-media'] = 'desktop' if 'medium' not in mq else 'tablet-up'
        elif lid in ('a-28', 'a-29'):
            el['data-line-hover'] = ''
        elif lid in GLOBAL_IX:
            pass  # handled globally by site.css / WebflowInteractions
        else:
            unmapped.add(f'{et}:{lid}:{lists.get(lid, {}).get("title", "")}')
    if el.get('style'):  # IX initial states the scripts/CSS now own
        st = re.sub(r'(^|;)\s*(opacity:0|-webkit-transform:[^;]*|-moz-transform:[^;]*|-ms-transform:[^;]*|transform:[^;]*)\s*(?=;|$)', r'\1', el['style']).strip('; ')
        if 'ix' in el.get('class', []) or st != el['style'].strip('; '):
            if st:
                el['style'] = st
            else:
                del el['style']
    if el.has_attr('data-w-id'):
        del el['data-w-id']
    if el.name == 'form' and el.has_attr('data-turnstile-sitekey'):
        # webflow.js appends an (empty) Turnstile container to these forms;
        # in grid forms it takes a row, so keep the same empty element.
        el.append(soup.new_tag('div', attrs={'class': 'turnstile-slot'}))
    for a in list(el.attrs):
        if a.startswith('data-wf-') or a in ('data-turnstile-sitekey',):
            del el[a]

# lightboxes
for a in body.select('a.w-lightbox'):
    js = a.find('script', class_='w-json')
    data = json.loads(js.get_text()) if js else {}
    if js:
        js.decompose()
    items = data.get('items') or []
    if items:
        a['href'] = localise(items[0]['url'])
        a['data-lightbox'] = data.get('group') or 'single'
    else:
        a['data-inert-link'] = ''
# sliders
for s in body.select('.w-slider'):
    s['data-slider'] = ''
    for x, attr in (('.w-slider-arrow-left', 'data-slider-prev'), ('.w-slider-arrow-right', 'data-slider-next'), ('.w-slider-nav', 'data-slider-nav')):
        for e in s.select(x):
            e[attr] = ''
    for x in s.select('.w-slider-nav > *'):
        x.decompose()
# inputs Webflow marks with data-name
for e in body.select('[data-name]'):
    del e['data-name']

out = ''.join(str(c) for c in body.contents).strip() + '\n'
os.makedirs('src/ported', exist_ok=True)
open(f'src/ported/{name}.html', 'w', encoding='utf-8', newline='\n').write(out)
print(json.dumps({'name': name, 'title': title, 'description': desc, 'og': og, 'bytes': len(out), 'unmapped': sorted(unmapped)}, ensure_ascii=False))
