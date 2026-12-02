"""Port static live pages (www.arizonaveterinaryoncology.com) into Astro routes.

For each saved live page client-docs/live/pages/<stem>.html in PAGES below:
  - scripts/port-home.py ports its content (everything between the header and the
    footer, or the whole body of a bare page) to src/ported/<route>.html
  - src/pages/<route>.astro renders it with PortedPage: the live <title>, meta
    description, og:image and Webflow page id (data-wf-page, which page-scoped
    interactions key off), bare when the live page has no header/footer, plus the
    page's own extra code (Meet The Team / Gilbert: the slick staff carousel).

Usage (repo root): python -I scripts/make-static-pages.py [stem ...]   (default: all)
"""
import os, re, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")
from bs4 import BeautifulSoup

# live file stem -> route (src/pages/<route>.astro)
PAGES = {
    "404page": "404",  # the live 404 (Webflow utility page, no header/footer); saved from a missing URL
    "contact-us": "contact-us",
    "referring-veterinarians": "referring-veterinarians",
    "resources": "resources",
    "pet-diagnostics": "pet-diagnostics",
    "all-services": "all-services",
    "our-differences": "our-differences",
    "meet-the-team": "meet-the-team",
    "careers": "careers",
    "locations__gilbert": "locations/gilbert",
    "treatments__radiation": "treatments/radiation",
    "treatments__pet-chemotherapy": "treatments/pet-chemotherapy",
    "treatments__radioactive-iodine-treatment": "treatments/radioactive-iodine-treatment",
    "treatments__pet-cryotherapy": "treatments/pet-cryotherapy",
    "treatments__pet-hospice-care": "treatments/pet-hospice-care",
    "pet-cancer-types__animal-lymphoma": "pet-cancer-types/animal-lymphoma",
    "pet-cancer-types__melanoma-in-pets": "pet-cancer-types/melanoma-in-pets",
    "pet-cancer-types__pet-brain-tumors": "pet-cancer-types/pet-brain-tumors",
    "pet-cancer-types__pet-nasal-tumors": "pet-cancer-types/pet-nasal-tumors",
    "pet-cancer-types__soft-tissue-sarcoma": "pet-cancer-types/soft-tissue-sarcoma",
    # CMS items with no Skeleton collection: the live pages, ported as they are
    "location__gilbert": "location/gilbert",
    "location__peoria": "location/peoria",
    "location__scottsdale": "location/scottsdale",
    "case-studies__brain-tumor": "case-studies/brain-tumor",
    "case-studies__glioma": "case-studies/glioma",
    "case-studies__mast-cell-tumor": "case-studies/mast-cell-tumor",
    "case-studies__nasal-tumor": "case-studies/nasal-tumor",
    "case-studies__spinal-tumor": "case-studies/spinal-tumor",
    "pet-stories__lenny": "pet-stories/lenny",
    "pet-stories__morgan": "pet-stories/morgan",
    "pet-stories__sam-i-am": "pet-stories/sam-i-am",
    "pet-stories__sammy": "pet-stories/sammy",
    "pet-stories__spinner": "pet-stories/spinner",
    "pet-stories__the-leith-fur-kids": "pet-stories/the-leith-fur-kids",
}

# The slick staff carousel (Meet The Team, Gilbert): the same libraries and init the live page loads.
SLICK = '''  <Fragment slot="end">
    <!-- after the site's CSS, like the live page's head link (slick's .slick-slider display wins) -->
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/slick-carousel@1.8.1/slick/slick.css" />
    <script is:inline src="https://d3e54v103j8qbb.cloudfront.net/js/jquery-3.5.1.min.dc5e7f18c8.js?site=5fa4451249546c2162f15a57" integrity="sha256-9/aliU8dGd2tb6OSsuzixeV4y/faTqgFtohetphbbj0=" crossorigin="anonymous"></script>
    <script is:inline src="https://cdn.jsdelivr.net/npm/slick-carousel@1.8.1/slick/slick.min.js"></script>
    <script is:inline>
      // the live page's own footer code
      $(".meet-slider-2").slick({
        infinite: true,
        slidesToShow: 4,
        slidesToScroll: 4,
        autoplay: true,
        autoplaySpeed: 5000,
        responsive: [
          { breakpoint: 1024, settings: { slidesToShow: 2, slidesToScroll: 2 } },
          { breakpoint: 480, settings: { slidesToShow: 1, slidesToScroll: 1 } },
        ],
      });
    </script>
  </Fragment>
'''

stems = sys.argv[1:] or list(PAGES)
for stem in stems:
    route = PAGES[stem]
    src = f"client-docs/live/pages/{stem}.html"
    subprocess.run([sys.executable, "-I", "scripts/port-home.py", src, route], check=True, stdout=subprocess.DEVNULL)
    raw = open(src, encoding="utf-8").read()
    soup = BeautifulSoup(raw, "html.parser")
    title = soup.title.get_text() if soup.title else ""
    desc = (soup.find("meta", attrs={"name": "description"}) or {}).get("content", "")
    og = (soup.find("meta", attrs={"property": "og:image"}) or {}).get("content", "")
    wf_page = soup.html.get("data-wf-page", "")
    bare = not soup.select_one("body > .navbar")
    extra = SLICK if "slick-carousel" in raw else ""
    rel = "../" * (route.count("/") + 1)
    props = [f"html={{html}}", f"title={{{title!r}}}"]
    if desc:
        props.append(f"description={{{desc!r}}}")
    if wf_page:
        props.append(f'wfPage="{wf_page}"')
    if og and "arizona_og" not in og:  # the site-wide share image is the default
        props.append(f'ogImage="{og}"')
    if bare:
        props.append("bare")
    page = f'''---
// Exact replica of /{route} on www.arizonaveterinaryoncology.com: the live page's own markup
// (src/ported/{route}.html, made by scripts/make-static-pages.py). Styles: webflow.css + site.css.
import PortedPage from "{rel}components/PortedPage.astro";
import html from "{rel}ported/{route}.html?raw";
---

<PortedPage {" ".join(props)}>
{extra}</PortedPage>
'''
    os.makedirs(os.path.dirname(f"src/pages/{route}.astro") or ".", exist_ok=True)
    open(f"src/pages/{route}.astro", "w", encoding="utf-8", newline="\n").write(page)
    print("ported", route, "(bare)" if bare else "", "(slick)" if extra else "")
