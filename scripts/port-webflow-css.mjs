#!/usr/bin/env node
/**
 * Port the live Webflow stylesheet into src/styles/webflow.css.
 *
 * This site is an exact replica of the client's Webflow build, so instead of
 * re-typing its CSS by hand, this keeps every rule of the live stylesheet
 * whose classes all appear in the live pages being rebuilt, and rewrites
 * the values the token contract (scripts/check-tokens.mjs) doesn't allow
 * outside tokens.css:
 *   - colours: a Base-collection value becomes its var(--x); any other
 *     literal becomes var(--wf-<hex>), defined in tokens.css's generated
 *     "WEBFLOW LITERALS" block
 *   - transition/animation durations and easings become var(--wf-…) too
 *   - asset URLs on the Webflow CDN point at local copies in public/
 *
 * Usage:
 *   node scripts/port-webflow-css.mjs <live.css> <page.html>...
 *     live.css   the site's shared stylesheet (download it from the live site)
 *     page.html  saved live pages; only classes used in these are kept
 * Re-run it (with every page ported so far) whenever a page is added.
 * Don't hand-edit webflow.css: put overrides in site.css / pages.css.
 */
import fs from "node:fs";
import path from "node:path";
import postcss from "postcss";

const [cssFile, ...htmlFiles] = process.argv.slice(2);
if (!cssFile || !htmlFiles.length) {
  console.error("usage: node scripts/port-webflow-css.mjs <live.css> <page.html>...");
  process.exit(1);
}

// ---------- classes used by the live pages ----------
const used = new Set();
for (const f of htmlFiles) {
  const html = fs.readFileSync(f, "utf8");
  for (const m of html.matchAll(/\sclass="([^"]*)"/g)) for (const c of m[1].split(/\s+/)) if (c) used.add(c);
}
// Classes webflow.js adds at runtime; src/components/WebflowInteractions.astro
// adds the same ones, so their rules are kept too.
const RUNTIME = ["w-active", "w-mod-js", "w-mod-touch", "w-mod-ix", "w-nav-overlay", "w-slider-dot", "w-slider-aria-label", "w-slider-force-show"];
// every Webflow runtime class (w-*) is kept: webflow.js adds many of them (lightbox, slider, nav overlay…) after load
// (not Webflow's own lightbox UI: the replica ships its own viewer, see WebflowInteractions.astro)
const isStateClass = (c) => (/^w-/.test(c) && !/^w-(lightbox-|popover|modal)/.test(c)) || RUNTIME.includes(c);

const unescape = (s) => s.replace(/\\(.)/g, "$1");
function selectorUsed(sel) {
  const classes = [...sel.matchAll(/\.((?:\\.|[A-Za-z0-9_-])+)/g)].map((m) => unescape(m[1]));
  return classes.every((c) => used.has(c) || isStateClass(c));
}

// ---------- value rewriting ----------
const root = postcss.parse(fs.readFileSync(cssFile, "utf8"));
const base = new Map(); // normalised colour -> var name (Base collection)
const literals = new Map(); // token name -> value
const norm = (c) => c.toLowerCase().replace(/\s+/g, "");
const NAMED = { white: "#ffffff", black: "#000000", red: "#ff0000", transparent: "transparent", gray: "#808080", grey: "#808080", blue: "#0000ff", green: "#008000", yellow: "#ffff00", orange: "#ffa500", silver: "#c0c0c0", navy: "#000080", teal: "#008080", purple: "#800080", maroon: "#800000", olive: "#808000", lime: "#00ff00", aqua: "#00ffff", fuchsia: "#ff00ff", pink: "#ffc0cb", brown: "#a52a2a", gold: "#ffd700" };
function hexOf(c) {
  c = norm(c);
  if (NAMED[c]) return NAMED[c];
  let m = c.match(/^#([0-9a-f]{3,8})$/);
  if (m) {
    let h = m[1];
    if (h.length === 3 || h.length === 4) h = [...h].map((x) => x + x).join("");
    if (h.length === 8 && h.endsWith("ff")) h = h.slice(0, 6);
    return "#" + h;
  }
  m = c.match(/^rgba?\(([\d.]+),([\d.]+),([\d.]+)(?:,([\d.]+))?\)$/);
  if (m) {
    const [r, g, b] = [m[1], m[2], m[3]].map((x) => Math.round(+x).toString(16).padStart(2, "0"));
    const a = m[4] === undefined || +m[4] === 1 ? "" : Math.round(+m[4] * 255).toString(16).padStart(2, "0");
    return `#${r}${g}${b}${a}`;
  }
  return c;
}
root.walkRules(":root", (r) => {
  r.walkDecls((d) => {
    if (d.prop.startsWith("--")) base.set(hexOf(d.value), d.prop);
  });
});

const COLOR_RE = /#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\([^)]*\)|(?<![\w-])(?:white|black|red|transparent|gray|grey|blue|green|yellow|orange|silver|navy|teal|purple|maroon|olive|lime|aqua|fuchsia|pink|brown|gold)(?![\w-])/g; // not inside var(--white) etc.
function colourVar(c) {
  const h = hexOf(c);
  if (h === "transparent") return "transparent";
  if (base.has(h)) return `var(${base.get(h)})`;
  const name = `--wf-${h.replace("#", "")}`;
  literals.set(name, h);
  return `var(${name})`;
}
function rewriteColours(value) {
  // keep url(...) contents untouched
  const parts = value.split(/(url\([^)]*\))/);
  return parts.map((p, i) => (i % 2 ? p : p.replace(COLOR_RE, (m) => colourVar(m)))).join("");
}
const TIME_RE = /(?<![\w.-])(\d*\.?\d+m?s)\b/g;
const EASE_RE = /\b(ease-in-out|ease-in|ease-out|ease|linear)\b|cubic-bezier\([^)]*\)|steps\([^)]*\)/g;
function timeVar(t) {
  const ms = t.endsWith("ms") ? parseFloat(t) : parseFloat(t) * 1000;
  const name = `--wf-dur-${Math.round(ms)}`;
  literals.set(name, `${Math.round(ms)}ms`);
  return `var(${name})`;
}
function easeVar(e) {
  const slug = e.replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "").toLowerCase();
  const name = `--wf-ease-${slug}`;
  literals.set(name, e);
  return `var(${name})`;
}

