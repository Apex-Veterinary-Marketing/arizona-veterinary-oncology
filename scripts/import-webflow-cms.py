"""Import the Arizona Veterinary Oncology Webflow CMS (client-docs/webflow/*.json, dumped
with the Webflow connector) into the Skeleton content collections.

Only items that are live on the published site are imported (not draft, not
archived, published at least once), like the live site shows them:
  doctors          -> src/content/doctors/<slug>.md   (header + list headshots, titles, bios, order)
  staff            -> src/content/staff/<slug>.md
  blog             -> src/content/blog/<slug>.md      (date = the item's publish date, as the live cards show)
  blog-categories  -> src/content/blog-categories/<slug>.md
The template's example entries (testimonials, services, service categories) are removed:
the live site has no such collections (its treatment pages are static pages).

Usage (repo root): python -I scripts/import-webflow-cms.py
"""
import json, os, re, sys, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
sys.stdout.reconfigure(encoding="utf-8")

WF = "client-docs/webflow"
SRC = "src"
downloads = []


def items(label):
    return json.load(open(os.path.join(WF, label + ".json"), encoding="utf-8"))["items"]


def live(it):
    return not it.get("isDraft") and not it.get("isArchived") and it.get("lastPublished")


def q(s):
    return json.dumps(s, ensure_ascii=False)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8", newline="\n").write(text)


def clear(d):
    if os.path.isdir(d):
        for f in os.listdir(d):
            if os.path.isfile(os.path.join(d, f)):
                os.remove(os.path.join(d, f))


def img(field, folder):
    """Queue a CMS image (kept under its Webflow file name) and return its path from src/content/<x>/."""
    if not isinstance(field, dict) or not field.get("url"):
        return None
    url = field["url"]
    name = urllib.parse.unquote(url.split("/")[-1])
    name = re.sub(r"^[0-9a-f]{24}_", "", name)
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-").lower().replace(".jpeg", ".jpg")
    downloads.append((url, os.path.join(SRC, "assets", folder, name)))
    return f"../../assets/{folder}/{name}"


CDN_RE = re.compile(r"https://(?:cdn\.prod\.website-files\.com|uploads-ssl\.webflow\.com)/[^\s\"'<>]+")


def rich(html):
    """Rich text: inline CDN images/files downloaded to public/images/cms/, empty ids dropped."""
    if not html:
        return html

    def local(m):
        url = m.group(0)
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", urllib.parse.unquote(url.split("/")[-1])).strip("-").lower()
        downloads.append((url, os.path.join("public", "images", "cms", name)))
        return f"/images/cms/{name}"
    return CDN_RE.sub(local, html.replace(' id=""', ""))


def az_date(iso):
    """YYYY-MM-DD of a UTC timestamp in Arizona time (UTC-7 all year)."""
    import datetime as dt
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")) - dt.timedelta(hours=7)
    return t.date().isoformat()


# ---------- template examples the live site doesn't have ----------
for d in ("testimonials", "services", "service-categories"):
    clear(os.path.join(SRC, "content", d))

# ---------- blog categories ----------
cat_slug = {}
clear(os.path.join(SRC, "content", "blog-categories"))
for it in items("blog-categories"):
    if not live(it):
        continue
    f = it["fieldData"]
    cat_slug[it["id"]] = f["slug"]
    write(os.path.join(SRC, "content", "blog-categories", f["slug"] + ".md"), f"---\nname: {q(f['name'])}\n---\n")

# ---------- doctors ----------
clear(os.path.join(SRC, "content", "doctors"))
for it in items("doctors"):
    if not live(it):
        continue
    f = it["fieldData"]
    s = f["slug"]
    L = ["---", f"name: {q(f['name'])}"]
    if f.get("short-name"):
        L.append(f"shortName: {q(f['short-name'])}")
    if f.get("titles"):
        L.append(f"titles: {q(f['titles'])}")
    # profile-picture-2: the doctor page header headshot; profile-picture: lists and sliders
    for key, fld in (("mainImage", "profile-picture-2"), ("secondaryImage", "profile-picture")):
        p = img(f.get(fld), f"doctors/{s}")
        if p:
            L.append(f"{key}: {q(p)}")
    if f.get("short-biography-2"):
        L.append(f"bioShort: {q(f['short-biography-2'])}")
    bio = f.get("full-biography")
    live_page = f"client-docs/live/pages/doctors__{s}.html"
    if os.path.exists(live_page):  # the CMS can hold unpublished edits: keep what the live site shows
        from bs4 import BeautifulSoup
        el = BeautifulSoup(open(live_page, encoding="utf-8").read(), "html.parser").select_one(".generic-section .w-richtext")
        if el:
            if el.decode_contents() != bio:
                print("  doctor", s, ": bio taken from the published page (the CMS record has unpublished edits)")
            bio = el.decode_contents()
    if bio:
        L.append(f"bio: {q(rich(bio))}")
    L.append(f"imageAltText: {q(f['name'])}")
    L.append("showOnHome: true")
    if f.get("order") is not None:
        L.append(f"order: {f['order']}")
    L.append("---\n")
    write(os.path.join(SRC, "content", "doctors", s + ".md"), "\n".join(L))

# ---------- staff ----------
clear(os.path.join(SRC, "content", "staff"))
for it in items("staff"):
    if not live(it):
        continue
    f = it["fieldData"]
    s = f["slug"]
    L = ["---", f"name: {q(f['name'])}"]
    if f.get("title"):
        L.append(f"position: {q(f['title'])}")
    p = img(f.get("profile-image"), f"staff/{s}")
    if p:
        L.append(f"image: {q(p)}")
        L.append(f"imageAltText: {q(f['name'])}")
    if f.get("bio"):
        L.append(f"bio: {q(rich(f['bio']))}")
    L.append("---\n")
    write(os.path.join(SRC, "content", "staff", s + ".md"), "\n".join(L))

# ---------- blog ----------
clear(os.path.join(SRC, "content", "blog"))
for it in items("blog"):
    if not live(it):
        continue
    f = it["fieldData"]
    s = f["slug"]
    L = ["---", f"name: {q(f['name'])}", f"pubDate: {az_date(it['lastPublished'])}"]
    if f.get("title-tag"):
        L.append(f"titleTag: {q(f['title-tag'])}")
    if f.get("meta-description"):
        L.append(f"metaDescription: {q(f['meta-description'])}")
    if f.get("post-summary"):
        L.append(f"postSummary: {q(f['post-summary'])}")
    th = f.get("post-thumbnail-image")
    p = img(th, "blog")
    if p:
        L.append(f"postThumbnail: {q(p)}")
        L.append(f"thumbnailAlt: {q((th or {}).get('alt') or f['name'])}")
    cats = [cat_slug[c] for c in (f.get("category") or []) if c in cat_slug]
    L.append("category: [" + ", ".join(q(c) for c in cats) + "]")
    L.append("---")
    write(os.path.join(SRC, "content", "blog", s + ".md"), "\n".join(L) + "\n" + rich(f.get("post-body") or "") + "\n")


failed = []


def fetch(job):
    url, dest = job
    if os.path.exists(dest):
        return
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    req = urllib.request.Request(url.replace(" ", "%20"), headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            open(dest, "wb").write(urllib.request.urlopen(req, timeout=60).read())
            return
        except Exception as e:  # noqa
            if attempt == 2:
                failed.append(f"{url} ({e})")


with ThreadPoolExecutor(12) as ex:
    list(ex.map(fetch, downloads))
print("downloaded", len(downloads), "failed:", failed)
