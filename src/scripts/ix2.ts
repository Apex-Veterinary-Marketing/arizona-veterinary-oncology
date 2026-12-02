// A small player for the live site's Webflow interactions (IX2), replacing webflow.js on the
// ported pages. Data: src/data/ix2.json (scripts/build-ix-rules.py, from the live page chunk).
// It mirrors what webflow.js does, as measured on the live site:
//   - events: scroll into / out of view, click / second click (alternating), hover in / out;
//     an element event "page|id" only applies on that page (html[data-wf-page]), a class event
//     everywhere; each event only at the breakpoints it lists (main >= 992, medium >= 768,
//     small >= 480, tiny below)
//   - presets (slide / flip / fade / jello): 1000ms outQuart; an in-preset starts the element at
//     opacity 0; a scroll-in fires once, or on every entry when it has a scroll-out partner,
//     which stops it where it is
//   - action lists: groups run one after another, items in a group together; display, opacity,
//     move / scale / rotate (composed into one transform, like webflow.js) and size (incl. auto)
import data from "../data/ix2.json";

type Target = { useEventTarget?: boolean | string; selector?: string; id?: string };
type Item = { actionTypeId: string; config: Record<string, any> & { target?: Target } };
type Group = { actionItems: Item[] };
type ActionList = { actionItemGroups: Group[]; useFirstGroupAsInitialState?: boolean };
type Ev = {
  id: string; type: string; target: { selector?: string; wid?: string; page?: string | null };
  media: string[]; delay: number; loop: boolean; stop?: string; list?: string; preset?: string; repeat: boolean;
};

const EVENTS = data.events as Ev[];
const LISTS = data.actionLists as Record<string, ActionList>;
const EASE: Record<string, string> = {
  "": "ease", ease: "ease", easeIn: "ease-in", easeOut: "ease-out", easeInOut: "ease-in-out", linear: "linear",
  outQuart: "cubic-bezier(0.165, 0.84, 0.44, 1)", inQuart: "cubic-bezier(0.895, 0.03, 0.685, 0.22)",
  inOutQuart: "cubic-bezier(0.77, 0, 0.175, 1)", outQuad: "cubic-bezier(0.25, 0.46, 0.45, 0.94)",
  outCubic: "cubic-bezier(0.215, 0.61, 0.355, 1)", outExpo: "cubic-bezier(0.19, 1, 0.22, 1)",
};
const OUT_QUART = EASE.outQuart;

const breakpoint = () => {
  const w = window.innerWidth;
  return w >= 992 ? "main" : w >= 768 ? "medium" : w >= 480 ? "small" : "tiny";
};
const page = document.documentElement.dataset.wfPage;

// ---------- per-element transform state (webflow.js writes one composed transform) ----------
type T = { x: number; y: number; sx: number; sy: number; rx: number; ry: number; rz: number; kx: number; ky: number; xu: string; yu: string };
const state = new WeakMap<HTMLElement, T>();
const tf = (el: HTMLElement) => {
  let s = state.get(el);
  if (!s) state.set(el, (s = { x: 0, y: 0, sx: 1, sy: 1, rx: 0, ry: 0, rz: 0, kx: 0, ky: 0, xu: "px", yu: "px" }));
  return s;
};
const writeTf = (el: HTMLElement) => {
  const s = tf(el);
  el.style.transform = `translate3d(${s.x}${s.xu}, ${s.y}${s.yu}, 0px) scale3d(${s.sx}, ${s.sy}, 1) rotateX(${s.rx}deg) rotateY(${s.ry}deg) rotateZ(${s.rz}deg) skew(${s.kx}deg, ${s.ky}deg)`;
  el.style.transformStyle = "preserve-3d";
};

// ---------- running transitions: a new animation on an element stops the old one where it is ----------
const timers = new WeakMap<HTMLElement, number[]>();
const stopAll = (el: HTMLElement) => {
  (timers.get(el) || []).forEach((t) => window.clearTimeout(t));
  timers.set(el, []);
  const cs = getComputedStyle(el);
  if (el.style.transition) {
    el.style.opacity = cs.opacity;
    const m = cs.transform.match(/matrix\(([^)]+)\)/); // freeze a 2D move where it is
    if (m) { const [, , , , tx, ty] = m[1].split(",").map(Number); const s = tf(el); s.x = tx; s.y = ty; s.xu = s.yu = "px"; writeTf(el); }
    el.style.transition = "none";
  }
};
const later = (el: HTMLElement, fn: () => void, ms: number) => {
  const id = window.setTimeout(fn, ms);
  timers.set(el, [...(timers.get(el) || []), id]);
};
const animate = (el: HTMLElement, props: string[], ms: number, ease: string, apply: () => void) => {
  el.style.transition = "none";
  void el.offsetWidth;
  el.style.transition = ms > 0 ? props.map((p) => `${p} ${ms}ms ${ease}`).join(", ") : "none";
  apply();
};

