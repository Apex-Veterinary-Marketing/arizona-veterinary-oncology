// Helpers for the markup ported from the live Webflow site.

/**
 * Webflow marks every link that points at the page being viewed with
 * `aria-current="page"` and the class `w--current`. The ported header/footer
 * come from one saved page, so clear its marks and set them for `pathname`.
 */
export function markCurrent(html: string, pathname: string) {
  const here = pathname.replace(/\/+$/, "") || "/";
  return html
    .replace(/ aria-current="page"/g, "")
    .replace(/ w--current/g, "")
    .replace(/<a ([^>]*?)href="([^"]*)"([^>]*?)>/g, (tag, before, href, after) => {
      const target = href.replace(/^https?:\/\/(www\.)?arizonaveterinaryoncology.com/, "").replace(/\/+$/, "") || "/";
      if (target !== here) return tag;
      const withClass = /class="/.test(before + after)
        ? tag.replace(/class="([^"]*)"/, 'class="$1 w--current"')
        : tag;
      return withClass.replace(`href="${href}"`, `href="${href}" aria-current="page"`);
    });
}