// Webflow CDN assets used in the stylesheet → local copies.
const assetMap = new Map();
function localiseUrls(value) {
  // quoted ("...(5)...") or unquoted (parens escaped as \( \)) CDN urls; names may contain parentheses
  return value.replace(/url\(\s*(?:"(https:\/\/cdn\.prod\.website-files\.com\/[^"]+)"|'(https:\/\/cdn\.prod\.website-files\.com\/[^']+)'|(https:\/\/cdn\.prod\.website-files\.com\/(?:\\.|[^)\\])+))\s*\)/g, (_, q1, q2, q3) => {
    const u = (q1 || q2 || q3).replace(/\\(.)/g, "$1");
    const file = decodeURIComponent(u.split("/").pop()).replace(/^[0-9a-f]{24}_/, "").replace(/[()]/g, "").replace(/\s+/g, "-").toLowerCase();
    const dir = /\.(ttf|woff2?|eot|otf)$/.test(file) ? "fonts" : "images/site";
    assetMap.set(u, `public/${dir}/${file}`);
    return `url("/${dir}/${file}")`;
  });
}

// Font stacks → the font tokens (fonts.css loads the families).
const FONTS = { "Lato, sans-serif": "var(--font-body)", "Ubuntu, Helvetica, sans-serif": "var(--font-display)" };

// ---------- prune + rewrite ----------
let kept = 0, dropped = 0;
root.walkRules((rule) => {
  if (rule.parent?.type === "atrule" && /keyframes/.test(rule.parent.name)) return;
  if (rule.selector === ":root") return rule.remove();
  const sels = rule.selectors.filter(selectorUsed);
  if (!sels.length) { dropped++; return rule.remove(); }
  kept++;
  rule.selectors = sels;
});
root.walkAtRules("media", (at) => { if (!at.nodes?.length) at.remove(); });
root.walkDecls((d) => {
  let v = localiseUrls(d.value);
  if (d.parent?.type === "atrule" && d.parent.name === "font-face") { d.value = v; return; }
  if (/^(transition|animation)/.test(d.prop)) v = v.replace(TIME_RE, timeVar).replace(EASE_RE, easeVar);
  if (!d.prop.startsWith("--")) v = rewriteColours(v);
  if (d.prop === "font-family" && FONTS[v]) v = FONTS[v];
  d.value = v;
});
// data: URI fonts (webflow-icons) → the local file
root.walkAtRules("font-face", (at) => {
  at.walkDecls("src", (d) => {
    if (d.value.includes("data:application/x-font-ttf")) d.value = 'url("/fonts/webflow-icons.ttf") format("truetype")';
  });
});

const header = `/*
 * GENERATED by scripts/port-webflow-css.mjs from the live Webflow stylesheet
 * (www.arizonaveterinaryoncology.com). Only the rules for classes used on the pages
 * rebuilt so far are kept; colours/timings are tokens (tokens.css "WEBFLOW
 * LITERALS" block). Don't hand-edit: re-run the script, and put overrides
 * in site.css / pages.css.
 */
`;
fs.writeFileSync("src/styles/webflow.css", header + root.toString().replace(/\n{3,}/g, "\n\n"));

// ---------- tokens.css: replace the generated block ----------
const tokensFile = "src/styles/tokens.css";
let tokens = fs.readFileSync(tokensFile, "utf8");
const START = "  /* ---- WEBFLOW LITERALS (generated by scripts/port-webflow-css.mjs) ---- */";
const END = "  /* ---- END WEBFLOW LITERALS ---- */";
const sorted = [...literals].sort(([a], [b]) => a.localeCompare(b, "en", { numeric: true }));
const block = [START, ...sorted.map(([k, v]) => `  ${k}: ${v};`), END].join("\n");
if (tokens.includes(START)) tokens = tokens.replace(new RegExp(START.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "[\\s\\S]*?" + END.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")), block);
else tokens = tokens.replace(/(:root\s*{)/, `$1\n${block}\n`);
fs.writeFileSync(tokensFile, tokens);

fs.writeFileSync("client-docs/live/css-assets.json", JSON.stringify(Object.fromEntries(assetMap), null, 2));
console.log(`kept ${kept} rules, dropped ${dropped}; ${literals.size} literal tokens; ${assetMap.size} CDN assets → client-docs/live/css-assets.json`);