// ---------- presets ----------
const FROM: Record<string, Partial<T>> = {
  slideInBottom: { y: 100 }, slideInTop: { y: -100 }, slideInLeft: { x: -100 }, slideInRight: { x: 100 },
  flipInTop: { rx: 90 }, flipInBottom: { rx: -90 }, flipInLeft: { ry: -90 }, flipInRight: { ry: 90 },
};
const isIn = (p: string) => /In(Top|Bottom|Left|Right)?$/.test(p) && p !== "fadeOut";
const initPreset = (el: HTMLElement, p: string) => { if (isIn(p)) el.style.opacity = "0"; };
const runPreset = (el: HTMLElement, p: string) => {
  stopAll(el);
  if (p === "jello") {
    const s = tf(el);
    const steps = [0, -12.5, 6.25, -3.125, 1.5625, -0.78125, 0.390625, -0.1953125, 0];
    steps.forEach((v, i) => later(el, () => { animate(el, ["transform"], 111, "linear", () => { s.kx = s.ky = v; writeTf(el); }); }, i * 111));
    return;
  }
  if (p === "fadeOut") return animate(el, ["opacity"], 1000, OUT_QUART, () => (el.style.opacity = "0"));
  if (p === "fadeIn") {
    el.style.opacity = "0";
    return animate(el, ["opacity"], 1000, OUT_QUART, () => (el.style.opacity = "1"));
  }
  const from = FROM[p];
  if (!from) return;
  const s = tf(el);
  Object.assign(s, { x: 0, y: 0, rx: 0, ry: 0, xu: "px", yu: "px" }, from);
  el.style.transition = "none";
  el.style.opacity = "0";
  writeTf(el);
  animate(el, ["opacity", "transform"], 1000, OUT_QUART, () => {
    el.style.opacity = "1";
    Object.assign(s, { x: 0, y: 0, rx: 0, ry: 0 });
    writeTf(el);
  });
};

// ---------- action lists ----------
const resolve = (t: Target | undefined, eventEl: HTMLElement): HTMLElement[] => {
  if (!t || (!t.selector && !t.id) || t.useEventTarget === true) return [eventEl];
  if (t.selector) {
    if (t.useEventTarget === "CHILDREN") return [...eventEl.querySelectorAll<HTMLElement>(t.selector)];
    if (t.useEventTarget === "SIBLINGS") return [...(eventEl.parentElement?.children || [])].filter((c) => c !== eventEl && c.matches(t.selector!)) as HTMLElement[];
    if (t.useEventTarget === "PARENT") { const p = eventEl.parentElement?.closest<HTMLElement>(t.selector); return p ? [p] : []; }
    return [...document.querySelectorAll<HTMLElement>(t.selector)];
  }
  const wid = t.id!.split("|").pop();
  return [...document.querySelectorAll<HTMLElement>(`[data-w-id="${wid}"]`)];
};
const applyItem = (item: Item, eventEl: HTMLElement, instant: boolean) => {
  const c = item.config;
  const ms = instant ? 0 : c.duration || 0;
  const ease = EASE[c.easing ?? ""] || "ease";
  for (const el of resolve(c.target, eventEl)) {
    switch (item.actionTypeId) {
      case "GENERAL_DISPLAY":
        el.style.display = c.value;
        break;
      case "STYLE_OPACITY":
        animate(el, ["opacity"], ms, ease, () => (el.style.opacity = String(c.value)));
        break;
      case "TRANSFORM_MOVE":
      case "TRANSFORM_SCALE":
      case "TRANSFORM_ROTATE": {
        const s = tf(el);
        animate(el, ["transform"], ms, ease, () => {
          if (item.actionTypeId === "TRANSFORM_MOVE") {
            if (c.xValue !== undefined) { s.x = c.xValue; s.xu = (c.xUnit || "px").toLowerCase().replace("pixels", "px"); }
            if (c.yValue !== undefined) { s.y = c.yValue; s.yu = (c.yUnit || "px").toLowerCase().replace("pixels", "px"); }
          } else if (item.actionTypeId === "TRANSFORM_SCALE") {
            if (c.xValue !== undefined) s.sx = c.xValue;
            if (c.yValue !== undefined) s.sy = c.yValue;
          } else {
            if (c.xValue !== undefined) s.rx = c.xValue;
            if (c.yValue !== undefined) s.ry = c.yValue;
            if (c.zValue !== undefined) s.rz = c.zValue;
          }
          writeTf(el);
        });
        break;
      }
      case "STYLE_SIZE": {
        const auto = c.heightUnit === "AUTO";
        if (c.heightUnit === undefined && c.heightValue === undefined) break;
        if (auto) {
          const from = el.getBoundingClientRect().height;
          el.style.height = "auto";
          const to = el.getBoundingClientRect().height;
          el.style.height = `${from}px`;
          animate(el, ["height"], ms, ease, () => (el.style.height = `${to}px`));
          later(el, () => (el.style.height = "auto"), ms);
        } else {
          if (el.style.height === "auto" || !el.style.height) el.style.height = `${el.getBoundingClientRect().height}px`;
          animate(el, ["height"], ms, ease, () => (el.style.height = `${c.heightValue}${(c.heightUnit || "px").toLowerCase()}`));
        }
        break;
      }
    }
  }
};
const runList = (list: ActionList, eventEl: HTMLElement, fromGroup: number) => {
  let at = 0;
  list.actionItemGroups.slice(fromGroup).forEach((g) => {
    window.setTimeout(() => g.actionItems.forEach((it) => applyItem(it, eventEl, false)), at);
    at += Math.max(0, ...g.actionItems.map((it) => (it.config.delay || 0) + (it.config.duration || 0)));
  });
};

// ---------- "in view" like webflow.js: the element's box against the viewport (no clipping) ----------
const watchers: { el: HTMLElement; cb: (v: boolean) => void }[] = [];
const watch = (el: HTMLElement, cb: (v: boolean) => void) => watchers.push({ el, cb });
let queued = false;
const check = () => {
  queued = false;
  const vh = window.innerHeight;
  for (const w of watchers) {
    const r = w.el.getBoundingClientRect();
    w.cb(r.top < vh && r.bottom > 0);
  }
};
const queue = () => { if (!queued) { queued = true; requestAnimationFrame(check); } };
window.addEventListener("scroll", queue, { passive: true });
window.addEventListener("resize", queue);
window.addEventListener("load", queue);

// ---------- events ----------
const bp = breakpoint();
for (const ev of EVENTS) {
  if (!ev.media.includes(bp)) continue;
  if (ev.target.page && ev.target.page !== page) continue;
  const els = ev.target.selector
    ? [...document.querySelectorAll<HTMLElement>(ev.target.selector)]
    : [...document.querySelectorAll<HTMLElement>(`[data-w-id="${ev.target.wid}"]`)];
  if (!els.length) continue;
  const list = ev.list ? LISTS[ev.list] : undefined;
  const first = list?.useFirstGroupAsInitialState ? 1 : 0;
  const run = (el: HTMLElement) => (ev.preset ? runPreset(el, ev.preset) : list && runList(list, el, first));

  els.forEach((el) => {
    if (ev.preset && ev.type === "SCROLL_INTO_VIEW") initPreset(el, ev.preset);
    if (list?.useFirstGroupAsInitialState && ev.type !== "MOUSE_SECOND_CLICK") list.actionItemGroups[0].actionItems.forEach((it) => applyItem(it, el, true));
  });

  if (ev.type === "SCROLL_INTO_VIEW" || ev.type === "SCROLL_OUT_OF_VIEW") {
    const into = ev.type === "SCROLL_INTO_VIEW";
    els.forEach((el) => {
      let fired = false;
      let seen = false;
      let was: boolean | null = null;
      watch(el, (visible) => {
        if (visible === was) return;
        was = visible;
        if (visible) seen = true;
        if (into ? !visible : visible || !seen) return;
        if (into && fired && !ev.repeat && !ev.loop) return;
        fired = true;
        if (!into && ev.preset) return runPreset(el, ev.preset);
        stopAll(el);
        if (ev.preset) initPreset(el, ev.preset);
        later(el, () => run(el), ev.delay);
      });
    });
  } else if (ev.type === "MOUSE_CLICK" || ev.type === "MOUSE_SECOND_CLICK") {
    // webflow.js alternates a click event and the second-click event on the same target
    const key = (e: Ev) => e.target.selector || `${e.target.page}|${e.target.wid}`;
    if (ev.type === "MOUSE_SECOND_CLICK" && EVENTS.some((o) => o.type === "MOUSE_CLICK" && key(o) === key(ev))) continue; // runs with its click
    const second = EVENTS.find((o) => o.type === "MOUSE_SECOND_CLICK" && key(o) === key(ev) && o.media.includes(bp));
    const list2 = second?.list ? LISTS[second.list] : undefined;
    els.forEach((el) => {
      let n = 0;
      el.addEventListener("click", (e) => {
        if ((el as HTMLAnchorElement).getAttribute?.("href") === "#") e.preventDefault();
        n++;
        if (second && n % 2 === 0) return list2 && runList(list2, el, 0);
        run(el);
      });
    });
  } else if (ev.type === "MOUSE_OVER" || ev.type === "MOUSE_OUT") {
    els.forEach((el) => el.addEventListener(ev.type === "MOUSE_OVER" ? "mouseenter" : "mouseleave", () => run(el)));
  }
}
queue();
